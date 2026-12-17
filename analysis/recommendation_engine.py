from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TimingConfig:
    min_green_s: float = 8.0
    max_green_s: float = 35.0
    yellow_s: float = 3.0
    all_red_s: float = 1.5
    starvation_s: float = 50.0
    demand_margin: float = 1.0

    def __post_init__(self) -> None:
        if self.min_green_s <= 0 or self.max_green_s < self.min_green_s:
            raise ValueError("El verde máximo debe ser >= al mínimo y ambos positivos.")
        if self.yellow_s <= 0 or self.all_red_s < 0 or self.starvation_s <= 0:
            raise ValueError("Amarillo y espera máxima deben ser positivos; despeje no negativo.")


class RecommendationEngine:
    """Compara demanda ponderada y espera; no depende de YOLO ni de Qt."""

    def __init__(self, config: TimingConfig | None = None):
        self.config = config or TimingConfig()

    def recommend(self, traffic: dict[str, dict[str, Any]], current: str, now: float,
                  green_started: float, last_served: dict[str, float]) -> tuple[str, str]:
        other = "B" if current == "A" else "A"
        current_data, other_data = traffic.get(current, {}), traffic.get(other, {})
        if not current_data.get("available") or not other_data.get("available"):
            return current, "Decisión conservadora: configure zonas para ambas vías."
        current_wait = float(current_data.get("average_wait_s") or 0.0)
        other_wait = float(other_data.get("average_wait_s") or 0.0)
        current_score = float(current_data.get("demand_score") or 0.0)
        other_score = float(other_data.get("demand_score") or 0.0)
        other_starved = now - last_served.get(other, now) >= self.config.starvation_s
        green_elapsed = now - green_started
        if other_starved:
            return other, f"Prioridad por espera prolongada en Vía {other}."
        if other_score >= current_score + self.config.demand_margin and (other_wait > current_wait or other_score > current_score * 1.25):
            return other, f"Mayor demanda estimada en Vía {other} (incluye vehículos esperando)."
        if other_wait >= current_wait + self.config.min_green_s:
            return other, f"Mayor tiempo de espera estimado en Vía {other}."
        return current, f"Se mantiene Vía {current}: demanda equilibrada o prioridad de fase mínima."
