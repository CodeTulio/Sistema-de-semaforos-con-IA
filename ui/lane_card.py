from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout


class LaneCard(QFrame):
    selected = Signal(str)
    setting_changed = Signal(str, str, bool)
    approach_changed = Signal(str, str)

    def __init__(self, lane: dict, color: QColor, is_selected: bool = False, parent=None):
        super().__init__(parent)
        self.lane_id = lane["id"]
        self.setObjectName("LaneCard")
        self.setProperty("selected", is_selected)
        self.setStyleSheet("""
            QFrame#LaneCard { background: #1B2430; border: 1px solid #2C3949; border-radius: 9px; }
            QFrame#LaneCard[selected="true"] { border: 1px solid #4EA1FF; background: #202D3D; }
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 9, 10, 9)
        root.setSpacing(8)

        header = QHBoxLayout()
        dot = QLabel("●")
        dot.setStyleSheet(f"color: {color.name()}; font-size: 18px;")
        self.select_button = QPushButton(lane["name"])
        self.select_button.setObjectName("LaneSelect")
        self.select_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.select_button.setStyleSheet("text-align: left; font-weight: 600; padding: 3px 2px; background: transparent; border: none;")
        self.select_button.clicked.connect(lambda: self.selected.emit(self.lane_id))
        header.addWidget(dot)
        header.addWidget(self.select_button, 1)
        root.addLayout(header)

        controls = QHBoxLayout()
        self.visible_check = QCheckBox("Ver")
        self.visible_check.setChecked(bool(lane.get("visible", True)))
        self.visible_check.setToolTip("Mostrar u ocultar el polígono en el vídeo. No afecta al análisis.")
        self.enabled_check = QCheckBox("Analizar")
        self.enabled_check.setChecked(bool(lane.get("enabled", True)))
        self.enabled_check.setToolTip("Incluir o excluir las detecciones de este carril.")
        self.visible_check.toggled.connect(lambda value: self.setting_changed.emit(self.lane_id, "visible", value))
        self.enabled_check.toggled.connect(lambda value: self.setting_changed.emit(self.lane_id, "enabled", value))
        controls.addWidget(self.visible_check)
        controls.addStretch(1)
        controls.addWidget(self.enabled_check)
        root.addLayout(controls)

        approach_row = QHBoxLayout()
        approach_row.addWidget(QLabel("Asignar a:"))
        self.approach_combo = QComboBox()
        self.approach_combo.addItem("Sin asignar", "")
        self.approach_combo.addItem("Vía A", "A")
        self.approach_combo.addItem("Vía B", "B")
        current = lane.get("approach", "")
        self.approach_combo.setCurrentIndex(max(0, self.approach_combo.findData(current)))
        self.approach_combo.currentIndexChanged.connect(
            lambda _index: self.approach_changed.emit(self.lane_id, self.approach_combo.currentData())
        )
        approach_row.addWidget(self.approach_combo, 1)
        root.addLayout(approach_row)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()
