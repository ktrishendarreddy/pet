import math
import random
from collections import deque, Counter
from datetime import datetime

# Natural emotion transition graph — only adjacent emotions are reachable.
EMOTION_GRAPH = {
    "relaxed":    ["curious", "sleepy", "playful", "blank"],
    "blank":      ["relaxed", "curious", "sleepy"],
    "curious":    ["relaxed", "playful", "mischievous", "sneaky"],
    "playful":    ["relaxed", "curious", "mischievous", "excited"],
    "mischievous":["relaxed", "playful", "sneaky", "chaotic"],
    "sneaky":     ["relaxed", "mischievous", "curious", "sleepy"],
    "sleepy":     ["relaxed", "blank", "sad"],
    "sad":        ["relaxed", "sleepy", "blank"],
    "chaotic":    ["playful", "mischievous", "relaxed"],
    "excited":    ["playful", "curious", "relaxed"],
}

# Transition bridge emotions for abrupt requests
TRANSITION_BRIDGES = {
    ("mischievous", "sleepy"): ["relaxed"],
    ("chaotic", "sleepy"): ["playful", "relaxed"],
    ("playful", "sad"): ["relaxed"],
    ("mischievous", "sad"): ["relaxed"],
    ("chaotic", "sad"): ["playful", "relaxed"],
    ("excited", "sleepy"): ["relaxed"],
}


