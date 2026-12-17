from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout


class VirtualTrafficLight(QFrame):
    """Representación gráfica local, sin conexión con hardware."""

    COLORS = {"red": "#F05252", "yellow": "#F2C14E", "green": "#35C982"}

    def __init__(self, approach: str, parent=None):
        super().__init__(parent)
        self.approach = approach
        self.setStyleSheet("QFrame { background:#1B2633; border:1px solid #344354; border-radius:9px; }")
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 7, 10, 7)
        lamps = QVBoxLayout()
        lamps.setSpacing(4)
        self.lamp_labels: dict[str, QLabel] = {}
        for color in ("red", "yellow", "green"):
            lamp = QLabel("●")
            lamp.setFixedSize(24, 22)
            lamp.setStyleSheet(f"color:#39424D; font-size:19px; border:none; background:transparent;")
            lamps.addWidget(lamp)
            self.lamp_labels[color] = lamp
        row.addLayout(lamps)
        info = QVBoxLayout()
        self.title = QLabel(f"VÍA {approach}")
        self.title.setStyleSheet("font-weight:700; font-size:14px; border:none;")
        self.state = QLabel("ROJO")
        self.state.setStyleSheet("font-size:11px; color:#B8C5D4; border:none;")
        info.addWidget(self.title)
        info.addWidget(self.state)
        row.addLayout(info, 1)
        self.set_state("red")

    def set_state(self, state: str) -> None:
        state = state if state in self.COLORS else "red"
        for name, label in self.lamp_labels.items():
            color = self.COLORS[name] if name == state else "#39424D"
            label.setStyleSheet(f"color:{color}; font-size:19px; border:none; background:transparent;")
        self.state.setText({"red": "ROJO", "yellow": "AMARILLO", "green": "VERDE"}[state])
        self.state.setStyleSheet(f"font-size:11px; font-weight:700; color:{self.COLORS[state]}; border:none;")
