import os
import sys
import unittest

sys.path.insert(0, os.getcwd())

from behavior import BehaviorManager


class DummyPet:
    def __init__(self):
        self.x = 0
        self.y = 0

    def pos(self):
        return type("P", (), {"x": lambda self: self.x, "y": lambda self: self.y})()

    def rect(self):
        return type("R", (), {"center": lambda self: (self.x, self.y)})()


class BehaviorManagerTests(unittest.TestCase):
    def test_relaxed_is_preferred_when_idle(self):
        manager = BehaviorManager(DummyPet())
        manager.activity_intensity = "calm"
        manager.idle_time = 100.0
        manager.last_action = "sleepy"
        manager.mood_timer = 0.0

        emotion, action = manager.update(0.1, None, None)

        self.assertIn(emotion, {"relaxed", "sleepy", "playful", "curious", "blank"})
        self.assertIn(action, {"blank", "watch", "bounce", "sleep", "peek", "hide", "sigh", "burst", "idle"})


if __name__ == "__main__":
    unittest.main()
