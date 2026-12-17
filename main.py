from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QHBoxLayout, QInputDialog,
    QLabel, QMainWindow, QMessageBox, QPushButton, QScrollArea,
    QSplitter, QVBoxLayout, QWidget,
)

from ui.lane_card import LaneCard
from ui.video_canvas import PALETTE, VideoCanvas
from vision.detection_worker import DetectionWorker
from vision.zones import load_lanes, new_lane, save_lanes


APP_STYLE = """
QMainWindow, QWidget { background: #111821; color: #E8EEF5; font-family: 'Inter', 'Noto Sans', sans-serif; font-size: 13px; }
QFrame#Toolbar, QFrame#Panel, QFrame#StatusBar { background: #18212C; border: 1px solid #2A3746; border-radius: 10px; }
QLabel#Title { font-size: 19px; font-weight: 700; color: #F3F7FC; }
QLabel#Subtitle, QLabel#Muted { color: #91A0B2; }
QPushButton { background: #263446; border: 1px solid #394B60; border-radius: 7px; padding: 8px 12px; color: #E8EEF5; font-weight: 600; }
QPushButton:hover { background: #30445B; border-color: #52749A; }
QPushButton:pressed { background: #1E2A38; }
QPushButton:disabled { color: #687687; background: #1C2631; border-color: #2A3542; }
QPushButton#Primary { background: #2563A8; border-color: #3479C5; }
QPushButton#Primary:hover { background: #2D77C4; }
QPushButton#Danger { background: #492C35; border-color: #70404E; }
QPushButton#Flat { background: transparent; border-color: #354456; }
QCheckBox { spacing: 6px; color: #BFCBDA; }
QCheckBox::indicator { width: 15px; height: 15px; }
QCheckBox::indicator:unchecked { border: 1px solid #607185; border-radius: 4px; background: #111821; }
QCheckBox::indicator:checked { border: 1px solid #4EA1FF; border-radius: 4px; background: #2876C4; }
QScrollArea { border: none; background: transparent; }
QLabel#StatValue { font-size: 20px; font-weight: 700; color: #F3F7FC; }
QLabel#StatCaption { color: #91A0B2; font-size: 11px; }
QLabel#Mode { color: #F2C46D; font-weight: 700; }
"""


