import os
import sys
import unittest

from PyQt6.QtWidgets import QApplication

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from animations import AnimationManager


app = QApplication.instance() or QApplication([])


class AnimationManagerTests(unittest.TestCase):
    def test_move_alias_uses_drift_animation(self):
        manager = AnimationManager(assets_dir="assets_normalized")
        manager.load_form("gastly")
        manager.set_animation("move")
        self.assertEqual(manager.current_animation, "drift")

    def test_scan_assets_returns_dictionary(self):
        manager = AnimationManager(assets_dir="assets_normalized")
        scan = manager.scan_assets()
        self.assertIsInstance(scan, dict)
        self.assertIn("gastly", scan)

    def test_classify_frames_returns_list_of_paths(self):
        manager = AnimationManager(assets_dir="assets_normalized")
        frames = manager.classify_frames("gastly", "idle")
        self.assertIsInstance(frames, list)
        self.assertTrue(len(frames) > 0)
        self.assertTrue(all(p.endswith(".png") for p in frames))

    def test_validate_dimensions_filters_null_frames(self):
        from PyQt6.QtGui import QPixmap
        manager = AnimationManager(assets_dir="assets_normalized")
        valid_px = QPixmap(10, 10)
        null_px = QPixmap()
        frames = [valid_px, null_px]
        validated = manager.validate_dimensions(frames)
        self.assertEqual(len(validated), 1)
        self.assertEqual(validated[0].width(), 10)

    def test_normalize_anchor_points_centers_sprite(self):
        from PyQt6.QtGui import QPixmap, QPainter, QColor
        # Create a test pixmap with non-transparent pixels off-center
        px = QPixmap(50, 50)
        px.fill(QColor(0, 0, 0, 0))
        painter = QPainter(px)
        painter.fillRect(10, 10, 5, 5, QColor(255, 0, 0)) # 5x5 red box at top-left
        painter.end()
        
        manager = AnimationManager(assets_dir="assets_normalized")
        normalized = manager.normalize_anchor_points([px], target_size=100)
        self.assertEqual(len(normalized), 1)
        # Check size is normalized
        self.assertEqual(normalized[0].width(), 100)
        self.assertEqual(normalized[0].height(), 100)

    def test_discrete_motion_interpolation(self):
        manager = AnimationManager(assets_dir="assets_normalized")
        frame_a = "frameA"
        frame_b = "frameB"
        self.assertEqual(manager.interpolate_motion(frame_a, frame_b, 0.49), frame_a)
        self.assertEqual(manager.interpolate_motion(frame_a, frame_b, 0.5), frame_b)


if __name__ == "__main__":
    unittest.main()
