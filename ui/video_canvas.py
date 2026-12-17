from __future__ import annotations

import math

from PySide6.QtCore import Qt, Signal, QRectF, QPointF
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QBrush, QImage, QPolygonF
from PySide6.QtWidgets import QWidget


PALETTE = [
    QColor("#4EA1FF"), QColor("#39C68A"), QColor("#F2B84B"),
    QColor("#B78CFF"), QColor("#F477A7"), QColor("#39C5D2"),
    QColor("#F18B55"), QColor("#A6C95A"),
]


class VideoCanvas(QWidget):
    """Visor con superposición de carriles, detecciones y edición de vértices."""

    draft_changed = Signal(object)
    lane_points_changed = Signal(str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(640, 420)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.image: QImage | None = None
        self.detections: list[dict] = []
        self.lanes: list[dict] = []
        self.drawing = False
        self.draft_points: list[list[float]] = []
        self.selected_lane_id: str | None = None
        self.edit_vertices = False
        self._image_rect = QRectF()
        self._drag_vertex: int | None = None

    def set_frame(self, image: QImage, detections: list[dict] | None = None) -> None:
        self.image = image
        self.detections = detections or []
        self.update()

    def clear_frame(self) -> None:
        self.image = None
        self.detections = []
        self.update()

    def set_lanes(self, lanes: list[dict]) -> None:
        self.lanes = [dict(lane) for lane in lanes]
        self.update()

    def begin_drawing(self) -> None:
        self.drawing = True
        self.draft_points = []
        self.edit_vertices = False
        self._drag_vertex = None
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.update()

    def finish_drawing(self) -> list[list[float]]:
        points = [point[:] for point in self.draft_points]
        self.drawing = False
        self.draft_points = []
        self.unsetCursor()
        self.update()
        return points

    def cancel_drawing(self) -> None:
        self.drawing = False
        self.draft_points = []
        self.unsetCursor()
        self.update()

    def set_selected_lane(self, lane_id: str | None) -> None:
        self.selected_lane_id = lane_id
        self.update()

    def set_vertex_editing(self, enabled: bool) -> None:
        self.edit_vertices = enabled
        self._drag_vertex = None
        self.setCursor(Qt.CursorShape.CrossCursor if enabled else Qt.CursorShape.ArrowCursor)
        self.update()

    def _image_rect_for_widget(self) -> QRectF:
        if self.image is None or self.image.isNull():
            return QRectF()
        margin = 18
        available = QRectF(self.rect()).adjusted(margin, margin, -margin, -margin)
        image_size = self.image.size()
        scaled_w = image_size.width()
        scaled_h = image_size.height()
        scale = min(available.width() / scaled_w, available.height() / scaled_h)
        width, height = scaled_w * scale, scaled_h * scale
        return QRectF(
            available.x() + (available.width() - width) / 2,
            available.y() + (available.height() - height) / 2,
            width,
            height,
        )

    def _to_canvas(self, point: list[float] | tuple[float, float]) -> QPointF:
        rect = self._image_rect
        return QPointF(rect.x() + float(point[0]) * rect.width(), rect.y() + float(point[1]) * rect.height())

    def _from_canvas(self, point: QPointF) -> list[float] | None:
        rect = self._image_rect
        if not rect.contains(point) or rect.width() <= 0 or rect.height() <= 0:
            return None
        x = (point.x() - rect.x()) / rect.width()
        y = (point.y() - rect.y()) / rect.height()
        return [max(0.0, min(1.0, x)), max(0.0, min(1.0, y))]

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#10151D"))
        if self.image is None or self.image.isNull():
            painter.setPen(QColor("#9AA7B8"))
            painter.setFont(QFont("Sans Serif", 15, QFont.Weight.DemiBold))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                             "Selecciona un vídeo o webcam\ny pulsa ‘Iniciar análisis’")
            painter.end()
            return

        self._image_rect = self._image_rect_for_widget()
        painter.drawImage(self._image_rect, self.image)

        # Polígonos de carriles; ocultar un polígono no desactiva el análisis.
        for index, lane in enumerate(self.lanes):
            selected_for_edit = self.edit_vertices and lane.get("id") == self.selected_lane_id
            if (not lane.get("visible", True) and not selected_for_edit) or len(lane.get("points", [])) < 3:
                continue
            base = PALETTE[index % len(PALETTE)]
            active = lane.get("enabled", True)
            color = QColor(base if active else QColor("#788391"))
            polygon = QPolygonF([self._to_canvas(p) for p in lane["points"]])
            fill = QColor(color)
            fill.setAlpha(48)
            painter.setBrush(QBrush(fill))
            pen = QPen(color, 2.3 if lane.get("id") == self.selected_lane_id else 1.7)
            if not active:
                pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawPolygon(polygon)

            label_point = self._to_canvas(lane["points"][0])
            text = lane["name"] + (" · OFF" if not active else "")
            painter.setFont(QFont("Sans Serif", 9, QFont.Weight.Bold))
            metrics = painter.fontMetrics()
            text_rect = QRectF(label_point.x(), max(self._image_rect.top(), label_point.y() - 25),
                               metrics.horizontalAdvance(text) + 14, 22)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(color.red(), color.green(), color.blue(), 220))
            painter.drawRoundedRect(text_rect, 5, 5)
            painter.setPen(QColor("#0B1118"))
            painter.drawText(text_rect.adjusted(7, 0, -3, 0), Qt.AlignmentFlag.AlignVCenter, text)

            if self.edit_vertices and lane.get("id") == self.selected_lane_id:
                for point in lane["points"]:
                    p = self._to_canvas(point)
                    painter.setPen(QPen(QColor("#FFFFFF"), 2))
                    painter.setBrush(QColor("#202B3A"))
                    painter.drawEllipse(p, 6, 6)

        # Detecciones
        for detection in self.detections:
            x1, y1, x2, y2 = detection["bbox"]
            top_left = self._to_canvas((x1, y1))
            bottom_right = self._to_canvas((x2, y2))
            color = QColor(*detection.get("color", (230, 230, 230)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(color, 2))
            box = QRectF(top_left, bottom_right).normalized()
            painter.drawRect(box)
            label = detection.get("label", "OBJETO")
            painter.setFont(QFont("Sans Serif", 8, QFont.Weight.Bold))
            fm = painter.fontMetrics()
            label_rect = QRectF(box.left(), max(self._image_rect.top(), box.top() - 23),
                                min(fm.horizontalAdvance(label) + 12, self._image_rect.width()), 21)
            painter.fillRect(label_rect, color)
            painter.setPen(QColor("#10151D"))
            painter.drawText(label_rect.adjusted(6, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter, label)

        # Polígono en construcción.
        if self.drawing and self.draft_points:
            points = [self._to_canvas(p) for p in self.draft_points]
            painter.setPen(QPen(QColor("#FFFFFF"), 2, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            if len(points) >= 2:
                painter.drawPolyline(QPolygonF(points))
            for point in points:
                painter.setBrush(QColor("#4EA1FF"))
                painter.setPen(QPen(QColor("#FFFFFF"), 2))
                painter.drawEllipse(point, 5, 5)
            painter.setPen(QColor("#FFFFFF"))
            painter.setFont(QFont("Sans Serif", 9, QFont.Weight.Bold))
            painter.drawText(self._image_rect.adjusted(12, 12, -12, -12),
                             Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft,
                             f"DIBUJANDO CARRIL · {len(points)} puntos · clic para agregar")

        painter.end()

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self.image is None:
            return
        if self.drawing:
            point = self._from_canvas(event.position())
            if point is not None:
                self.draft_points.append(point)
                self.draft_changed.emit(self.draft_points)
                self.update()
            return
        if self.edit_vertices and self.selected_lane_id:
            lane = next((item for item in self.lanes if item.get("id") == self.selected_lane_id), None)
            if lane:
                pos = event.position()
                distances = []
                for i, point in enumerate(lane["points"]):
                    canvas_point = self._to_canvas(point)
                    distances.append((i, math.hypot(canvas_point.x() - pos.x(), canvas_point.y() - pos.y())))
                if distances:
                    index, distance = min(distances, key=lambda item: item[1])
                    if distance <= 18:
                        self._drag_vertex = index
                        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_vertex is None or not self.selected_lane_id:
            return
        point = self._from_canvas(event.position())
        if point is None:
            return
        lane = next((item for item in self.lanes if item.get("id") == self.selected_lane_id), None)
        if lane and self._drag_vertex < len(lane["points"]):
            lane["points"][self._drag_vertex] = point
            self.lane_points_changed.emit(self.selected_lane_id, [p[:] for p in lane["points"]])
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if self._drag_vertex is not None:
            self._drag_vertex = None
            self.setCursor(Qt.CursorShape.CrossCursor if self.edit_vertices else Qt.CursorShape.ArrowCursor)
