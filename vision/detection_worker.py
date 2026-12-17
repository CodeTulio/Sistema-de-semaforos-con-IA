from __future__ import annotations

import time
from collections import Counter, deque
from threading import Event, Lock
from typing import Any

import cv2
import numpy as np
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from analysis.traffic_analyzer import TrafficAnalyzer
from analysis.recommendation_engine import TimingConfig
from simulation.traffic_controller import TrafficController


PERSON = 0
CAR = 2
MOTORCYCLE = 3
TRAFFIC_LIGHT = 9
CLASSES = [PERSON, CAR, MOTORCYCLE, TRAFFIC_LIGHT]
NAMES = {PERSON: "PERSONA", CAR: "AUTO", MOTORCYCLE: "MOTO", TRAFFIC_LIGHT: "SEMÁFORO"}
# Colores RGB para la interfaz Qt.
COLORS = {
    PERSON: (170, 170, 170),
    CAR: (60, 160, 255),
    MOTORCYCLE: (230, 90, 210),
    TRAFFIC_LIGHT: (255, 205, 65),
}


def estimate_traffic_light_color(frame: np.ndarray, xyxy: list[float]) -> str:
    height, width = frame.shape[:2]
    x1, y1, x2, y2 = [int(v) for v in xyxy]
    x1, x2 = max(0, min(x1, width - 1)), max(0, min(x2, width))
    y1, y2 = max(0, min(y1, height - 1)), max(0, min(y2, height))
    if x2 <= x1 or y2 <= y1:
        return "NO CLARO"
    roi = frame[y1:y2, x1:x2]
    if roi.shape[0] < 8 or roi.shape[1] < 8:
        return "MUY PEQUEÑO"
    mx, my = int(roi.shape[1] * .10), int(roi.shape[0] * .10)
    if roi.shape[1] - 2 * mx >= 4 and roi.shape[0] - 2 * my >= 4:
        roi = roi[my:roi.shape[0] - my, mx:roi.shape[1] - mx]
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    masks = {
        "ROJO?": (((h <= 10) | (h >= 170)) & (s >= 100) & (v >= 170)),
        "AMARILLO?": ((h >= 15) & (h <= 38) & (s >= 100) & (v >= 170)),
        "VERDE?": ((h >= 40) & (h <= 90) & (s >= 90) & (v >= 150)),
    }
    counts = {name: int(np.count_nonzero(mask)) for name, mask in masks.items()}
    color, amount = max(counts.items(), key=lambda item: item[1])
    area = roi.shape[0] * roi.shape[1]
    if amount < max(3, int(area * .003)):
        return "NO CLARO"
    total = sum(counts.values())
    if total == 0 or amount / total < .55:
        return "AMBIGUO"
    return color


def point_lane(xyxy: list[float], lanes: list[dict[str, Any]], width: int, height: int) -> dict[str, Any] | None:
    if not lanes:
        return None
    x1, _, x2, y2 = [float(v) for v in xyxy]
    px = (x1 + x2) / 2.0
    py = y2
    for lane in lanes:
        polygon = (np.asarray(lane["points"], dtype=np.float32) * np.array([width, height])).astype(np.float32)
        if cv2.pointPolygonTest(polygon, (float(px), float(py)), False) >= 0:
            return lane
    return None


