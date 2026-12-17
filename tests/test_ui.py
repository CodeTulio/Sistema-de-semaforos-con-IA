import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from main import MainWindow


class MainWindowIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_simulation_updates_virtual_lights_demand_and_history(self):
        window = MainWindow()
        try:
            self.assertEqual(window.light_a.state.text(), "ROJO")
            self.assertEqual(window.light_b.state.text(), "ROJO")
            window.toggle_simulation()
            self.app.processEvents()
            self.assertEqual(window.light_a.state.text(), "VERDE")
            self.assertEqual(window.light_b.state.text(), "ROJO")
            self.assertIn("Vía A", window.demand_a_label.text())
            self.assertIn("Vía B", window.demand_b_label.text())
            self.assertTrue(window.decision_history.toPlainText().strip())
            window._stop_simulation()
        finally:
            window.close()


if __name__ == "__main__":
    unittest.main()
