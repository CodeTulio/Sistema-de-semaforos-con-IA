from __future__ import annotations

from enum import Enum
from typing import Any

from analysis.recommendation_engine import RecommendationEngine, TimingConfig


class Phase(str, Enum):
    GREEN_A = "GREEN_A"
    YELLOW_A = "YELLOW_A"
    ALL_RED_TO_B = "ALL_RED_TO_B"
    GREEN_B = "GREEN_B"
    YELLOW_B = "YELLOW_B"
    ALL_RED_TO_A = "ALL_RED_TO_A"


class TrafficController:
    """Máquina de fases virtual; un único reloj inyectable facilita pruebas."""

    def __init__(self, config: TimingConfig | None = None, start_time: float = 0.0):
        self.config = config or TimingConfig()
        self.engine = RecommendationEngine(self.config)
        self.phase = Phase.GREEN_A
        self.phase_started = start_time
        self.green_started = start_time
        self.last_served = {"A": start_time, "B": start_time - self.config.min_green_s}
        self.reason = "Inicio de simulación: Vía A habilitada."
        self.next_transition_s: float | None = self.config.min_green_s

    def tick(self, now: float, traffic: dict[str, dict[str, Any]]) -> dict[str, Any]:
        elapsed = max(0.0, now - self.phase_started)
        if self.phase in (Phase.GREEN_A, Phase.GREEN_B):
            current = "A" if self.phase == Phase.GREEN_A else "B"
            green_elapsed = max(0.0, now - self.green_started)
            if green_elapsed >= self.config.max_green_s:
                next_approach = "B" if current == "A" else "A"
                self._begin_yellow(current, now, f"Límite máximo de verde alcanzado; se cede a Vía {next_approach}.")
            elif green_elapsed >= self.config.min_green_s:
                selected, reason = self.engine.recommend(traffic, current, now, self.green_started, self.last_served)
                if selected != current:
                    self._begin_yellow(current, now, reason)
                else:
                    self.reason = reason
                    self.next_transition_s = max(0.0, self.config.max_green_s - green_elapsed)
            else:
                self.next_transition_s = self.config.min_green_s - green_elapsed
        elif self.phase in (Phase.YELLOW_A, Phase.YELLOW_B):
            remaining = self.config.yellow_s - elapsed
            if remaining <= 0:
                self.phase = Phase.ALL_RED_TO_B if self.phase == Phase.YELLOW_A else Phase.ALL_RED_TO_A
                self.phase_started = now
                self.reason = "Intervalo de despeje: ambas vías en rojo."
                self.next_transition_s = self.config.all_red_s
            else:
                self.next_transition_s = remaining
        else:
            remaining = self.config.all_red_s - elapsed
            if remaining <= 0:
                target = "B" if self.phase == Phase.ALL_RED_TO_B else "A"
                self.phase = Phase.GREEN_B if target == "B" else Phase.GREEN_A
                self.phase_started = now
                self.green_started = now
                self.last_served[target] = now
                self.reason = f"Vía {target} recibe el paso según la demanda y el tiempo de espera estimados."
                self.next_transition_s = self.config.min_green_s
            else:
                self.next_transition_s = remaining
        return self.snapshot(now)

    def _begin_yellow(self, current: str, now: float, reason: str) -> None:
        self.phase = Phase.YELLOW_A if current == "A" else Phase.YELLOW_B
        self.phase_started = now
        self.reason = reason
        self.next_transition_s = self.config.yellow_s

    def snapshot(self, now: float) -> dict[str, Any]:
        lights = {
            "A": "green" if self.phase == Phase.GREEN_A else "yellow" if self.phase == Phase.YELLOW_A else "red",
            "B": "green" if self.phase == Phase.GREEN_B else "yellow" if self.phase == Phase.YELLOW_B else "red",
        }
        current = "A" if lights["A"] == "green" else "B" if lights["B"] == "green" else None
        elapsed = max(0.0, now - (self.green_started if current else self.phase_started))
        return {
            "phase": self.phase.value,
            "lights": lights,
            "current_green": current,
            "elapsed_s": round(elapsed, 1),
            "next_transition_s": round(self.next_transition_s, 1) if self.next_transition_s is not None else None,
            "reason": self.reason,
            "phase_description": self._description(),
        }

    def _description(self) -> str:
        return {
            Phase.GREEN_A: "Vía A verde · Vía B roja",
            Phase.YELLOW_A: "Vía A amarilla · Vía B roja",
            Phase.ALL_RED_TO_B: "Despeje · ambas vías en rojo",
            Phase.GREEN_B: "Vía B verde · Vía A roja",
            Phase.YELLOW_B: "Vía B amarilla · Vía A roja",
            Phase.ALL_RED_TO_A: "Despeje · ambas vías en rojo",
        }[self.phase]
