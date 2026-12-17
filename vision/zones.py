from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import numpy as np


def new_lane(name: str, points: list[list[float]] | None = None) -> dict[str, Any]:
    return {
        "id": uuid.uuid4().hex[:10],
        "name": name,
        "points": points or [],
        "visible": True,
        "enabled": True,
        "approach": "",
    }


def normalize_lanes(raw_lanes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Valida carriles y normaliza su estructura en coordenadas 0..1."""
    lanes: list[dict[str, Any]] = []
    for index, raw in enumerate(raw_lanes):
        points = raw.get("points", [])
        if not isinstance(points, list) or len(points) < 3:
            continue
        try:
            polygon = np.asarray(points, dtype=np.float32)
        except (TypeError, ValueError):
            continue
        if polygon.ndim != 2 or polygon.shape[1] != 2 or not np.isfinite(polygon).all():
            continue
        polygon = np.clip(polygon, 0.0, 1.0)
        lanes.append({
            "id": str(raw.get("id") or uuid.uuid4().hex[:10]),
            "name": str(raw.get("name") or f"Carril {index + 1}"),
            "points": polygon.tolist(),
            "visible": bool(raw.get("visible", True)),
            "enabled": bool(raw.get("enabled", True)),
            "approach": raw.get("approach") if raw.get("approach") in ("A", "B") else "",
        })
    return lanes


def save_lanes(path: str | Path, lanes: list[dict[str, Any]], frame_size: tuple[int, int] | None = None) -> None:
    payload = {
        "version": 2,
        "coordinate_system": "normalized_0_1",
        "source_size": None,
        "lanes": [
            {
                "id": lane["id"],
                "name": lane["name"],
                "points": [[round(float(x), 7), round(float(y), 7)] for x, y in lane["points"]],
                "visible": bool(lane.get("visible", True)),
                "enabled": bool(lane.get("enabled", True)),
                "approach": lane.get("approach", "") if lane.get("approach", "") in ("A", "B") else "",
            }
            for lane in lanes
        ],
    }
    if frame_size:
        payload["source_size"] = {"width": int(frame_size[0]), "height": int(frame_size[1])}
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def load_lanes(path: str | Path) -> list[dict[str, Any]]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    # Compatibilidad con el formato anterior, que utilizaba la clave "zones".
    raw = payload.get("lanes", payload.get("zones", []))
    if not isinstance(raw, list):
        raise ValueError("El archivo no contiene una lista de carriles válida.")
    lanes = normalize_lanes(raw)
    if raw and not lanes:
        raise ValueError("No se encontraron polígonos válidos con al menos tres puntos.")
    return lanes