class BehaviorManager:
    MAX_CONSECUTIVE_REPEAT = 2

    def __init__(self, pet):
        self.pet = pet
        self.current_emotion = "relaxed"
        self.target_emotion = "relaxed"
        self.transition_emotion = None
        self.transition_progress = 1.0
        self.current_action = "idle"
        self.idle_time = 0.0
        self.mood_timer = random.uniform(5.0, 9.0)
        self.cooldowns = {
            "relaxed": 0.0,
            "curious": 0.0,
            "mischievous": 0.0,
            "excited": 0.0,
            "sleepy": 0.0,
            "playful": 0.0,
            "sneaky": 0.0,
            "chaotic": 0.0,
            "sad": 0.0,
            "blank": 0.0,
        }
        self.recent_actions = deque(maxlen=6)
        self.behavior_memory = Counter()
        self.personality = {
            "curiosity": 0.8,
            "mischief": 0.9,
            "energy": 0.7,
            "sleepiness_rate": 0.3,
        }
        self.activity_intensity = "normal"
        self.cursor_speed = 0.0
        self.last_cursor_pos = None
        self.last_action = None
        self.transition_duration = 1.5

    def set_intensity(self, intensity):
        self.activity_intensity = intensity or "normal"

    def note_interaction(self, amount=1.0):
        self.idle_time = max(0.0, self.idle_time - amount * 0.8)

    def get_display_emotion(self):
        if self.transition_progress < 1.0 and self.transition_emotion:
            return self.transition_emotion
        return self.current_emotion

    def get_blend_factor(self):
        return self.transition_progress

    def update(self, dt, screen_rect, cursor_pos):
        self.idle_time += dt
        self._tick_cooldowns(dt)
        self._track_cursor(cursor_pos)
        self._update_transition(dt)

        if self.mood_timer > 0.0:
            self.mood_timer -= dt
            if self.mood_timer <= 0.0:
                self._choose_emotion(screen_rect, cursor_pos)
            return self.get_display_emotion(), self.current_action

        self._choose_emotion(screen_rect, cursor_pos)
        return self.get_display_emotion(), self.current_action

    def _update_transition(self, dt):
        if self.transition_progress >= 1.0:
            return
        self.transition_progress = min(
            1.0,
            self.transition_progress + dt / self.transition_duration,
        )
        if self.transition_progress >= 1.0:
            self.current_emotion = self.target_emotion
            self.transition_emotion = None

    def _start_transition(self, new_emotion):
        if new_emotion == self.current_emotion:
            return

        bridge = self._find_bridge(self.current_emotion, new_emotion)
        if bridge:
            self.transition_emotion = bridge
            self.target_emotion = new_emotion
            self.transition_progress = 0.0
            self.transition_duration = random.uniform(1.0, 2.0)
        elif new_emotion in EMOTION_GRAPH.get(self.current_emotion, []):
            self.transition_emotion = new_emotion
            self.target_emotion = new_emotion
            self.transition_progress = 0.0
            self.transition_duration = random.uniform(0.8, 1.5)
        else:
            self.transition_emotion = "relaxed"
            self.target_emotion = new_emotion
            self.transition_progress = 0.0
            self.transition_duration = random.uniform(1.2, 2.0)

    def _find_bridge(self, src, dst):
        key = (src, dst)
        if key in TRANSITION_BRIDGES:
            return TRANSITION_BRIDGES[key][0]
        if dst in EMOTION_GRAPH.get(src, []):
            return dst
        return "relaxed"

    def _tick_cooldowns(self, dt):
        for key in self.cooldowns:
            self.cooldowns[key] = max(0.0, self.cooldowns[key] - dt)

    def _track_cursor(self, cursor_pos):
        if cursor_pos is None or self.last_cursor_pos is None:
            self.last_cursor_pos = cursor_pos
            return
        dx = cursor_pos.x() - self.last_cursor_pos.x()
        dy = cursor_pos.y() - self.last_cursor_pos.y()
        self.cursor_speed = math.hypot(dx, dy)
        self.last_cursor_pos = cursor_pos

    def _consecutive_count(self, emotion):
        count = 0
        for past in reversed(self.recent_actions):
            if past == emotion:
                count += 1
            else:
                break
        return count

    def _choose_emotion(self, screen_rect, cursor_pos):
        hour = datetime.now().hour
        late_night = hour < 6 or hour > 22
        near_cursor = self._distance_to_cursor(cursor_pos) < 230
        cursor_motion = min(1.0, self.cursor_speed / 800.0)
        idle_pressure = min(1.0, self.idle_time / 90.0)

        weights = {
            "mischievous": 0.30,
            "playful": 0.20,
            "curious": 0.15,
            "relaxed": 0.15,
            "sneaky": 0.08,
            "sleepy": 0.07,
            "sad": 0.04,
            "chaotic": 0.01,
            "blank": 0.10,
        }

        if near_cursor:
            weights["curious"] *= 1.7
            weights["playful"] *= 1.2
            weights["relaxed"] *= 0.8
        if late_night:
            weights["sleepy"] *= 2.4
            weights["sad"] *= 1.4
            weights["playful"] *= 0.7
            weights["relaxed"] *= 1.2
        if idle_pressure > 0.6:
            weights["sleepy"] *= 1.6
            weights["relaxed"] *= 1.3
            weights["sad"] *= 1.4
            weights["playful"] *= 0.6
        if cursor_motion > 0.5:
            weights["curious"] *= 1.5
            weights["playful"] *= 1.1

        intensity_factor = {"calm": 0.6, "normal": 1.0, "chaos": 1.8}.get(self.activity_intensity, 1.0)
        weights["chaotic"] *= intensity_factor
        weights["mischievous"] *= intensity_factor
        weights["playful"] *= intensity_factor

        if self.activity_intensity == "calm":
            weights["relaxed"] *= 1.8
            weights["sleepy"] *= 1.4
            weights["mischievous"] *= 0.4
            weights["chaotic"] *= 0.2

        # Restrict to reachable emotions from current state
        reachable = set(EMOTION_GRAPH.get(self.current_emotion, list(weights.keys())))
        reachable.add(self.current_emotion)
        for emotion in list(weights.keys()):
            if emotion not in reachable:
                weights[emotion] *= 0.15

        # Penalize recent repeats — never more than 2 consecutive
        for emotion in weights:
            repeats = self._consecutive_count(emotion)
            if repeats >= self.MAX_CONSECUTIVE_REPEAT:
                weights[emotion] = 0.0
            elif repeats == 1:
                weights[emotion] *= 0.35
            elif self.behavior_memory[emotion] > 3:
                weights[emotion] *= 0.6

        if self.last_action is not None and self.last_action in weights:
            weights[self.last_action] *= 0.3

        for emotion, cooldown in self.cooldowns.items():
            if cooldown > 0.0 and emotion in weights:
                weights[emotion] *= 0.2

        total = sum(max(0.001, value) for value in weights.values())
        pick = random.random() * total
        running = 0.0
        chosen = "relaxed"
        for emotion, value in weights.items():
            running += max(0.001, value)
            if running >= pick:
                chosen = emotion
                break

        self._start_transition(chosen)
        self.current_action = self._action_for_emotion(chosen)
        self.recent_actions.append(chosen)
        self.behavior_memory[chosen] += 1
        self.last_action = chosen

        if chosen in ["mischievous", "chaotic", "sneaky"]:
            self.cooldowns[chosen] = random.uniform(5.0, 10.0)
        elif chosen == "sleepy":
            self.cooldowns[chosen] = random.uniform(8.0, 15.0)
        else:
            self.cooldowns[chosen] = random.uniform(3.0, 7.0)

        duration = random.uniform(4.0, 8.0)
        if chosen in ["chaotic", "playful"]:
            duration = random.uniform(2.0, 4.0)
        elif chosen in ["sleepy", "sad"]:
            duration = random.uniform(6.0, 12.0)
        self.mood_timer = duration

    def _action_for_emotion(self, emotion):
        mapping = {
            "relaxed": "blank",
            "curious": "watch",
            "mischievous": "peek",
            "excited": "dash",
            "sleepy": "sleep",
            "playful": "bounce",
            "sneaky": "hide",
            "chaotic": "burst",
            "sad": "sigh",
            "blank": "idle",
        }
        return mapping.get(emotion, "blank")

    def _distance_to_cursor(self, cursor_pos):
        if cursor_pos is None or self.pet is None:
            return 10000.0
        center = self.pet.pos() + self.pet.rect().center()
        dx = cursor_pos.x() - center.x()
        dy = cursor_pos.y() - center.y()
        return math.hypot(dx, dy)
