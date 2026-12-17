import unittest

from analysis.traffic_analyzer import TrafficAnalyzer


class TrafficAnalyzerTests(unittest.TestCase):
    def setUp(self):
        self.analyzer = TrafficAnalyzer()
        self.lanes = [
            {"id": "lane-a", "approach": "A", "enabled": True},
            {"id": "lane-b", "approach": "B", "enabled": True},
        ]

    @staticmethod
    def detection(track_id=1, lane_id="lane-a", x=0.1):
        return {
            "class_id": 2, "track_id": track_id, "lane_id": lane_id,
            "accepted": True, "confirmed": True,
            "bbox": [x, 0.2, x + 0.1, 0.5],
        }

    def test_count_is_unique_per_track_and_estimates_stationary_wait(self):
        first = self.analyzer.update([self.detection()], self.lanes, 0.0)
        self.assertEqual(first["A"]["counted_total"], 1)
        self.analyzer.update([self.detection()], self.lanes, 0.7)
        repeated = self.analyzer.update([self.detection()], self.lanes, 1.8)
        self.assertEqual(repeated["A"]["counted_total"], 1)
        self.assertEqual(repeated["A"]["present"], 1)
        self.assertEqual(repeated["A"]["waiting"], 1)
        self.assertGreater(repeated["A"]["average_wait_s"], 1.0)

    def test_track_crossing_zones_is_not_counted_twice(self):
        self.analyzer.update([self.detection(lane_id="lane-a")], self.lanes, 0.0)
        result = self.analyzer.update([self.detection(lane_id="lane-b")], self.lanes, 0.2)
        self.assertEqual(result["A"]["counted_total"], 1)
        self.assertEqual(result["B"]["counted_total"], 0)
        self.assertEqual(result["B"]["present"], 1)

    def test_demand_score_includes_present_waiting_and_estimated_delay(self):
        detections = [self.detection(track_id=1), self.detection(track_id=2, x=0.4)]
        self.analyzer.update(detections, self.lanes, 0.0)
        self.analyzer.update(detections, self.lanes, 0.7)
        result = self.analyzer.update(detections, self.lanes, 2.2)
        self.assertEqual(result["A"]["present"], 2)
        self.assertEqual(result["A"]["waiting"], 2)
        self.assertEqual(result["A"]["demand_level"], "MEDIA")
        self.assertEqual(result["A"]["demand_trend"], "SUBE")
        self.assertIsNotNone(result["A"]["demand_score"])

    def test_wait_average_is_not_fabricated_without_waiting_tracks(self):
        result = self.analyzer.update([self.detection()], self.lanes, 0.0)
        self.assertIsNone(result["A"]["average_wait_s"])

    def test_unassigned_approach_is_explicitly_unavailable(self):
        result = self.analyzer.update([], [{"id": "x", "enabled": True, "approach": ""}], 0.0)
        self.assertFalse(result["A"]["available"])
        self.assertIsNone(result["A"]["present"])
        self.assertEqual(result["A"]["demand_level"], "SIN CONFIGURAR")


if __name__ == "__main__":
    unittest.main()
