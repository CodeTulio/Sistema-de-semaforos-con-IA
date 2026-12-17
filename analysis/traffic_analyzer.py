from __future__ import annotations

from collections import defaultdict, deque
from typing import Any


VEHICLE_CLASSES = {2, 3}


class TrafficAnalyzer:
    """Estima presencia, detenciones y flujo a partir de tracks ByteTrack.

    La espera es una estimación visual: usa el desplazamiento del centro inferior
    normalizado de la caja y no sustituye mediciones físicas de velocidad.
    """

    def __init__(self, stationary_threshold: float = 0.008, wait_confirmation_s: float = 1.0):
        self.stationary_threshold = stationary_threshold
        self.wait_confirmation_s = wait_confirmation_s
        self._positions: dict[int, deque[tuple[float, float, float]]] = {}
        self._slow_since: dict[int, float] = {}
        self._last_seen: dict[int, float] = {}
        self._counted_tracks: dict[int, str] = {}
        self._counted_ids: set[int] = set()
        self._totals: defaultdict[str, int] = defaultdict(int)
        self._last_scores: dict[str, float] = {}

    def update(self, detections: list[dict[str, Any]], lanes: list[dict[str, Any]], now: float) -> dict[str, Any]:
        approach_lanes = {
            key: [lane for lane in lanes if lane.get("enabled", True) and lane.get("approach") == key]
            for key in ("A", "B")
        }
        present: dict[str, dict[int, dict[str, Any]]] = {"A": {}, "B": {}}
        for detection in detections:
            if detection.get("class_id") not in VEHICLE_CLASSES or not detection.get("accepted"):
                continue
            lane_id = detection.get("lane_id")
            lane = next((item for item in lanes if item.get("id") == lane_id), None)
            approach = lane.get("approach") if lane else detection.get("approach")
            if approach not in present or not lane or not lane.get("enabled", True) or not detection.get("confirmed"):
                continue
            track_id = detection.get("track_id")
            if track_id is None:
                # Sin ID no es posible evitar duplicados ni estimar espera con rigor.
                continue
            track_id = int(track_id)
            present[approach][track_id] = detection
            previous_approach = self._counted_tracks.setdefault(track_id, approach)
            if previous_approach == approach and track_id not in self._counted_ids:
                self._totals[approach] += 1
                self._counted_ids.add(track_id)
            self._update_motion(track_id, detection.get("bbox", []), now)

        result: dict[str, Any] = {}
        for approach in ("A", "B"):
            items = present[approach]
            waits = [max(0.0, now - self._slow_since[track_id]) for track_id in items
                     if track_id in self._slow_since and now - self._slow_since[track_id] >= self.wait_confirmation_s]
            waiting = len(waits)
            average_wait = sum(waits) / waiting if waits else None
            configured = bool(approach_lanes[approach])
            score = (len(items) + waiting * 1.5 + (average_wait or 0.0) / 20.0) if configured else None
            if not configured:
                level = "SIN CONFIGURAR"
            elif not items:
                level = "BAJA"
            elif score is not None and score >= 8:
                level = "ALTA"
            elif score is not None and score >= 3:
                level = "MEDIA"
            else:
                level = "BAJA"
            if score is None:
                self._last_scores.pop(approach, None)
            previous_score = self._last_scores.get(approach)
            change = round(score - previous_score, 2) if score is not None and previous_score is not None else None
            if score is not None:
                self._last_scores[approach] = score
            trend = "SIN HISTORIAL" if change is None else "SUBE" if change > 0.5 else "BAJA" if change < -0.5 else "ESTABLE"
            result[approach] = {
                "available": configured,
                "present": len(items) if configured else None,
                "waiting": waiting if configured else None,
                "average_wait_s": round(average_wait, 1) if configured and average_wait is not None else None,
                "demand_score": round(score, 2) if score is not None else None,
                "demand_level": level,
                "demand_change": change,
                "demand_trend": trend if configured else "NO DISPONIBLE",
                "counted_total": self._totals[approach],
                "estimated": True,
            }
        return result

    def _update_motion(self, track_id: int, bbox: list[float], now: float) -> None:
        if len(bbox) != 4:
            return
        if track_id in self._last_seen and now - self._last_seen[track_id] > 2.0:
            self._positions.pop(track_id, None)
            self._slow_since.pop(track_id, None)
        self._last_seen[track_id] = now
        x = (float(bbox[0]) + float(bbox[2])) / 2.0
        y = float(bbox[3])
        history = self._positions.setdefault(track_id, deque())
        history.append((now, x, y))
        while history and now - history[0][0] > 2.0:
            history.popleft()
        if len(history) < 2 or now - history[0][0] < 0.5:
            return
        elapsed = history[-1][0] - history[0][0]
        speed = ((history[-1][1] - history[0][1]) ** 2 + (history[-1][2] - history[0][2]) ** 2) ** 0.5 / max(elapsed, 1e-6)
        if speed <= self.stationary_threshold:
            self._slow_since.setdefault(track_id, now)
        else:
            self._slow_since.pop(track_id, None)

    def reset(self) -> None:
        self._positions.clear()
        self._slow_since.clear()
        self._last_seen.clear()
        self._counted_tracks.clear()
        self._counted_ids.clear()
        self._totals.clear()
        self._last_scores.clear()
