import unittest

from analysis.recommendation_engine import TimingConfig
from simulation.traffic_controller import Phase, TrafficController


class TrafficControllerTests(unittest.TestCase):
    def setUp(self):
        self.config = TimingConfig(min_green_s=2, max_green_s=5, yellow_s=1, all_red_s=1,
                                   starvation_s=100, demand_margin=1)
        self.traffic = {
            "A": {"available": True, "demand_score": 2, "average_wait_s": 0},
            "B": {"available": True, "demand_score": 12, "average_wait_s": 3},
        }

    def assert_safe(self, snapshot):
        self.assertFalse(snapshot["lights"]["A"] == "green" and snapshot["lights"]["B"] == "green")

    def test_demand_switch_uses_yellow_then_all_red(self):
        controller = TrafficController(self.config, start_time=0)
        before_minimum = controller.tick(1.9, self.traffic)
        self.assertEqual(before_minimum["phase"], Phase.GREEN_A.value)
        first = controller.tick(2, self.traffic)
        self.assertEqual(controller.phase, Phase.YELLOW_A)
        self.assert_safe(first)
        yellow_done = controller.tick(3, self.traffic)
        self.assertEqual(controller.phase, Phase.ALL_RED_TO_B)
        self.assertEqual(yellow_done["lights"], {"A": "red", "B": "red"})
        all_red_done = controller.tick(4, self.traffic)
        self.assertEqual(controller.phase, Phase.GREEN_B)
        self.assertEqual(all_red_done["lights"], {"A": "red", "B": "green"})
        self.assert_safe(all_red_done)

    def test_maximum_green_is_enforced_even_when_demand_balanced(self):
        controller = TrafficController(self.config, start_time=0)
        balanced = {key: {"available": True, "demand_score": 2, "average_wait_s": 0} for key in ("A", "B")}
        self.assertEqual(controller.tick(4.9, balanced)["phase"], Phase.GREEN_A.value)
        at_limit = controller.tick(5, balanced)
        self.assertEqual(at_limit["phase"], Phase.YELLOW_A.value)
        self.assertEqual(at_limit["next_transition_s"], 1)
        self.assert_safe(at_limit)

    def test_unavailable_measurements_do_not_cause_rapid_switch(self):
        controller = TrafficController(self.config, start_time=0)
        unknown = {"A": {"available": False}, "B": {"available": False}}
        self.assertEqual(controller.tick(2, unknown)["phase"], Phase.GREEN_A.value)
        self.assertEqual(controller.tick(4, unknown)["phase"], Phase.GREEN_A.value)


if __name__ == "__main__":
    unittest.main()
