import tempfile
import unittest
from pathlib import Path

from vision.zones import load_lanes, new_lane, save_lanes


class LaneApproachPersistenceTests(unittest.TestCase):
    def test_approach_is_saved_and_legacy_lanes_default_to_unassigned(self):
        lane = new_lane("Entrada", [[0.1, 0.1], [0.8, 0.1], [0.5, 0.8]])
        lane["approach"] = "B"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "zonas.json"
            save_lanes(path, [lane])
            self.assertEqual(load_lanes(path)[0]["approach"], "B")
            path.write_text('{"zones": [{"name": "Antiguo", "points": [[0,0],[1,0],[0,1]]}]}', encoding="utf-8")
            self.assertEqual(load_lanes(path)[0]["approach"], "")


if __name__ == "__main__":
    unittest.main()
