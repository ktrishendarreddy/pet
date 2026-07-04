"""
Cursor interaction system for the ghost desktop pet.

Handles: idle observation, curiosity, playfulness, fear, petting, and drag physics.
"""
import math
import random
from enum import Enum, auto

from PyQt6.QtCore import QPoint, QPointF


class CursorMode(Enum):
    IDLE = auto()
    CURIOUS = auto()
    PLAYFUL = auto()
    SCARED = auto()
    PETTING = auto()
    DRAGGING = auto()
    IGNORE = auto()


class CursorInteractionManager:
    PERSONAL_SPACE_MIN = 100
    PERSONAL_SPACE_MAX = 150
    OBSERVE_RADIUS = 500
    CURIOUS_RADIUS = 350
    SCARE_SPEED_THRESHOLD = 1200.0
    SCARE_APPROACH_DOT = 0.55
    PET_SPEED_MAX = 80.0
    INACTIVITY_IGNORE_SEC = 45.0

    def __init__(self, pet):
        self.pet = pet
        self.mode = CursorMode.IDLE
        self.mode_timer = 0.0

        self.head_turn = 0.0
        self.eye_offset_x = 0.0
        self.eye_offset_y = 0.0
        self.body_tilt = 0.0

        self.cursor_speed = 0.0
        self.cursor_velocity = QPointF(0.0, 0.0)
        self.last_cursor_pos = None
        self.last_interaction_time = 0.0
        self.idle_observe_timer = 0.0

        self.playful_phase = "chase"
        self.playful_orbit_angle = 0.0
        self.playful_target = QPoint()

        self.scare_timer = 0.0
        self.scare_opacity = 1.0
        self.scare_offset = QPointF(0.0, 0.0)

        self.petting_timer = 0.0
        self.is_hovering = False

        # Physics-based drag
        self.drag_active = False
        self.drag_velocity = QPointF(0.0, 0.0)
        self.drag_position = QPointF(0.0, 0.0)
        self.float_recovery = 0.0

    def reset_drag(self, pos: QPoint):
        self.drag_position = QPointF(float(pos.x()), float(pos.y()))
        self.drag_velocity = QPointF(0.0, 0.0)
        self.float_recovery = 0.0

    def begin_drag(self, cursor_pos: QPoint, offset: QPoint):
        self.drag_active = True
        self.mode = CursorMode.DRAGGING
        self.drag_position = QPointF(
            float(cursor_pos.x() - offset.x()),
            float(cursor_pos.y() - offset.y()),
        )

    def end_drag(self):
        self.drag_active = False
        self.float_recovery = 1.0
        self.mode = CursorMode.IDLE
        self.mode_timer = 0.0

    def update(self, dt: float, cursor_pos: QPoint, screen_rect, pet_center: QPoint):
        self._track_cursor(cursor_pos, dt)
        self.last_interaction_time += dt

        if self.drag_active:
            return self._update_drag(dt, cursor_pos)

        distance = self._distance(cursor_pos, pet_center)
        hovering = self._is_hovering_pet(cursor_pos)

        if hovering and self.cursor_speed < self.PET_SPEED_MAX:
            self._enter_mode(CursorMode.PETTING, 3.0)
            self.petting_timer = 3.0
            self.last_interaction_time = 0.0

        if self._should_scare(cursor_pos, pet_center, distance):
            self._enter_mode(CursorMode.SCARED, 1.2)
            self.scare_timer = 1.2
            retreat = self._retreat_vector(pet_center, cursor_pos)
            self.scare_offset = QPointF(retreat[0] * 40.0, retreat[1] * 40.0)
            self.last_interaction_time = 0.0

        if self.mode == CursorMode.SCARED:
            return self._update_scared(dt)

        if self.mode == CursorMode.PETTING:
            return self._update_petting(dt, distance)

        if self.last_interaction_time > self.INACTIVITY_IGNORE_SEC:
            self._enter_mode(CursorMode.IGNORE, 0.0)
            return self._update_ignore(dt, cursor_pos, pet_center)

        if self.mode == CursorMode.PLAYFUL:
            return self._update_playful(dt, cursor_pos, pet_center)

        if distance < self.CURIOUS_RADIUS and self.cursor_speed > 200:
            self._enter_mode(CursorMode.PLAYFUL, 2.5)
            self.playful_phase = "chase"
            self.playful_orbit_angle = random.uniform(0, math.tau)
            self.last_interaction_time = 0.0

        if distance < self.CURIOUS_RADIUS:
            self._enter_mode(CursorMode.CURIOUS, 0.0)
            return self._update_curious(dt, cursor_pos, pet_center, distance)

        self._enter_mode(CursorMode.IDLE, 0.0)
        return self._update_idle(dt, cursor_pos, pet_center, distance)

    def _enter_mode(self, mode: CursorMode, duration: float):
        if self.mode != mode:
            self.mode = mode
            self.mode_timer = duration

    def _track_cursor(self, cursor_pos: QPoint, dt: float):
        if self.last_cursor_pos is None:
            self.last_cursor_pos = cursor_pos
            return
        dx = cursor_pos.x() - self.last_cursor_pos.x()
        dy = cursor_pos.y() - self.last_cursor_pos.y()
        if dt > 0:
            self.cursor_speed = math.hypot(dx, dy) / dt
            self.cursor_velocity = QPointF(dx / dt, dy / dt)
        self.last_cursor_pos = cursor_pos

    def _distance(self, a: QPoint, b: QPoint) -> float:
        return math.hypot(a.x() - b.x(), a.y() - b.y())

    def _is_hovering_pet(self, cursor_pos: QPoint) -> bool:
        local = self.pet.mapFromGlobal(cursor_pos)
        return self.pet.mask().contains(local)

    def _should_scare(self, cursor_pos, pet_center, distance) -> bool:
        if distance > 250:
            return False
        if self.cursor_speed < self.SCARE_SPEED_THRESHOLD:
            return False
        to_pet_x = pet_center.x() - cursor_pos.x()
        to_pet_y = pet_center.y() - cursor_pos.y()
        dist = math.hypot(to_pet_x, to_pet_y) or 1.0
        to_pet = QPointF(to_pet_x / dist, to_pet_y / dist)
        vel_len = math.hypot(self.cursor_velocity.x(), self.cursor_velocity.y()) or 1.0
        vel_dir = QPointF(self.cursor_velocity.x() / vel_len, self.cursor_velocity.y() / vel_len)
        dot = to_pet.x() * vel_dir.x() + to_pet.y() * vel_dir.y()
        return dot > self.SCARE_APPROACH_DOT

    def _retreat_vector(self, pet_center, cursor_pos):
        dx = pet_center.x() - cursor_pos.x()
        dy = pet_center.y() - cursor_pos.y()
        dist = math.hypot(dx, dy) or 1.0
        return dx / dist, dy / dist

    def _smooth_approach(self, current, target, rate, dt):
        return current + (target - current) * min(1.0, rate * dt)

    def _update_idle(self, dt, cursor_pos, pet_center, distance):
        self.idle_observe_timer += dt
        
        # Hover behavior: look at cursor with small head rotation
        if distance < 200:
            target_head_turn = self._angle_toward(pet_center, cursor_pos) * 0.5
            self.head_turn = self._smooth_approach(
                self.head_turn,
                target_head_turn,
                4.0, dt,
            )
        else:
            # Decay head turn back to zero when cursor is far
            self.head_turn = self._smooth_approach(self.head_turn, 0.0, 2.0, dt)
        
        if self.idle_observe_timer > random.uniform(2.5, 5.0):
            self.idle_observe_timer = 0.0
            if random.random() < 0.4 and distance < self.OBSERVE_RADIUS:
                self.head_turn += random.uniform(-5.0, 5.0)

        self._update_eye_tracking(cursor_pos, pet_center, dt, strength=0.15)

        return {
            "mode": CursorMode.IDLE,
            "head_turn": self.head_turn,
            "body_tilt": self.body_tilt,
            "eye_offset_x": self.eye_offset_x,
            "eye_offset_y": self.eye_offset_y,
            "move_target": None,
            "move_speed": 0.0,
            "animation": "idle",
            "opacity": 1.0,
            "speed_modifier": 1.0,
            "sprite_offset": QPointF(0.0, 0.0),
        }

    def _update_curious(self, dt, cursor_pos, pet_center, distance):
        self.body_tilt = self._smooth_approach(
            self.body_tilt,
            self._angle_toward(pet_center, cursor_pos) * 0.6,
            4.0, dt,
        )
        self._update_eye_tracking(cursor_pos, pet_center, dt, strength=0.35)

        keep_away = (self.PERSONAL_SPACE_MIN + self.PERSONAL_SPACE_MAX) / 2.0
        dx = cursor_pos.x() - pet_center.x()
        dy = cursor_pos.y() - pet_center.y()
        dist = math.hypot(dx, dy) or 1.0
        target_x = int(cursor_pos.x() - (dx / dist) * keep_away - self.pet.width() / 2)
        target_y = int(cursor_pos.y() - (dy / dist) * keep_away - self.pet.height() / 2)

        speed = 1.4 if distance > keep_away + 20 else 0.6

        return {
            "mode": CursorMode.CURIOUS,
            "head_turn": self.head_turn,
            "body_tilt": self.body_tilt,
            "eye_offset_x": self.eye_offset_x,
            "eye_offset_y": self.eye_offset_y,
            "move_target": QPoint(target_x, target_y),
            "move_speed": speed,
            "animation": "drift",
            "opacity": 1.0,
            "speed_modifier": 0.85,
            "sprite_offset": QPointF(0.0, 0.0),
        }

    def _update_playful(self, dt, cursor_pos, pet_center):
        self.mode_timer -= dt
        keep_away = self.PERSONAL_SPACE_MIN

        if self.playful_phase == "chase":
            dx = cursor_pos.x() - pet_center.x()
            dy = cursor_pos.y() - pet_center.y()
            dist = math.hypot(dx, dy) or 1.0
            if dist < keep_away + 30:
                self.playful_phase = "circle"
                self.playful_orbit_angle = math.atan2(dy, dx)
            target_x = int(cursor_pos.x() - (dx / dist) * (keep_away + 40) - self.pet.width() / 2)
            target_y = int(cursor_pos.y() - (dy / dist) * (keep_away + 40) - self.pet.height() / 2)
            anim = "drift"
            speed = 3.5
        else:
            self.playful_orbit_angle += dt * 2.2
            orbit_r = keep_away + 50
            ox = cursor_pos.x() + math.cos(self.playful_orbit_angle) * orbit_r
            oy = cursor_pos.y() + math.sin(self.playful_orbit_angle) * orbit_r
            target_x = int(ox - self.pet.width() / 2)
            target_y = int(oy - self.pet.height() / 2)
            anim = "mischief"
            speed = 2.8
            if self.mode_timer <= 0.8:
                self.playful_phase = "chase"

        if self.mode_timer <= 0:
            self.mode = CursorMode.IDLE

        self.body_tilt = self._smooth_approach(self.body_tilt, 12.0, 5.0, dt)

        return {
            "mode": CursorMode.PLAYFUL,
            "head_turn": self.head_turn,
            "body_tilt": self.body_tilt,
            "eye_offset_x": self.eye_offset_x,
            "eye_offset_y": self.eye_offset_y,
            "move_target": QPoint(target_x, target_y),
            "move_speed": speed,
            "animation": anim,
            "opacity": 1.0,
            "speed_modifier": 1.2,
            "sprite_offset": QPointF(math.sin(self.playful_orbit_angle) * 3, 0),
        }

    def _update_scared(self, dt):
        self.scare_timer -= dt
        t = max(0.0, self.scare_timer / 1.2)
        self.scare_opacity = 0.35 + 0.65 * (1.0 - t)
        self.scare_offset *= 0.88

        if self.scare_timer <= 0:
            self.mode = CursorMode.IDLE
            self.scare_opacity = 1.0
            self.scare_offset = QPointF(0.0, 0.0)

        return {
            "mode": CursorMode.SCARED,
            "head_turn": -15.0,
            "body_tilt": -10.0,
            "eye_offset_x": 0.0,
            "eye_offset_y": 0.0,
            "move_target": None,
            "move_speed": 0.0,
            "animation": "mouse",
            "opacity": self.scare_opacity,
            "speed_modifier": 0.3,
            "sprite_offset": self.scare_offset,
        }

    def _update_petting(self, dt, distance):
        self.petting_timer -= dt
        if self.petting_timer <= 0:
            self.mode = CursorMode.IDLE

        # Soft eyes, relaxed expression, reduced movement
        return {
            "mode": CursorMode.PETTING,
            "head_turn": 0.0,
            "body_tilt": 0.0,
            "eye_offset_x": 0.0,
            "eye_offset_y": 3.0,  # Softer eye expression
            "move_target": None,
            "move_speed": 0.0,
            "animation": "blank",  # Relaxed expression
            "opacity": 1.0,
            "speed_modifier": 0.3,  # Reduced movement speed
            "sprite_offset": QPointF(0.0, 0.5),  # Gentle float
        }

    def _update_ignore(self, dt, cursor_pos, pet_center):
        self.head_turn = self._smooth_approach(self.head_turn, 0.0, 2.0, dt)
        self.eye_offset_x = self._smooth_approach(self.eye_offset_x, 0.0, 3.0, dt)
        self.eye_offset_y = self._smooth_approach(self.eye_offset_y, 0.0, 3.0, dt)
        return {
            "mode": CursorMode.IGNORE,
            "head_turn": self.head_turn,
            "body_tilt": 0.0,
            "eye_offset_x": self.eye_offset_x,
            "eye_offset_y": self.eye_offset_y,
            "move_target": None,
            "move_speed": 0.0,
            "animation": "idle",
            "opacity": 1.0,
            "speed_modifier": 1.0,
            "sprite_offset": QPointF(0.0, 0.0),
        }

    def _update_drag(self, dt, cursor_pos):
        target = QPointF(
            float(cursor_pos.x() - self.pet.drag_offset.x()),
            float(cursor_pos.y() - self.pet.drag_offset.y()),
        )
        # Smooth physics-based drag with no snapping
        accel = 25.0  # Slightly higher for more responsive feel
        self.drag_velocity += (target - self.drag_position) * accel * dt
        self.drag_velocity *= max(0.0, 1.0 - 8.0 * dt)  # Damping
        self.drag_position += self.drag_velocity * dt

        return {
            "mode": CursorMode.DRAGGING,
            "head_turn": 0.0,
            "body_tilt": 0.0,
            "eye_offset_x": 0.0,
            "eye_offset_y": 0.0,
            "move_target": QPoint(int(self.drag_position.x()), int(self.drag_position.y())),
            "move_speed": 999.0,
            "animation": "drift",
            "opacity": 1.0,
            "speed_modifier": 0.7,
            "sprite_offset": QPointF(0.0, 0.0),
            "snap": False,  # No snapping for smooth physics
        }

    def apply_float_recovery(self, dt):
        """Decay drag velocity after release for natural floating settle."""
        if self.float_recovery <= 0:
            return QPointF(0.0, 0.0)
        self.float_recovery = max(0.0, self.float_recovery - dt * 1.2)
        self.drag_velocity *= max(0.0, 1.0 - 3.0 * dt)  # Gentle decay for floating recovery
        return self.drag_velocity * dt

    def _update_eye_tracking(self, cursor_pos, pet_center, dt, strength=0.2):
        dx = max(-1.0, min(1.0, (cursor_pos.x() - pet_center.x()) / 120.0))
        dy = max(-1.0, min(1.0, (cursor_pos.y() - pet_center.y()) / 120.0))
        self.eye_offset_x = self._smooth_approach(self.eye_offset_x, dx * 4.0 * strength, 6.0, dt)
        self.eye_offset_y = self._smooth_approach(self.eye_offset_y, dy * 3.0 * strength, 6.0, dt)

    @staticmethod
    def _angle_toward(origin, target):
        dx = target.x() - origin.x()
        dy = target.y() - origin.y()
        return math.degrees(math.atan2(dy, dx)) * 0.08