class DetectionWorker(QThread):
    frame_ready = Signal(QImage, object, object, float)
    traffic_ready = Signal(object, object)
    status_changed = Signal(str)
    error_occurred = Signal(str)

    def __init__(self, source: int | str, lanes: list[dict[str, Any]], conf: float = .20,
                 imgsz: int = 960, model_path: str = "yolo26n.pt", timing: TimingConfig | None = None, parent=None):
        super().__init__(parent)
        self.source = source
        self._lanes = [dict(lane, points=[point[:] for point in lane.get("points", [])]) for lane in lanes]
        self._lanes_lock = Lock()
        self._resume = Event()
        self._resume.set()
        self._stop_event = Event()
        self.conf = conf
        self.imgsz = imgsz
        self.model_path = model_path
        self.timing = timing or TimingConfig()

    def set_lanes(self, lanes: list[dict[str, Any]]) -> None:
        with self._lanes_lock:
            self._lanes = [dict(lane, points=[point[:] for point in lane.get("points", [])]) for lane in lanes]

    def pause(self) -> None:
        self._resume.clear()

    def resume(self) -> None:
        self._resume.set()

    def stop(self) -> None:
        self._stop_event.set()
        self._resume.set()

    def run(self) -> None:
        capture = None
        try:
            from ultralytics import YOLO

            self.status_changed.emit("Cargando YOLO26n…")
            model = YOLO(self.model_path)
            capture = cv2.VideoCapture(self.source)
            if not capture.isOpened():
                raise RuntimeError(f"No se pudo abrir el origen: {self.source}")

            fps_source = capture.get(cv2.CAP_PROP_FPS)
            if not fps_source or not np.isfinite(fps_source) or fps_source <= 0:
                fps_source = 25.0
            frame_period = 1.0 / min(max(fps_source, 1.0), 60.0)
            is_file = isinstance(self.source, str)
            frame_index = 0
            start_time = time.monotonic()
            last_emit = time.monotonic()
            histories: dict[int, dict[str, Any]] = {}
            traffic_analyzer = TrafficAnalyzer()
            controller = TrafficController(self.timing, start_time=0.0)
            self.status_changed.emit("Analizando vídeo · control virtual activo")

            while not self._stop_event.is_set():
                if not self._resume.wait(timeout=.1):
                    continue
                if self._stop_event.is_set():
                    break
                iteration_start = time.monotonic()
                ok, frame = capture.read()
                if not ok:
                    if is_file:
                        self.status_changed.emit("Fin del vídeo")
                        break
                    time.sleep(.05)
                    continue

                frame_index += 1
                video_time = frame_index / fps_source if is_file else time.monotonic() - start_time
                result = model.track(
                    source=frame,
                    persist=True,
                    tracker="bytetrack.yaml",
                    classes=CLASSES,
                    conf=self.conf,
                    imgsz=self.imgsz,
                    verbose=False,
                )[0]

                with self._lanes_lock:
                    lanes = [dict(lane, points=[point[:] for point in lane.get("points", [])]) for lane in self._lanes]
                h, w = frame.shape[:2]
                detections: list[dict[str, Any]] = []
                count_ids: dict[str, set[int]] = {key: set() for key in ("cars", "motorcycles", "traffic_lights", "people")}
                boxes = result.boxes

                if boxes is not None and len(boxes) > 0:
                    coords = boxes.xyxy.cpu().numpy().tolist()
                    class_ids = boxes.cls.cpu().numpy().astype(int).tolist()
                    ids = boxes.id.int().cpu().tolist() if boxes.id is not None else [None] * len(coords)

                    for box, class_id, track_id in zip(coords, class_ids, ids):
                        confirmed = False
                        dominant = class_id
                        ratio = 1.0
                        if track_id is not None:
                            item = histories.setdefault(track_id, {
                                "first": video_time, "last": video_time,
                                "classes": deque(maxlen=15), "hits": 0,
                            })
                            item["last"] = video_time
                            item["classes"].append(class_id)
                            item["hits"] += 1
                            dominant, votes = Counter(item["classes"]).most_common(1)[0]
                            ratio = votes / len(item["classes"])
                            duration = item["last"] - item["first"]
                            if dominant == TRAFFIC_LIGHT:
                                confirmed = item["hits"] >= 3 and duration >= .20 and ratio >= .55
                            elif dominant in (CAR, MOTORCYCLE):
                                confirmed = item["hits"] >= 5 and duration >= .50 and ratio >= .60

                        # La clase dominante del historial determina qué reglas aplicar.
                        display_class = dominant
                        lane = point_lane(box, lanes, w, h) if display_class in (PERSON, CAR, MOTORCYCLE) else None
                        if lanes and display_class in (PERSON, CAR, MOTORCYCLE):
                            accepted = bool(lane and lane.get("enabled", True))
                            lane_name = lane["name"] if lane else None
                        else:
                            accepted = True if display_class == TRAFFIC_LIGHT or not lanes else False
                            lane_name = None

                        label = NAMES.get(display_class, f"CLASE {display_class}")
                        if display_class == PERSON:
                            label = "PERSONA · NO VEHÍCULO"
                        elif display_class in (CAR, MOTORCYCLE):
                            label += " · " + ("CONFIRMADO" if confirmed else "PROVISIONAL")
                        elif display_class == TRAFFIC_LIGHT:
                            label += " · " + ("DETECTADO" if confirmed else "PROVISIONAL")

                        if track_id is not None:
                            label += f" #{track_id}"

                        if lanes and display_class in (PERSON, CAR, MOTORCYCLE):
                            if lane is None:
                                label += " · FUERA DE CARRIL"
                            elif not accepted:
                                label += " · CARRIL DESACTIVADO"
                            else:
                                label += f" · {lane_name}"

                        color_hint = estimate_traffic_light_color(frame, box) if display_class == TRAFFIC_LIGHT else None
                        if color_hint:
                            label += f" · {color_hint}"

                        color = COLORS.get(display_class, (220, 220, 220))
                        if lanes and display_class in (PERSON, CAR, MOTORCYCLE) and not accepted:
                            color = (135, 135, 135)

                        if accepted and confirmed and track_id is not None:
                            if display_class == CAR:
                                count_ids["cars"].add(track_id)
                            elif display_class == MOTORCYCLE:
                                count_ids["motorcycles"].add(track_id)
                            elif display_class == TRAFFIC_LIGHT:
                                count_ids["traffic_lights"].add(track_id)
                            elif display_class == PERSON:
                                count_ids["people"].add(track_id)

                        detections.append({
                            "bbox": [box[0] / w, box[1] / h, box[2] / w, box[3] / h],
                            "label": label,
                            "color": color,
                            "class_id": display_class,
                            "track_id": track_id,
                            "lane_id": lane["id"] if lane else None,
                            "approach": lane.get("approach", "") if lane else "",
                            "accepted": accepted,
                            "confirmed": confirmed,
                        })

                # Evita conservar indefinidamente IDs que ya desaparecieron.
                expired = [key for key, value in histories.items() if video_time - value["last"] > 2.0]
                for key in expired:
                    histories.pop(key, None)

                traffic = traffic_analyzer.update(detections, lanes, video_time)
                # Sincroniza las fases con la línea temporal del video; en webcam
                # video_time es tiempo monotónico transcurrido desde el inicio.
                control_now = video_time
                control = controller.tick(control_now, traffic)
                self.traffic_ready.emit(traffic, control)

                # QImage se copia para que su memoria no dependa del buffer de OpenCV.
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                image = QImage(rgb.data, w, h, int(rgb.strides[0]), QImage.Format.Format_RGB888).copy()
                now = time.monotonic()
                measured_fps = 1.0 / max(now - last_emit, 1e-6)
                last_emit = now
                stats = {
                    "cars": len(count_ids["cars"]),
                    "motorcycles": len(count_ids["motorcycles"]),
                    "traffic_lights": len(count_ids["traffic_lights"]),
                    "people": len(count_ids["people"]),
                    "frame": frame_index,
                }
                self.frame_ready.emit(image, detections, stats, measured_fps)

                if is_file:
                    elapsed = time.monotonic() - iteration_start
                    delay = frame_period - elapsed
                    if delay > 0:
                        self._stop_event.wait(delay)

            self.status_changed.emit("Análisis detenido")
        except Exception as exc:  # Se comunica el error al hilo principal.
            self.error_occurred.emit(str(exc))
            self.status_changed.emit("Error de procesamiento")
        finally:
            if capture is not None:
                capture.release()