class StatCard(QFrame):
    def __init__(self, caption: str, value: str = "0", parent=None):
        super().__init__(parent)
        self.setStyleSheet("QFrame { background: #18212C; border: 1px solid #2A3746; border-radius: 9px; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(1)
        self.value = QLabel(value)
        self.value.setObjectName("StatValue")
        self.caption = QLabel(caption)
        self.caption.setObjectName("StatCaption")
        layout.addWidget(self.value)
        layout.addWidget(self.caption)

    def set_value(self, value: str | int) -> None:
        self.value.setText(str(value))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Semáforo inteligente · Visión artificial")
        self.resize(1480, 920)
        self.setMinimumSize(1120, 720)
        self.source: int | str | None = None
        self.source_label = "Sin origen seleccionado"
        self.lanes: list[dict] = []
        self.selected_lane_id: str | None = None
        self.worker: DetectionWorker | None = None
        self.last_frame_size: tuple[int, int] | None = None
        self.cards: dict[str, LaneCard] = {}
        self._build_ui()
        self.setStyleSheet(APP_STYLE)
        self._refresh_lanes()

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(12)

        # Barra superior
        toolbar = QFrame()
        toolbar.setObjectName("Toolbar")
        top = QHBoxLayout(toolbar)
        top.setContentsMargins(14, 10, 14, 10)
        title_col = QVBoxLayout()
        title = QLabel("Semáforo inteligente")
        title.setObjectName("Title")
        subtitle = QLabel("YOLO26n · detección y gestión visual de carriles")
        subtitle.setObjectName("Subtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        top.addLayout(title_col)
        top.addStretch(1)
        self.source_info = QLabel(self.source_label)
        self.source_info.setObjectName("Muted")
        self.source_info.setMaximumWidth(260)
        self.source_info.setWordWrap(True)
        top.addWidget(self.source_info)
        self.open_video_btn = QPushButton("Abrir vídeo")
        self.open_video_btn.clicked.connect(self.choose_video)
        self.webcam_btn = QPushButton("Webcam")
        self.webcam_btn.clicked.connect(self.choose_webcam)
        self.start_btn = QPushButton("Iniciar análisis")
        self.start_btn.setObjectName("Primary")
        self.start_btn.clicked.connect(self.start_analysis)
        self.pause_btn = QPushButton("Pausar")
        self.pause_btn.setEnabled(False)
        self.pause_btn.clicked.connect(self.toggle_pause)
        self.stop_btn = QPushButton("Detener")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_analysis)
        for button in (self.open_video_btn, self.webcam_btn, self.start_btn, self.pause_btn, self.stop_btn):
            top.addWidget(button)
        root.addWidget(toolbar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        # Visor central
        viewer = QWidget()
        viewer_layout = QVBoxLayout(viewer)
        viewer_layout.setContentsMargins(0, 0, 0, 0)
        viewer_layout.setSpacing(9)
        viewer_header = QHBoxLayout()
        viewer_title = QLabel("Vista de cámara")
        viewer_title.setStyleSheet("font-size: 15px; font-weight: 700;")
        self.mode_label = QLabel("SOLO OBSERVACIÓN · SIN CONTROL DE SEMÁFOROS")
        self.mode_label.setObjectName("Mode")
        viewer_header.addWidget(viewer_title)
        viewer_header.addStretch(1)
        viewer_header.addWidget(self.mode_label)
        viewer_layout.addLayout(viewer_header)
        self.canvas = VideoCanvas()
        self.canvas.draft_changed.connect(self.on_draft_changed)
        self.canvas.lane_points_changed.connect(self.on_lane_points_changed)
        viewer_layout.addWidget(self.canvas, 1)

        bottom_stats = QHBoxLayout()
        self.car_stat = StatCard("AUTOS CONFIRMADOS")
        self.moto_stat = StatCard("MOTOS CONFIRMADAS")
        self.light_stat = StatCard("SEMÁFOROS DETECTADOS")
        self.fps_stat = StatCard("FPS")
        for card in (self.car_stat, self.moto_stat, self.light_stat, self.fps_stat):
            bottom_stats.addWidget(card)
        viewer_layout.addLayout(bottom_stats)
        splitter.addWidget(viewer)

        # Panel lateral
        panel = QFrame()
        panel.setObjectName("Panel")
        panel.setMinimumWidth(285)
        panel.setMaximumWidth(390)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(13, 13, 13, 13)
        panel_layout.setSpacing(10)
        panel_title_row = QHBoxLayout()
        panel_title = QLabel("Carriles / zonas")
        panel_title.setStyleSheet("font-size: 15px; font-weight: 700;")
        self.lane_count = QLabel("0")
        self.lane_count.setStyleSheet("background: #26384B; color: #9BC9FF; border-radius: 9px; padding: 3px 8px; font-weight: 700;")
        panel_title_row.addWidget(panel_title)
        panel_title_row.addStretch(1)
        panel_title_row.addWidget(self.lane_count)
        panel_layout.addLayout(panel_title_row)

        self.add_lane_btn = QPushButton("＋  Dibujar carril")
        self.add_lane_btn.setObjectName("Primary")
        self.add_lane_btn.clicked.connect(self.begin_add_lane)
        panel_layout.addWidget(self.add_lane_btn)

        self.draw_controls = QFrame()
        draw_layout = QHBoxLayout(self.draw_controls)
        draw_layout.setContentsMargins(0, 0, 0, 0)
        self.finish_draw_btn = QPushButton("Finalizar")
        self.finish_draw_btn.setEnabled(False)
        self.finish_draw_btn.clicked.connect(self.finish_add_lane)
        self.undo_point_btn = QPushButton("Deshacer punto")
        self.undo_point_btn.setEnabled(False)
        self.undo_point_btn.clicked.connect(self.undo_draft_point)
        self.cancel_draw_btn = QPushButton("Cancelar")
        self.cancel_draw_btn.setEnabled(False)
        self.cancel_draw_btn.clicked.connect(self.cancel_add_lane)
        draw_layout.addWidget(self.undo_point_btn)
        draw_layout.addWidget(self.finish_draw_btn)
        draw_layout.addWidget(self.cancel_draw_btn)
        panel_layout.addWidget(self.draw_controls)

        self.lanes_scroll = QScrollArea()
        self.lanes_scroll.setWidgetResizable(True)
        self.lanes_container = QWidget()
        self.lanes_layout = QVBoxLayout(self.lanes_container)
        self.lanes_layout.setContentsMargins(0, 0, 0, 0)
        self.lanes_layout.setSpacing(8)
        self.lanes_layout.addStretch(1)
        self.lanes_scroll.setWidget(self.lanes_container)
        panel_layout.addWidget(self.lanes_scroll, 1)

        self.edit_vertices_btn = QPushButton("Editar vértices del seleccionado")
        self.edit_vertices_btn.setEnabled(False)
        self.edit_vertices_btn.clicked.connect(self.toggle_vertex_edit)
        panel_layout.addWidget(self.edit_vertices_btn)

        actions_row = QHBoxLayout()
        self.rename_lane_btn = QPushButton("Renombrar")
        self.rename_lane_btn.setEnabled(False)
        self.rename_lane_btn.clicked.connect(self.rename_selected_lane)
        self.delete_lane_btn = QPushButton("Eliminar")
        self.delete_lane_btn.setObjectName("Danger")
        self.delete_lane_btn.setEnabled(False)
        self.delete_lane_btn.clicked.connect(self.delete_selected_lane)
        actions_row.addWidget(self.rename_lane_btn)
        actions_row.addWidget(self.delete_lane_btn)
        panel_layout.addLayout(actions_row)

        file_row = QHBoxLayout()
        self.save_zones_btn = QPushButton("Guardar zonas")
        self.save_zones_btn.clicked.connect(self.save_zone_file)
        self.load_zones_btn = QPushButton("Cargar zonas")
        self.load_zones_btn.clicked.connect(self.load_zone_file)
        file_row.addWidget(self.save_zones_btn)
        file_row.addWidget(self.load_zones_btn)
        panel_layout.addLayout(file_row)

        help_label = QLabel("Ver: muestra/oculta el polígono.\nAnalizar: incluye/excluye el carril de la detección.\nSelecciona un carril para editar sus vértices.")
        help_label.setObjectName("Muted")
        help_label.setWordWrap(True)
        panel_layout.addWidget(help_label)

        splitter.addWidget(panel)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([1080, 340])
        root.addWidget(splitter, 1)

        # Estado inferior
        status_frame = QFrame()
        status_frame.setObjectName("StatusBar")
        status_layout = QHBoxLayout(status_frame)
        status_layout.setContentsMargins(12, 7, 12, 7)
        self.status_label = QLabel("Selecciona un vídeo o webcam para comenzar.")
        self.status_label.setObjectName("Muted")
        self.draft_label = QLabel("")
        self.draft_label.setObjectName("Muted")
        status_layout.addWidget(self.status_label, 1)
        status_layout.addWidget(self.draft_label)
        root.addWidget(status_frame)

    def _refresh_lanes(self):
        while self.lanes_layout.count() > 0:
            item = self.lanes_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        self.cards.clear()
        for index, lane in enumerate(self.lanes):
            card = LaneCard(lane, PALETTE[index % len(PALETTE)], lane["id"] == self.selected_lane_id)
            card.selected.connect(self.select_lane)
            card.setting_changed.connect(self.change_lane_setting)
            self.lanes_layout.addWidget(card)
            self.cards[lane["id"]] = card
        self.lanes_layout.addStretch(1)
        self.lane_count.setText(str(len(self.lanes)))
        selected = self.selected_lane_id is not None and any(lane["id"] == self.selected_lane_id for lane in self.lanes)
        self.edit_vertices_btn.setEnabled(selected and not self.canvas.drawing)
        self.rename_lane_btn.setEnabled(selected)
        self.delete_lane_btn.setEnabled(selected)
        self.canvas.set_lanes(self.lanes)
        self.canvas.set_selected_lane(self.selected_lane_id)
        self._sync_worker_lanes()

    def _sync_worker_lanes(self):
        if self.worker and self.worker.isRunning():
            self.worker.set_lanes(self.lanes)

    def choose_video(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar vídeo", str(Path.home()),
            "Vídeos (*.mp4 *.avi *.mkv *.mov *.mpeg *.mpg);;Todos los archivos (*)",
        )
        if path:
            self._set_source(path, Path(path).name)

    def choose_webcam(self):
        index, accepted = QInputDialog.getInt(self, "Seleccionar webcam", "Índice de cámara:", 0, 0, 20, 1)
        if accepted:
            self._set_source(index, f"Webcam {index}")

    def _set_source(self, source: int | str, label: str):
        if self.worker and self.worker.isRunning():
            self.stop_analysis()
        self.source = source
        self.source_label = label
        self.source_info.setText(label)
        self.canvas.clear_frame()
        self.car_stat.set_value(0)
        self.moto_stat.set_value(0)
        self.light_stat.set_value(0)
        self.fps_stat.set_value("0.0")
        self.status_label.setText(f"Origen seleccionado: {label}. Pulsa Iniciar análisis.")

    def start_analysis(self):
        if self.source is None:
            QMessageBox.information(self, "Selecciona un origen", "Primero selecciona un archivo de vídeo o una webcam.")
            return
        if self.worker and self.worker.isRunning():
            return
        self.worker = DetectionWorker(self.source, self.lanes)
        self.worker.frame_ready.connect(self.on_frame_ready)
        self.worker.status_changed.connect(self.status_label.setText)
        self.worker.error_occurred.connect(self.show_worker_error)
        self.worker.finished.connect(self.on_worker_finished)
        self.worker.start()
        self.start_btn.setEnabled(False)
        self.pause_btn.setEnabled(True)
        self.pause_btn.setText("Pausar")
        self.stop_btn.setEnabled(True)
        self.status_label.setText("Iniciando detector YOLO26n…")

    def toggle_pause(self):
        if not self.worker or not self.worker.isRunning():
            return
        if self.pause_btn.text() == "Pausar":
            self.worker.pause()
            self.pause_btn.setText("Reanudar")
            self.status_label.setText("Análisis pausado")
        else:
            self.worker.resume()
            self.pause_btn.setText("Pausar")
            self.status_label.setText("Reanudando análisis…")

    def stop_analysis(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.status_label.setText("Deteniendo análisis…")
            self.stop_btn.setEnabled(False)
            self.pause_btn.setEnabled(False)

    def on_worker_finished(self):
        self.start_btn.setEnabled(self.source is not None)
        self.pause_btn.setEnabled(False)
        self.pause_btn.setText("Pausar")
        self.stop_btn.setEnabled(False)

    def show_worker_error(self, message: str):
        self.status_label.setText("Error en el análisis")
        QMessageBox.critical(self, "Error de procesamiento", message)

    def on_frame_ready(self, image, detections, stats, fps):
        self.last_frame_size = (image.width(), image.height())
        self.canvas.set_frame(image, detections)
        self.car_stat.set_value(stats.get("cars", 0))
        self.moto_stat.set_value(stats.get("motorcycles", 0))
        self.light_stat.set_value(stats.get("traffic_lights", 0))
        self.fps_stat.set_value(f"{fps:.1f}")

    def begin_add_lane(self):
        if self.canvas.drawing:
            return
        if self.canvas.image is None:
            QMessageBox.information(self, "No hay imagen", "Inicia el análisis del vídeo o webcam para mostrar un fotograma antes de dibujar carriles.")
            return
        name, accepted = QInputDialog.getText(self, "Nuevo carril", "Nombre del carril:", text=f"Carril {len(self.lanes) + 1}")
        if not accepted or not name.strip():
            return
        self._pending_lane_name = name.strip()
        self.canvas.begin_drawing()
        self.finish_draw_btn.setEnabled(True)
        self.undo_point_btn.setEnabled(True)
        self.cancel_draw_btn.setEnabled(True)
        self.add_lane_btn.setEnabled(False)
        self.edit_vertices_btn.setEnabled(False)
        self.draft_label.setText("Dibuja el polígono: clic para añadir vértices")
        self.status_label.setText("Dibujo activo: marca al menos tres puntos dentro del vídeo.")

    def on_draft_changed(self, points):
        self.draft_label.setText(f"Puntos del nuevo carril: {len(points)}")

    def undo_draft_point(self):
        if self.canvas.draft_points:
            self.canvas.draft_points.pop()
            self.canvas.draft_changed.emit(self.canvas.draft_points)
            self.canvas.update()

    def finish_add_lane(self):
        if len(self.canvas.draft_points) < 3:
            QMessageBox.warning(self, "Polígono incompleto", "Un carril necesita al menos tres puntos. Continúa dibujando o cancela.")
            return
        points = self.canvas.finish_drawing()
        lane = new_lane(self._pending_lane_name, points)
        self.lanes.append(lane)
        self.selected_lane_id = lane["id"]
        self._end_drawing_ui()
        self._refresh_lanes()
        self.status_label.setText(f"{lane['name']} creado. Guarda las zonas para conservar la configuración.")

    def cancel_add_lane(self):
        self.canvas.cancel_drawing()
        self._end_drawing_ui()
        self.status_label.setText("Dibujo de carril cancelado.")

    def _end_drawing_ui(self):
        self.finish_draw_btn.setEnabled(False)
        self.undo_point_btn.setEnabled(False)
        self.cancel_draw_btn.setEnabled(False)
        self.add_lane_btn.setEnabled(True)
        self.edit_vertices_btn.setText("Editar vértices del seleccionado")
        self.edit_vertices_btn.setEnabled(self.selected_lane_id is not None)
        self.draft_label.clear()

    def select_lane(self, lane_id: str):
        if self.canvas.edit_vertices:
            self.canvas.set_vertex_editing(False)
            self.edit_vertices_btn.setText("Editar vértices del seleccionado")
        self.selected_lane_id = lane_id
        self.canvas.set_selected_lane(lane_id)
        for key, card in self.cards.items():
            card.set_selected(key == lane_id)
        self.edit_vertices_btn.setEnabled(True)
        self.rename_lane_btn.setEnabled(True)
        self.delete_lane_btn.setEnabled(True)

    def change_lane_setting(self, lane_id: str, key: str, value: bool):
        lane = next((item for item in self.lanes if item["id"] == lane_id), None)
        if lane is None:
            return
        lane[key] = value
        self.canvas.set_lanes(self.lanes)
        self._sync_worker_lanes()
        if key == "enabled":
            self.status_label.setText(f"{lane['name']}: análisis {'activado' if value else 'desactivado'}.")
        else:
            self.status_label.setText(f"{lane['name']}: polígono {'visible' if value else 'oculto'}.")

    def toggle_vertex_edit(self):
        if not self.selected_lane_id:
            return
        if self.canvas.image is None:
            QMessageBox.information(self, "No hay imagen", "Inicia el vídeo para poder editar los vértices sobre la imagen.")
            return
        active = not self.canvas.edit_vertices
        self.canvas.set_vertex_editing(active)
        self.edit_vertices_btn.setText("Terminar edición" if active else "Editar vértices del seleccionado")
        self.status_label.setText("Arrastra los puntos blancos para modificar la forma del carril." if active else "Edición de vértices finalizada.")

    def on_lane_points_changed(self, lane_id: str, points):
        lane = next((item for item in self.lanes if item["id"] == lane_id), None)
        if lane:
            lane["points"] = points
            self._sync_worker_lanes()

    def rename_selected_lane(self):
        lane = next((item for item in self.lanes if item["id"] == self.selected_lane_id), None)
        if not lane:
            return
        name, accepted = QInputDialog.getText(self, "Renombrar carril", "Nuevo nombre:", text=lane["name"])
        if accepted and name.strip():
            lane["name"] = name.strip()
            self._refresh_lanes()
            self.select_lane(lane["id"])

    def delete_selected_lane(self):
        lane = next((item for item in self.lanes if item["id"] == self.selected_lane_id), None)
        if not lane:
            return
        answer = QMessageBox.question(self, "Eliminar carril", f"¿Eliminar '{lane['name']}'?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.lanes = [item for item in self.lanes if item["id"] != self.selected_lane_id]
        self.selected_lane_id = None
        self.canvas.set_vertex_editing(False)
        self.edit_vertices_btn.setText("Editar vértices del seleccionado")
        self._refresh_lanes()
        self.status_label.setText("Carril eliminado.")

    def save_zone_file(self):
        if not self.lanes:
            QMessageBox.information(self, "Sin carriles", "Dibuja al menos un carril antes de guardar.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Guardar configuración de carriles", str(Path.cwd() / "zonas.json"), "JSON (*.json)")
        if not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"
        try:
            save_lanes(path, self.lanes, self.last_frame_size)
            self.status_label.setText(f"Configuración guardada: {path}")
        except Exception as exc:
            QMessageBox.critical(self, "No se pudo guardar", str(exc))

    def load_zone_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Cargar configuración de carriles", str(Path.cwd()), "JSON (*.json)")
        if not path:
            return
        try:
            self.lanes = load_lanes(path)
            self.selected_lane_id = self.lanes[0]["id"] if self.lanes else None
            self.canvas.set_vertex_editing(False)
            self.edit_vertices_btn.setText("Editar vértices del seleccionado")
            self._refresh_lanes()
            self.status_label.setText(f"Se cargaron {len(self.lanes)} carriles desde {Path(path).name}.")
        except Exception as exc:
            QMessageBox.critical(self, "No se pudo cargar", str(exc))

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Semáforo inteligente")
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
