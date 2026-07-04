import os
import sys
import unittest

from PyQt6.QtWidgets import QApplication

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from animations import AnimationManager


app = QApplication.instance() or QApplication([])


class AnimationManagerTests(unittest.TestCase):
    def test_move_alias_uses_drift_animation(self):
        manager = AnimationManager(assets_dir="assets")
        manager.load_form("gastly")
        manager.set_animation("move")
        self.assertEqual(manager.current_animation, "drift")


if __name__ == "__main__":
    unittest.main()
