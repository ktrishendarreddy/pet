import os
import sys
import math
import random
import threading
from PyQt6.QtWidgets import QWidget, QSystemTrayIcon
from PyQt6.QtCore import Qt, QTimer, QPoint, QPointF, QRect, QRectF
from PyQt6.QtGui import QPainter, QPixmap, QRegion, QIcon, QCursor, QColor, QFont, QFontMetrics

from save_manager import save_data, load_save
from animations import AnimationManager, resource_path
from particles import ParticleEngine
from menu import GhostMenu
from behavior import BehaviorManager
from cursor_interaction import CursorInteractionManager, CursorMode
from settings import (
    BEHAVIOR_TRIGGERS, FLOAT_SPEED, CHASE_SPEED, BOB_AMPLITUDE, BOB_SPEED,
    DRIFT_SPEED, DRIFT_PHASES, CURIOSITY_RADIUS, CURIOSITY_KEEP_AWAY,
    CURIOSITY_SPEED, MAX_TILT_ANGLE, BLINK_MIN_TICKS, BLINK_MAX_TICKS,
    BLINK_DURATION_TICKS, BUBBLE_SPAWN_RATE, TARGET_FPS, ANIMATION_SPEED,
    MOVE_SMOOTHING, FORM_SIZES,
)

PET_SCALE_FACTOR = 0.13

# Windows native Win32 APIs for active window coordinates (via ctypes)
IS_WINDOWS = sys.platform == "win32"
if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes
    
    def get_foreground_window_rect():
        try:
            hwnd = ctypes.windll.user32.GetForegroundWindow()
            if not hwnd:
                return None
            
            # Filter out taskbar or desktop windows if possible, but keep it simple
            rect = wintypes.RECT()
            ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
            return rect.left, rect.top, rect.right, rect.bottom
        except Exception:
            return None
else:
    def get_foreground_window_rect():
        return None

def play_retro_chuckle():
    """Plays an 8-bit sound chip spooky chuckle on Windows in a background thread."""
    if not IS_WINDOWS:
        return
    try:
        import winsound
        # Fast laughing beep sequences (pitch rises, then drops)
        notes = [700, 850, 1000, 1150, 950, 800]
        for note in notes:
            winsound.Beep(note, 45)
    except Exception as e:
        print(f"Error playing beep chuckle: {e}")

class GhostPet(QWidget):
    def __init__(self, data):
        super().__init__()
        self.data = data
        if "sleep_mode" not in self.data:
            self.data["sleep_mode"] = False
            
        # 1. Window styling flags
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | 
            Qt.WindowType.WindowStaysOnTopHint | 
            Qt.WindowType.Tool |
            Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setStyleSheet("background: transparent;")
        self.setMouseTracking(True)
        
        # 2. Controllers
        self.anim_manager = AnimationManager()
        self.anim_manager.load_form(self.data["form"])
        self.anim_manager.set_animation("idle")
        
        self.particles = ParticleEngine()
        self.behavior = BehaviorManager(self)
        self.behavior.set_intensity(self.data.get("behavior_mode", "normal"))
        self.cursor_mgr = CursorInteractionManager(self)
        self.current_emotion_state = self.behavior.current_emotion
        self.move_velocity = QPointF(0.0, 0.0)
        self.hover_smile = 0.0
        self.chat_dialog = None
        
        # Physics squash/stretch scaling factors
        self.squash_stretch_x = 1.0
        self.squash_stretch_y = 1.0
        
        # Movement physics state machine variables
        self.move_state = "idle"
        self.move_start_pos = QPoint()
        self.move_target_pos = QPoint()
        self.move_time = 0.0
        self.move_duration = 0.0
        self.move_total_dist = 0.0
        self.move_timer = 0.0
        self.move_dir = QPointF(0.0, 0.0)
        self.overshoot_displacement = 0.0
        
        # 3. Behavior States
        self.state = "floating"  # "floating", "wandering", "teleporting", "peeking", "hiding", "laughing", "spinning", "chase"
        self.state_timer = random.randint(120, 220)
        
        # Drift variables
        self.drift_phase = "drift_left"
        self.drift_timer = DRIFT_PHASES["drift_left"]
        self.drift_anchor = QPoint()
        
        # Teleport physics variables
        self.teleport_target = QPoint()
        self.teleport_phase = "grin"  # "grin", "fade_out", "invisible", "fade_in", "bounce"
        self.teleport_timer = 0.0
        self.current_opacity = 1.0
        self.teleport_scale = 1.0
        
        # Edge peeking variables
        self.peek_edge = "right"  # "left", "right", "top", "bottom"
        self.peek_offset = 0.0     # How far from edge
        
        # Hiding variables
        self.hide_rect = None
        self.hide_edge = "right"
        self.hide_startled = False
        
        # Mouse curiosity variables
        self.curiosity_angle = 0.0
        self.drift_accumulator = 0.0
        
        # Blink variables
        self.blink_timer = random.uniform(5.0, 12.0)  # First blink after 5-12 seconds
        self.blink_counter = 0.0
        self.blink_active = False
        self.blink_duration = 0.15  # 150ms blink duration
        self.first_blink_done = False

        # Sleep transitions
        self.sleep_state = "awake"  # "awake", "yawning", "entering", "sleeping", "waking"
        self.sleep_transition_timer = 0.0
        self.sleep_speed_modifier = 1.0
        self.sleep_yawn_timer = 0.0
        self.sleep_breathing_phase = 0.0

        # Emotion label variables for smooth cross-fading
        self.displayed_emotion = "relaxed"
        self.label_opacity = 0.0
        self.target_label_opacity = 1.0
        
        # Chaotic spin variables
        self.spin_angle = 0.0
        
        # Sine wave bobbing
        self.bob_index = 0.0
        self.bob_speed = BOB_SPEED
        self.bob_amplitude = BOB_AMPLITUDE
        
        # Glowing red eye pulse (for evolved forms)
        self.eye_glow_phase = 0.0
        
        # Screen position variables
        self.target_pos = QPoint()
        
        # Local sprite drawing offsets (for shake laugh effects)
        self.sprite_offset_x = 0.0
        self.sprite_offset_y = 0.0
        
        # Dragging variables
        self.drag_held = False
        self.drag_offset = QPoint()
        
        # Auto save variables
        self.save_timer = 0
        
        # Delta-time animation timing tracking
        from PyQt6.QtCore import QElapsedTimer
        self.elapsed_timer = QElapsedTimer()
        self.elapsed_timer.start()
        self.last_time = 0
        self.anim_accumulator = 0.0
        self.last_interaction_time = 0.0
        self.sleep_state = "awake"
        self.sleep_progress = 0.0
        self.sleep_timer = 0.0
        self.sleep_rest_pos = None
        self.emotion_label_text = "Blank 😐"
        self.emotion_label_alpha = 0.0
        self.emotion_label_timer = 0.0
        self.emotion_label_target_alpha = 0.0
        
        # 4. Shared Context/System Tray Menu
        self.context_menu = GhostMenu(self.data, self)
        
        # 5. System Tray Icon Setup
        self.tray_icon = QSystemTrayIcon(self)
        self.update_tray_icon()
        self.tray_icon.setContextMenu(self.context_menu)
        self.tray_icon.show()
        
        # Restore position or center on screen
        self.resize_window()
        screen_rect = self.screen().availableGeometry()
        if self.data["pos_x"] is not None and self.data["pos_y"] is not None:
            # Bounds check in case screen resolution changed
            px = max(screen_rect.left(), min(screen_rect.right() - self.width(), self.data["pos_x"]))
            py = max(screen_rect.top(), min(screen_rect.bottom() - self.height(), self.data["pos_y"]))
            self.move(px, py)
        else:
            cx = screen_rect.left() + (screen_rect.width() - self.width()) // 2
            cy = screen_rect.bottom() - self.height() - 50
            self.move(cx, cy)
            
        # 6. Clocks (Single unified loop targeted to 60 FPS)
        self.tick_timer = QTimer(self)
        self.tick_timer.timeout.connect(self.tick)
        self.tick_timer.start(int(1000.0 / TARGET_FPS))
        
        self.update_mask()
        
    def update_tray_icon(self):
        """Builds a temporary icon for the system tray from Gastly's first frame."""
        tray_pixmap = self.anim_manager.get_current_frame(self.get_base_render_scale() * 2.0)
        if not tray_pixmap.isNull():
            self.tray_icon.setIcon(QIcon(tray_pixmap))
        else:
            # Fallback blank icon if assets didn't load
            fallback = QPixmap(16, 16)
            fallback.fill(QColor(115, 62, 172))
            self.tray_icon.setIcon(QIcon(fallback))
            
    def get_base_render_scale(self):
        """Returns the base render scale for the active sprite frame, excluding teleport scaling."""
        form = self.data["form"]
        multiplier = self.data.get("scale_factor", 0.15) / 0.15
        
        # Use tight canvas source sizes: Gastly is 512, Gigantamax is 72, others are 48
        if form == "gastly":
            base_size = 512.0
        elif form == "gigantamax_gengar":
            base_size = 72.0
        else:
            base_size = 48.0
            
        scale = PET_SCALE_FACTOR * (512.0 / base_size) * multiplier
        return scale

    def get_render_scale(self):
        """Returns the current render scale for the active sprite frame, including teleport scaling."""
        return self.get_base_render_scale() * self.teleport_scale

    def resize_window(self):
        """Sizes QWidget bounds dynamically based on sprite display size plus fixed 10px margins (20px total) on each side."""
        canvas_size = self.anim_manager.form_canvas_sizes.get(self.data["form"])
        if canvas_size:
            canvas_w, canvas_h = canvas_size
        else:
            form = self.data["form"]
            if form == "gastly":
                canvas_w, canvas_h = 512, 1024
            elif form == "gigantamax_gengar":
                canvas_w, canvas_h = 72, 72
            else:
                canvas_w, canvas_h = 48, 48
        
        scale = self.get_base_render_scale()
        
        # Add 10px padding on each side (20px total) for particles
        padding = 20
        width = int(canvas_w * scale) + padding
        height = int(canvas_h * scale) + padding
        
        self.resize(width, height)

    def tick(self):
        # Calculate delta time
        current_time = self.elapsed_timer.elapsed()
        dt = (current_time - self.last_time) / 1000.0
        self.last_time = current_time

        # Clamp dt to avoid huge jumps on window lag
        dt = min(0.1, dt)

        # Delta-time animation update with frame interpolation
        self.anim_manager.update(dt)

        screen_rect = self.screen().availableGeometry()
        cursor_pos = QCursor.pos()
        
        sprite_w = self.anim_manager.get_sprite_size(self.get_base_render_scale())
        
        # Reset local drawing offsets
        self.sprite_offset_x = 0.0
        self.sprite_offset_y = 0.0
        
        # 1. Prepare a stable emotion state and update the floating label
        self.update_blink_system(dt)
        self.update_emotion_label(dt)

        pet_center = self.pos() + QPoint(self.width() // 2, self.height() // 2)
        cursor_result = None

        emotion = self.behavior.get_display_emotion()
        action = self.behavior.current_action

        in_active_state = self.state in ["teleporting", "peeking", "hiding", "laughing", "spinning", "wandering"]

        if self.drag_held:
            emotion = "curious"
            action = "watch"
            cursor_result = self.cursor_mgr.update(dt, cursor_pos, screen_rect, pet_center)
        elif self.data["sleep_mode"]:
            emotion = "sleepy"
            action = "sleep"
        elif self.sleep_state in ["entering", "sleeping", "waking"]:
            emotion = "sleepy"
            action = "sleep"
        elif self.data["stay_in_place"]:
            emotion = "relaxed"
            action = "blank"
        elif in_active_state:
            emotion = self.current_emotion_state
            action = self.behavior.current_action
        elif self.sleep_state == "awake":
            emotion, action = self.behavior.update(dt, screen_rect, cursor_pos)
            if not self.data["stay_in_place"]:
                cursor_result = self.cursor_mgr.update(dt, cursor_pos, screen_rect, pet_center)
                self.behavior.note_interaction(0.1)

        if self.current_emotion_state != emotion:
            self.current_emotion_state = emotion
            self.set_emotion_label(emotion)

        # 2. Cursor interaction overrides (drag, petting, scared, playful, curious)
        if cursor_result is not None:
            self._apply_cursor_interaction(cursor_result, dt, sprite_w)
        elif self.drag_held:
            self.state = "floating"
            self.anim_manager.set_animation("drift")
            self.spawn_shadow_trail()
            self.drift_anchor = self.pos()

        # Float recovery after drag release
        if not self.drag_held and self.cursor_mgr.float_recovery > 0:
            recovery = self.cursor_mgr.apply_float_recovery(dt)
            if abs(recovery.x()) > 0.1 or abs(recovery.y()) > 0.1:
                self.move(int(self.x() + recovery.x()), int(self.y() + recovery.y()))
        
        # 3. Main Behavior / State overrides / Sleep Transitions
        if self.data["sleep_mode"]:
            # State transitions for entering sleep
            if self.sleep_state == "awake":
                self.sleep_state = "yawning"
                self.sleep_yawn_timer = 2.0  # 2 seconds yawning
                self.anim_manager.set_animation("blank")
            
            if self.sleep_state == "yawning":
                self.sleep_yawn_timer -= dt
                # Yawning animation - slow movement
                self.bob_index += self.bob_speed * 0.5
                self.sprite_offset_y = math.sin(self.bob_index) * (self.bob_amplitude * 0.5)
                # Move to resting spot (bottom right taskbar corner)
                target_x = screen_rect.right() - self.width() - 20
                target_y = screen_rect.bottom() - self.height()
                self.move_towards_global_pos(QPoint(target_x, target_y), speed=1.5)
                
                if self.sleep_yawn_timer <= 0.0:
                    self.sleep_state = "entering"
                    self.sleep_transition_timer = 3.0  # 3 seconds gradual transition
            
            if self.sleep_state == "entering":
                self.sleep_transition_timer -= dt
                self.sleep_speed_modifier = max(0.0, self.sleep_transition_timer / 3.0)
                # Slow float bobbing
                self.bob_index += self.bob_speed * self.sleep_speed_modifier
                self.sprite_offset_y = math.sin(self.bob_index) * (self.bob_amplitude * self.sleep_speed_modifier)
                # Stay in resting spot
                target_x = screen_rect.right() - self.width() - 20
                target_y = screen_rect.bottom() - self.height()
                self.move_towards_global_pos(QPoint(target_x, target_y), speed=1.0)
                
                # Gradual eye closing - transition to sleep animation
                if self.sleep_transition_timer > 1.5:
                    self.anim_manager.set_animation("blank")
                else:
                    self.anim_manager.set_animation("sleep")
                
                if self.sleep_transition_timer <= 0.0:
                    self.sleep_state = "sleeping"
                    self.sleep_speed_modifier = 0.0
            
            elif self.sleep_state == "sleeping":
                self.state = "sleep"
                self.anim_manager.set_animation("sleep")
                
                # Gentle breathing floating motion with phase
                self.sleep_breathing_phase += dt * 2.0
                breath_offset = math.sin(self.sleep_breathing_phase) * 2.0
                self.bob_index += self.bob_speed * 0.3
                self.sprite_offset_y = math.sin(self.bob_index) * (self.bob_amplitude * 0.3) + breath_offset
                
                # Sits quietly in resting location
                target_x = screen_rect.right() - self.width() - 20
                target_y = screen_rect.bottom() - self.height()
                self.move_towards_global_pos(QPoint(target_x, target_y), speed=0.5)
                
                # Release ghost bubbles periodically
                if random.random() < BUBBLE_SPAWN_RATE:
                    bx = self.width() / 2.0 + random.uniform(-sprite_w*0.3, sprite_w*0.3)
                    by = self.height() / 2.0 - sprite_w*0.1
                    self.particles.add_bubble(bx, by)
                    
        else:
            # Sleep state transitions for waking up
            if self.sleep_state == "sleeping":
                self.sleep_state = "waking"
                self.sleep_transition_timer = 3.0  # 3 seconds waking transition
                self.sleep_yawn_timer = 1.5  # 1.5 seconds stretch/yawn
                self.anim_manager.set_animation("blank")
            
            if self.sleep_state == "waking":
                self.sleep_transition_timer -= dt
                self.sleep_yawn_timer -= dt
                
                # Stretch/yawn phase first
                if self.sleep_yawn_timer > 0:
                    self.anim_manager.set_animation("blank")
                    self.sleep_speed_modifier = 0.3
                else:
                    # Gradual wake up
                    self.sleep_speed_modifier = 1.0 - max(0.0, self.sleep_transition_timer / 3.0)
                    if self.sleep_transition_timer > 1.5:
                        self.anim_manager.set_animation("blank")
                    else:
                        self.anim_manager.set_animation("idle")
                
                # Bobbing slowly speeds up
                self.bob_index += self.bob_speed * self.sleep_speed_modifier
                self.sprite_offset_y = math.sin(self.bob_index) * (self.bob_amplitude * self.sleep_speed_modifier)
                
                if self.sleep_transition_timer <= 0.0:
                    self.sleep_state = "awake"
                    self.sleep_speed_modifier = 1.0
            
            elif self.sleep_state in ["entering", "yawning"]:
                # Interrupted entering sleep, cancel
                self.sleep_state = "awake"
                self.sleep_speed_modifier = 1.0

            # Normal autonomous behavior (when cursor system is idle/ignoring)
            if (not self.drag_held and self.sleep_state == "awake"
                    and not self.data["stay_in_place"]
                    and (cursor_result is None
                         or cursor_result.get("mode") in (CursorMode.IDLE, CursorMode.IGNORE))):
                self.apply_autonomous_behavior(emotion, action, screen_rect, cursor_pos, sprite_w, dt)
            elif self.data["stay_in_place"] and not self.drag_held:
                self.state = "floating"
                self.anim_manager.set_animation("blank")
                self.apply_bobbing()

        # 4. Ambient Gastly Smoky Gas Cloud
        if self.data["form"] == "gastly" and not self.drag_held and self.current_opacity > 0.1 and self.sleep_state != "sleeping":
            center_x = (self.width()) / 2.0
            center_y = (self.height()) / 2.0
            if random.random() < 0.25:
                gx = center_x + random.uniform(-sprite_w*0.4, sprite_w*0.4)
                gy = center_y + random.uniform(-sprite_w*0.3, sprite_w*0.3)
                self.particles.add_smoke(gx, gy, count=1, speed_scale=0.6)
                
        # 5. Shadow trails
        if self.state in ["spinning", "chase"] or (self.data["behavior_mode"] == "chaotic" and self.state == "wandering"):
            if random.random() < 0.35:
                self.spawn_shadow_trail()
                
        # 6. Particles and Trails update
        self.particles.update()
        
        # 7. Periodic auto save of location coordinates
        self.save_timer += 1
        if self.save_timer >= 600:  # ~10 seconds
            self.save_timer = 0
            self.data["pos_x"] = self.x()
            self.data["pos_y"] = self.y()
            save_data(self.data)
            
        # 8. Apply window opacity (for teleport fade transitions)
        self.setWindowOpacity(self.current_opacity)
        
        # 9. Render masks and refresh canvas
        self.update_mask()
        self.update()
        
    def _apply_cursor_interaction(self, result, dt, sprite_w):
        """Apply cursor interaction output to pet state, movement, and visuals."""
        mode = result.get("mode")
        self.state = mode.name.lower() if mode else "floating"

        anim = result.get("animation", "idle")
        self.anim_manager.set_animation(anim)

        body_tilt = result.get("body_tilt", 0.0)
        head_turn = result.get("head_turn", 0.0)
        self.curiosity_angle = body_tilt + head_turn

        sprite_off = result.get("sprite_offset", QPointF(0.0, 0.0))
        self.sprite_offset_x = sprite_off.x()
        self.sprite_offset_y = sprite_off.y()

        opacity = result.get("opacity", 1.0)
        if mode == CursorMode.SCARED:
            self.current_opacity = opacity
        elif self.state != "teleporting":
            self.current_opacity = min(1.0, self.current_opacity + dt * 4.0)

        speed_mod = result.get("speed_modifier", 1.0)
        self.apply_bobbing(
            amp=self.bob_amplitude * speed_mod,
            speed=self.bob_speed * speed_mod,
            dt=dt,
        )

        move_target = result.get("move_target")
        move_speed = result.get("move_speed", 0.0)
        if move_target is not None:
            if result.get("snap"):
                self.move(move_target)
            else:
                # Use smooth movement for non-snap cases (dragging physics)
                if move_speed > 500:  # High speed indicates direct drag positioning
                    self.move(move_target)
                else:
                    self.move_towards_global_pos(move_target, speed=move_speed, dt=dt)

        if mode == CursorMode.PETTING:
            self.hover_smile = 1.0
        elif mode == CursorMode.CURIOUS:
            self.hover_smile = 0.4
        else:
            self.hover_smile = max(0.0, self.hover_smile - dt * 0.5)

        if mode in (CursorMode.PLAYFUL, CursorMode.CURIOUS, CursorMode.DRAGGING):
            if random.random() < 0.12:
                self.spawn_shadow_trail()

    def apply_autonomous_behavior(self, emotion, action, screen_rect, cursor_pos, sprite_w, dt):
        # If we are in an active action state, update it and return!
        if self.state in ["teleporting", "peeking", "hiding", "laughing", "spinning", "wandering"]:
            self.update_behavior_states(screen_rect, cursor_pos, sprite_w, dt)
            return

        self.state = emotion
        
        if emotion == "sad":
            self.anim_manager.set_animation("sad")
            self.apply_bobbing(amp=self.bob_amplitude * 0.3, speed=self.bob_speed * 0.4, dt=dt)
            self.move_towards_global_pos(QPoint(screen_rect.left() + 40, screen_rect.bottom() - self.height() - 20), speed=30.0, dt=dt)
            # Occasionally sigh (gentle smoke puff particle)
            if random.random() < 0.01:
                cx = self.width() / 2.0
                cy = self.height() / 2.0
                self.particles.add_smoke(cx, cy, count=1, speed_scale=0.3)
            return

        if emotion == "relaxed":
            self.anim_manager.set_animation("blank")
            self.apply_bobbing(amp=self.bob_amplitude * 0.7, speed=self.bob_speed * 0.8, dt=dt)
            return

        if emotion == "sleepy":
            self.anim_manager.set_animation("sleep")
            self.apply_bobbing(amp=self.bob_amplitude * 0.4, speed=self.bob_speed * 0.5, dt=dt)
            target_x = screen_rect.right() - self.width() - 20
            target_y = screen_rect.bottom() - self.height() - 10
            self.move_towards_global_pos(QPoint(target_x, target_y), speed=60.0, dt=dt)
            if random.random() < 0.05:
                self.particles.add_bubble(self.width() / 2.0, self.height() / 2.0)
            return

        if emotion == "curious":
            self.anim_manager.set_animation("drift")
            self.curiosity_angle += (0.0 - self.curiosity_angle) * min(1.0, 0.08 * dt * 60)
            self.apply_bobbing(amp=self.bob_amplitude * 0.8, speed=self.bob_speed * 1.1, dt=dt)
            if self._distance_to_cursor(cursor_pos) > 120:
                self.move_towards_global_pos(self._cursor_anchor(cursor_pos), speed=CURIOSITY_SPEED, dt=dt)
            return

        if emotion == "mischievous":
            self.anim_manager.set_animation("mischief")
            self.apply_bobbing(amp=self.bob_amplitude * 0.55, speed=self.bob_speed * 0.9, dt=dt)
            if random.random() < 0.01:
                self.particles.add_teleport_burst(self.width() / 2.0, self.height() / 2.0, radius=sprite_w * 0.35)
            if random.random() < 0.004:
                self.state = "teleporting"
                self.teleport_phase = "out_squash"
                self.teleport_timer = 0.15
                self.squash_stretch_x = 1.15
                self.squash_stretch_y = 0.85
                self.teleport_target = QPoint(
                    random.randint(screen_rect.left() + 15, screen_rect.right() - self.width() - 15),
                    random.randint(screen_rect.top() + 15, screen_rect.bottom() - self.height() - 15)
                )
            return

        if emotion == "playful":
            self.anim_manager.set_animation("drift")
            self.apply_bobbing(amp=self.bob_amplitude * 1.1, speed=self.bob_speed * 1.4, dt=dt)
            self.sprite_offset_x = math.sin(self.bob_index * 2.0) * 4.0
            self.sprite_offset_y = math.cos(self.bob_index * 1.8) * 4.0
            if random.random() < 0.08:
                self.spawn_shadow_trail()
            return

        if emotion == "chaotic":
            self.anim_manager.set_animation("chaotic")
            self.apply_bobbing(amp=self.bob_amplitude * 1.4, speed=self.bob_speed * 1.8, dt=dt)
            self.sprite_offset_x = math.sin(self.bob_index * 3.0) * 6.0
            self.sprite_offset_y = math.cos(self.bob_index * 3.2) * 6.0
            self.spawn_shadow_trail()
            return

        if emotion == "sneaky":
            self.anim_manager.set_animation("mouse")
            self.apply_bobbing(amp=self.bob_amplitude * 0.4, speed=self.bob_speed * 0.7, dt=dt)
            return

        if emotion == "blank":
            self.anim_manager.set_animation("idle")
            self.apply_bobbing(amp=self.bob_amplitude * 0.6, speed=self.bob_speed * 0.7, dt=dt)
            return

        if emotion == "excited":
            self.anim_manager.set_animation("drift")
            self.apply_bobbing(amp=self.bob_amplitude * 0.9, speed=self.bob_speed * 1.3, dt=dt)
            self.move_towards_global_pos(self._cursor_anchor(cursor_pos), speed=CHASE_SPEED * 0.8, dt=dt)
            return

        self.anim_manager.set_animation("blank")
        self.apply_bobbing(amp=self.bob_amplitude, speed=self.bob_speed, dt=dt)

    def apply_bobbing(self, amp=None, speed=None, dt=1.0 / 60.0):
        """Applies vertical sine wave bobbing. Capped at 4px amplitude."""
        if amp is None:
            amp = 4.0  # Force 4px maximum vertical displacement
        if speed is None:
            speed = self.bob_speed
            
        self.bob_index += speed * dt
        self.sprite_offset_y = math.sin(self.bob_index) * amp
        self.sprite_offset_x = 0.0

    def spawn_shadow_trail(self):
        """Caches current frame as a trailing transparent silhouette."""
        # Only spawn trails on movement
        if random.random() < 0.2:
            frame_pixmap = self.anim_manager.get_current_frame(self.get_render_scale())
            sprite_w = frame_pixmap.width()
            sprite_h = frame_pixmap.height()
            
            # Local drawing coords
            lx = (self.width() - sprite_w) / 2.0 + self.sprite_offset_x
            ly = (self.height() - sprite_h) / 2.0 + self.sprite_offset_y
            
            self.particles.add_trail(frame_pixmap.copy(), lx, ly)

    def update_behavior_states(self, screen_rect, cursor_pos, sprite_w, dt):
        # Retrieve frequency ticks based on behavior profile
        mode = self.data["behavior_mode"]
        mischief_trigger = BEHAVIOR_TRIGGERS.get(mode, BEHAVIOR_TRIGGERS["normal"])
            
        # Follow mouse override
        if self.data["follow_mouse"]:
            self.state = "chase"
            self.anim_manager.set_animation("move")
            self.move_towards_global_pos(cursor_pos, speed=CHASE_SPEED, dt=dt)
            self.spawn_shadow_trail()
            self.curiosity_angle = 0.0
            if random.random() < 0.15:
                self.anim_manager.set_animation("mischief")
            return
            
        # 1. Mouse Curiosity Trigger (Normal/Chaotic modes only, and if within radius)
        widget_center = self.pos() + QPoint(self.width() // 2, self.height() // 2)
        dx = cursor_pos.x() - widget_center.x()
        dy = cursor_pos.y() - widget_center.y()
        distance = math.hypot(dx, dy)
        
        if mode in ["normal", "chaotic"] and distance < CURIOSITY_RADIUS and self.state in ["floating", "wandering", "chase"]:
            self.state = "chase"
            self.anim_manager.facing_right = (dx >= 0)
            self.curiosity_angle = 0.0
            
            # Maintain CURIOSITY_KEEP_AWAY (100px) distance from mouse
            if distance > CURIOSITY_KEEP_AWAY + 15:
                self.anim_manager.set_animation("move")
                tx = cursor_pos.x() - (dx / distance) * CURIOSITY_KEEP_AWAY - self.width() // 2
                ty = cursor_pos.y() - (dy / distance) * CURIOSITY_KEEP_AWAY - self.height() // 2
                self.move_towards_global_pos(QPoint(int(tx), int(ty)), speed=CURIOSITY_SPEED, dt=dt)
                self.spawn_shadow_trail()
            elif distance < CURIOSITY_KEEP_AWAY - 15:
                self.anim_manager.set_animation("mouse")
                tx = cursor_pos.x() - (dx / distance) * CURIOSITY_KEEP_AWAY - self.width() // 2
                ty = cursor_pos.y() - (dy / distance) * CURIOSITY_KEEP_AWAY - self.height() // 2
                self.move_towards_global_pos(QPoint(int(tx), int(ty)), speed=CURIOSITY_SPEED, dt=dt)
            else:
                self.anim_manager.set_animation("mischief")
                self.apply_bobbing(dt=dt)
            return
        else:
            self.curiosity_angle = 0.0

        # A. FLOATING STATE
        if self.state == "floating":
            self.anim_manager.set_animation("idle")
            self.apply_bobbing(dt=dt)
            
            # Gently drift around original drift anchor
            self.drift_timer -= dt * 60
            if self.drift_timer <= 0:
                phases = ["drift_left", "pause_1", "drift_right", "rise", "return"]
                curr_idx = phases.index(self.drift_phase)
                next_idx = (curr_idx + 1) % len(phases)
                self.drift_phase = phases[next_idx]
                self.drift_timer = DRIFT_PHASES[self.drift_phase]
                if self.drift_phase == "drift_left":
                    self.drift_anchor = self.pos()
                    
            # Horizontal drift: 1-2 pixels per second (using drift_accumulator for sub-pixel precision)
            if self.drift_phase == "drift_left":
                self.drift_accumulator -= 1.5 * dt
                if self.drift_accumulator <= -1.0:
                    steps = int(abs(self.drift_accumulator))
                    self.move(self.x() - steps, self.y())
                    self.drift_accumulator += steps
                self.anim_manager.facing_right = False
                self.anim_manager.set_animation("move")
            elif self.drift_phase == "drift_right":
                self.drift_accumulator += 1.5 * dt
                if self.drift_accumulator >= 1.0:
                    steps = int(self.drift_accumulator)
                    self.move(self.x() + steps, self.y())
                    self.drift_accumulator -= steps
                self.anim_manager.facing_right = True
                self.anim_manager.set_animation("move")
            elif self.drift_phase == "rise":
                self.move(self.x(), int(self.y() - DRIFT_SPEED))
                self.anim_manager.set_animation("move")
            elif self.drift_phase == "return":
                dx_a = self.drift_anchor.x() - self.x()
                dy_a = self.drift_anchor.y() - self.y()
                dist_a = math.hypot(dx_a, dy_a)
                if dist_a > 2.0:
                    vx_a = (dx_a / dist_a) * DRIFT_SPEED
                    vy_a = (dy_a / dist_a) * DRIFT_SPEED
                    self.move(int(self.x() + vx_a), int(self.y() + vy_a))
                    self.anim_manager.facing_right = vx_a >= 0
                else:
                    self.move(self.drift_anchor)
                self.anim_manager.set_animation("move")
            else: # pause_1
                pass

            # Random action trigger check
            self.state_timer -= dt * 60
            if self.state_timer <= 0:
                self.state_timer = random.randint(90, 180)
                
                if mode == "calm":
                    self.state = "floating"
                    return
                    
                rand = random.random()
                if rand < mischief_trigger * 8:  # Wander
                    self.state = "wandering"
                    self.anim_manager.set_animation("move")
                    self.target_pos = QPoint(
                        random.randint(screen_rect.left() + 15, screen_rect.right() - self.width() - 15),
                        random.randint(screen_rect.top() + 15, screen_rect.bottom() - self.height() - 15)
                    )
                elif rand < mischief_trigger * 18: # Teleport
                    self.state = "teleporting"
                    self.teleport_phase = "out_squash"
                    self.teleport_timer = 0.15
                    self.squash_stretch_x = 1.15
                    self.squash_stretch_y = 0.85
                    self.teleport_target = QPoint(
                        random.randint(screen_rect.left() + 15, screen_rect.right() - self.width() - 15),
                        random.randint(screen_rect.top() + 15, screen_rect.bottom() - self.height() - 15)
                    )
                elif rand < mischief_trigger * 28: # Edge Peeking
                    self.state = "peeking"
                    self.anim_manager.set_animation("mouse")
                    self.peek_edge = random.choice(["left", "right", "top", "bottom"])
                    self.setup_peek_coordinates(screen_rect)
                elif rand < mischief_trigger * 38: # Hide behind Active Window
                    self.hide_rect = get_foreground_window_rect()
                    if self.hide_rect:
                        self.state = "hiding"
                        self.anim_manager.set_animation("sleep")
                        self.hide_startled = False
                        self.setup_hiding_coordinates()
                    else:
                        self.state = "floating"
                elif mode == "chaotic" and rand < mischief_trigger * 48: # Chaotic spin
                    self.state = "spinning"
                    self.anim_manager.set_animation("chaotic")
                    self.state_timer = random.randint(50, 100)
                    self.spin_angle = 0.0
                elif rand < mischief_trigger * 58: # Mischievous Laughter
                    self.state = "laughing"
                    self.anim_manager.set_animation("mischief")
                    self.state_timer = 50
                    if self.data["sounds_enabled"]:
                        threading.Thread(target=play_retro_chuckle, daemon=True).start()
                else:
                    self.state = "floating"
                    
        # B. WANDERING STATE
        elif self.state == "wandering":
            self.anim_manager.set_animation("move")
            self.apply_bobbing(dt=dt)
            self.spawn_shadow_trail()
            if random.random() < 0.2:
                self.anim_manager.set_animation("mischief")
            
            # Move towards target
            arrived = self.move_towards_global_pos(self.target_pos, speed=FLOAT_SPEED, dt=dt)
            if arrived:
                self.state = "floating"
                self.state_timer = random.randint(150, 350)
                self.drift_anchor = self.pos()
                
        # C. TELEPORTING STATE (Eased Out-In Timeline)
        elif self.state == "teleporting":
            self.teleport_timer -= dt
            
            # PHASE DURATION
            PHASE_DURATION = 0.07
            progress = min(1.0, max(0.0, 1.0 - self.teleport_timer / PHASE_DURATION))
            eased = self.ease_in_out_quad(progress)
            
            # TELEPORT OUT
            if self.teleport_phase == "out_squash":
                # Squash Y from 1.0 to 0.85, Stretch X from 1.0 to 1.15
                self.squash_stretch_y = 1.0 + eased * (0.85 - 1.0)
                self.squash_stretch_x = 1.0 + eased * (1.15 - 1.0)
                self.current_opacity = 1.0
                
                if self.teleport_timer <= 0.0:
                    self.teleport_phase = "out_shadow"
                    self.teleport_timer = PHASE_DURATION
                    # Overlap smoke burst starts at the beginning of out_shadow!
                    cx = self.width() / 2.0
                    cy = self.height() / 2.0
                    self.particles.add_teleport_burst(cx, cy, radius=sprite_w * 0.5)
                    
            elif self.teleport_phase == "out_shadow":
                # Squash Y from 0.85 to 0.75, Stretch X from 1.15 to 1.25, Opacity from 1.0 to 0.7
                self.squash_stretch_y = 0.85 + eased * (0.75 - 0.85)
                self.squash_stretch_x = 1.15 + eased * (1.25 - 1.15)
                self.current_opacity = 1.0 + eased * (0.7 - 1.0)
                
                # Add slight random screen shake offset to make it look energetic
                self.sprite_offset_x = random.randint(-4, 4)
                self.sprite_offset_y = random.randint(-4, 4)
                
                if self.teleport_timer <= 0.0:
                    self.teleport_phase = "out_fade"
                    self.teleport_timer = PHASE_DURATION
                    
            elif self.teleport_phase == "out_fade":
                # Squash Y from 0.75 to 0.8, Stretch X from 1.25 to 1.2, Opacity from 0.7 to 0.0
                self.squash_stretch_y = 0.75 + eased * (0.8 - 0.75)
                self.squash_stretch_x = 1.25 + eased * (1.2 - 1.25)
                self.current_opacity = 0.7 + eased * (0.0 - 0.7)
                
                if self.teleport_timer <= 0.0:
                    self.teleport_phase = "out_invisible"
                    self.teleport_timer = 0.20  # 200ms invisible pause
                    
            elif self.teleport_phase == "out_invisible":
                self.current_opacity = 0.0
                self.squash_stretch_x = 1.0
                self.squash_stretch_y = 1.0
                if self.teleport_timer <= 0.0:
                    # Move to target instantly
                    self.move(self.teleport_target)
                    self.teleport_phase = "in_smoke"
                    self.teleport_timer = PHASE_DURATION
                    
            # TELEPORT IN
            elif self.teleport_phase == "in_smoke":
                # Eases opacity from 0.0 to 0.3
                self.current_opacity = eased * 0.3
                self.squash_stretch_y = 1.0
                self.squash_stretch_x = 1.0
                
                # Trigger destination smoke burst at the start of in_smoke
                if self.teleport_timer >= PHASE_DURATION - 0.01:
                    cx = self.width() / 2.0
                    cy = self.height() / 2.0
                    self.particles.add_teleport_burst(cx, cy, radius=sprite_w * 0.5)
                
                # Add slight random screen shake offset at destination smoke puff
                self.sprite_offset_x = random.randint(-4, 4)
                self.sprite_offset_y = random.randint(-4, 4)
                
                if self.teleport_timer <= 0.0:
                    self.teleport_phase = "in_emerge"
                    self.teleport_timer = PHASE_DURATION
                    
            elif self.teleport_phase == "in_emerge":
                # Eases opacity from 0.3 to 0.8, squash Y from 1.0 to 0.9, stretch X from 1.0 to 1.1
                self.current_opacity = 0.3 + eased * (0.8 - 0.3)
                self.squash_stretch_y = 1.0 + eased * (0.9 - 1.0)
                self.squash_stretch_x = 1.0 + eased * (1.1 - 1.0)
                
                if self.teleport_timer <= 0.0:
                    self.teleport_phase = "in_stretch"
                    self.teleport_timer = PHASE_DURATION
                    
            elif self.teleport_phase == "in_stretch":
                # Eases opacity from 0.8 to 1.0, stretch Y from 0.9 to 1.3, squash X from 1.1 to 0.8
                self.current_opacity = 0.8 + eased * (1.0 - 0.8)
                self.squash_stretch_y = 0.9 + eased * (1.3 - 0.9)
                self.squash_stretch_x = 1.1 + eased * (0.8 - 1.1)
                
                if self.teleport_timer <= 0.0:
                    self.teleport_phase = "in_done"
                    self.teleport_timer = PHASE_DURATION
                    
            elif self.teleport_phase == "in_done":
                # Eases Y stretch from 1.3 to 1.0, X squash from 0.8 to 1.0
                self.current_opacity = 1.0
                self.squash_stretch_y = 1.3 + eased * (1.0 - 1.3)
                self.squash_stretch_x = 0.8 + eased * (1.0 - 0.8)
                
                if self.teleport_timer <= 0.0:
                    self.state = "floating"
                    self.state_timer = random.randint(150, 300)
                    self.drift_anchor = self.pos()
                    
        # D. PEEKING STATE
        elif self.state == "peeking":
            self.bob_index += self.bob_speed * dt
            
            if self.peek_phase == "emerging":
                self.anim_manager.set_animation("mouse")
                # Slide onto screen edge slowly
                arrived = self.move_towards_global_pos(self.peek_target_pos, speed=100.0, dt=dt)
                self.peek_timer -= dt * 60
                if arrived or self.peek_timer <= 0:
                    self.peek_phase = "smiling"
                    self.peek_timer = 80  # Smile for ~1.3 seconds
                    self.anim_manager.set_animation("move")
                    if self.data["sounds_enabled"]:
                        threading.Thread(target=play_retro_chuckle, daemon=True).start()
            elif self.peek_phase == "smiling":
                self.anim_manager.set_animation("mischief")
                self.sprite_offset_x = random.randint(-2, 2)
                self.sprite_offset_y = random.randint(-2, 2)
                self.peek_timer -= dt * 60
                if self.peek_timer <= 0:
                    self.peek_phase = "retreating"
                    self.peek_timer = 60
            elif self.peek_phase == "retreating":
                self.anim_manager.set_animation("mouse")
                # Slide back off screen into darkness
                arrived = self.move_towards_global_pos(self.peek_start_pos, speed=120.0, dt=dt)
                self.peek_timer -= dt * 60
                if arrived or self.peek_timer <= 0:
                    self.state = "floating"
                    self.state_timer = random.randint(150, 350)
                    cx = screen_rect.left() + (screen_rect.width() - self.width()) // 2
                    cy = screen_rect.bottom() - self.height() - 80
                    self.move(cx, cy)
                    self.drift_anchor = self.pos()
                
        # E. HIDING STATE
        elif self.state == "hiding":
            self.anim_manager.set_animation("sleep")
            # Continuously trace foreground window
            rect = get_foreground_window_rect()
            if rect:
                self.hide_rect = rect
                self.setup_hiding_coordinates()
                
                lx = self.mapFromGlobal(QCursor.pos()).x()
                ly = self.mapFromGlobal(QCursor.pos()).y()
                if self.mask().contains(QPoint(lx, ly)):
                    self.state = "laughing"
                    self.state_timer = 50
                    self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
                    self.show()
                    self.target_pos = QPoint(
                        random.randint(screen_rect.left() + 50, screen_rect.right() - self.width() - 50),
                        random.randint(screen_rect.top() + 50, screen_rect.bottom() - self.height() - 50)
                    )
                    if self.data["sounds_enabled"]:
                        threading.Thread(target=play_retro_chuckle, daemon=True).start()
            else:
                self.state = "floating"
                self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
                self.show()
                self.drift_anchor = self.pos()
                
        # F. LAUGHING STATE
        elif self.state == "laughing":
            self.anim_manager.set_animation("mischief")
            self.sprite_offset_x = random.randint(-4, 4)
            self.sprite_offset_y = random.randint(-4, 4)
            
            if self.data["form"] in ["gengar", "mega_gengar", "gigantamax_gengar", "haunter"]:
                cx = self.width() / 2.0
                cy = self.height() / 2.0
                self.particles.add_smoke(cx, cy, count=1, color=QColor(224, 57, 57), speed_scale=1.5)
                
            self.state_timer -= dt * 60
            if self.state_timer <= 0:
                self.state = "teleporting"
                self.teleport_phase = "out_squash"
                self.teleport_timer = 0.15
                self.squash_stretch_x = 1.15
                self.squash_stretch_y = 0.85
                self.teleport_target = QPoint(
                    random.randint(screen_rect.left() + 50, screen_rect.right() - self.width() - 50),
                    random.randint(screen_rect.top() + 50, screen_rect.bottom() - self.height() - 50)
                )

        # G. SPINNING STATE (Chaotic spin in place)
        elif self.state == "spinning":
            self.anim_manager.set_animation("chaotic")
            self.spin_angle = (self.spin_angle + 15.0) % 360
            
            # Jitter movement
            self.sprite_offset_x = math.sin(self.bob_index * 2.0) * 6.0
            self.sprite_offset_y = math.cos(self.bob_index * 2.0) * 6.0
            
            if random.random() < 0.4:
                self.spawn_shadow_trail()
                
            self.state_timer -= dt * 60
            if self.state_timer <= 0:
                self.spin_angle = 0.0
                self.state = "floating"
                self.state_timer = random.randint(150, 350)
                self.drift_anchor = self.pos()

    def setup_peek_coordinates(self, screen_rect):
        """Locks window position off-screen depending on peek direction and computes peek offsets."""
        w, h = self.width(), self.height()
        sprite_w = self.anim_manager.get_sprite_size(self.get_base_render_scale())
        
        # Center positions along the edge
        cx = screen_rect.left() + random.randint(100, screen_rect.width() - w - 100)
        cy = screen_rect.top() + random.randint(100, screen_rect.height() - h - 100)
        
        self.peek_phase = "emerging"
        self.peek_timer = 60  # 1 second to emerge
        
        if self.peek_edge == "left":
            self.peek_start_pos = QPoint(screen_rect.left() - w + 20, cy)
            self.peek_target_pos = QPoint(screen_rect.left() - w + sprite_w * 0.7 + 60, cy)
            self.anim_manager.facing_right = True
        elif self.peek_edge == "right":
            self.peek_start_pos = QPoint(screen_rect.right() - 20, cy)
            self.peek_target_pos = QPoint(screen_rect.right() - sprite_w * 0.7 - 60, cy)
            self.anim_manager.facing_right = False
        elif self.peek_edge == "top":
            self.peek_start_pos = QPoint(cx, screen_rect.top() - h + 20)
            self.peek_target_pos = QPoint(cx, screen_rect.top() - h + sprite_w * 0.7 + 50)
        elif self.peek_edge == "bottom":
            self.peek_start_pos = QPoint(cx, screen_rect.bottom() - 20)
            self.peek_target_pos = QPoint(cx, screen_rect.bottom() - sprite_w * 0.7 - 50)
            
        self.move(self.peek_start_pos)

    def setup_hiding_coordinates(self):
        """Positions ghost slightly behind the boundary edge of the active foreground window."""
        if not self.hide_rect:
            return
            
        left, top, right, bottom = self.hide_rect
        w, h = self.width(), self.height()
        
        # Position ghost behind the right edge of active window
        # Turn off WindowStaysOnTopHint so active window hides it
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowStaysOnTopHint)
        self.show()
        
        # Let's place it peeking out from the top-right corner of the foreground window
        hx = right - (w * 0.4)
        hy = top + 20
        self.move(int(hx), int(hy))

    def move_towards_global_pos(self, target_point, speed, dt=1.0 / 60.0):
        """Ease-in/ease-out S-curve S-movement (no spinning, no angular drift)."""
        curr_x, curr_y = float(self.x()), float(self.y())
        tx, ty = float(target_point.x()), float(target_point.y())
        dx = tx - curr_x
        dy = ty - curr_y
        dist = math.hypot(dx, dy)

        if dist < 2.0:
            self.move(int(tx), int(ty))
            self.move_state = "idle"
            return True

        # Target change or start of movement
        target_changed = (self.move_target_pos.x() != target_point.x() or 
                          self.move_target_pos.y() != target_point.y())
        
        if target_changed or self.move_state == "idle":
            self.move_target_pos = target_point
            self.move_start_pos = QPoint(int(curr_x), int(curr_y))
            self.move_time = 0.0
            self.move_total_dist = dist
            self.move_duration = max(0.2, dist / speed)  # Minimum 200ms duration
            if dist > 0.0:
                self.move_dir = QPointF(dx / dist, dy / dist)
            else:
                self.move_dir = QPointF(0.0, 0.0)
            self.move_state = "dashing"

        self.move_time += dt
        t = min(1.0, self.move_time / self.move_duration)
        
        # Cubic S-curve ease-in/ease-out S-curve interpolation
        smooth_t = t * t * (3.0 - 2.0 * t)
        
        nx = self.move_start_pos.x() + (self.move_target_pos.x() - self.move_start_pos.x()) * smooth_t
        ny = self.move_start_pos.y() + (self.move_target_pos.y() - self.move_start_pos.y()) * smooth_t
        self.move(int(nx), int(ny))
        
        self.anim_manager.facing_right = self.move_dir.x() >= 0
        
        if t >= 1.0:
            self.move_state = "idle"
            return True
            
        return False

    def change_form(self, form_code):
        """Updates the active sprite sheet and triggers a teleport-like stardust puff."""
        self.data["form"] = form_code
        self.anim_manager.load_form(form_code)
        self.anim_manager.set_animation("idle")
        
        # Trigger evolution burst particles!
        center_x = self.width() / 2.0
        center_y = self.height() / 2.0
        sprite_w = self.anim_manager.get_sprite_size(self.get_base_render_scale())
        self.particles.add_teleport_burst(center_x, center_y, radius=sprite_w*0.5)
        
        self.resize_window()
        self.update_tray_icon()
        self.save_settings()
        self.update_mask()
        
        # Update chat dialog if active
        if hasattr(self, "chat_dialog") and self.chat_dialog:
            self.chat_dialog.update_title()
            self.chat_dialog.refresh_chat_log()
            
        # Update context menu texts
        if hasattr(self, "context_menu") and self.context_menu:
            self.context_menu.update_action_checks()
        
    def change_behavior_mode(self, mode_code):
        self.data["behavior_mode"] = mode_code
        self.behavior.set_intensity(mode_code)
        self.save_settings()
        
    def change_scale(self, scale_val):
        """Updates the scale factor dynamically, resizes window and updates tray."""
        self.data["scale_factor"] = scale_val
        self.resize_window()
        self.update_tray_icon()
        self.save_settings()
        self.update_mask()
        self.update()
        
    def set_click_through(self, enabled):
        """Enables/Disables clicking the window using Qt attributes."""
        self.data["click_through"] = enabled
        self.save_settings()
        
        # Update shared context menu checkboxes
        self.context_menu.update_action_checks()
        
        if enabled:
            # Let clicks completely fall through
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        else:
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
            
    def ease_in_out_quad(self, t):
        return 2 * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 2 / 2

    def _distance_to_cursor(self, cursor_pos):
        if cursor_pos is None:
            return 10000.0
        center = self.pos() + QPoint(self.width() // 2, self.height() // 2)
        dx = cursor_pos.x() - center.x()
        dy = cursor_pos.y() - center.y()
        return math.hypot(dx, dy)

    def _cursor_anchor(self, cursor_pos):
        if cursor_pos is None:
            return self.pos()
        return QPoint(cursor_pos.x() - self.width() // 2, cursor_pos.y() - self.height() // 2)

    def update_blink_system(self, dt):
        # Blink timer countdown
        if self.blink_timer > 0:
            self.blink_timer -= dt
            if self.blink_timer <= 0:
                # Start blink
                self.blink_active = True
                self.blink_counter = self.blink_duration
                self.blink_timer = 0.0
                self.first_blink_done = True
        
        # Blink active phase
        if self.blink_active:
            self.blink_counter -= dt
            if self.blink_counter <= 0:
                # End blink, schedule next one
                self.blink_active = False
                self.blink_counter = 0.0
                # Random time until next blink (3-8 seconds)
                self.blink_timer = random.uniform(3.0, 8.0)

    def update_emotion_label(self, dt):
        if self.emotion_label_timer > 0.0:
            self.emotion_label_timer = max(0.0, self.emotion_label_timer - dt)
            if self.emotion_label_timer <= 0.0:
                self.emotion_label_target_alpha = 0.0
            else:
                self.emotion_label_target_alpha = 0.95
        else:
            self.emotion_label_target_alpha = max(0.0, self.emotion_label_target_alpha - dt * 0.6)
        self.emotion_label_alpha += (self.emotion_label_target_alpha - self.emotion_label_alpha) * min(1.0, 0.16 * dt * 60)
        self.label_opacity = self.emotion_label_alpha

    def begin_sleep_transition(self, screen_rect):
        if self.sleep_state == "awake":
            self.sleep_state = "entering"
            self.sleep_progress = 0.0
            self.sleep_rest_pos = QPoint(screen_rect.right() - self.width() - 20, screen_rect.bottom() - self.height() - 10)

    def set_emotion_label(self, emotion):
        labels = {
            "mischievous": "Mischievous 😈",
            "playful": "Playful 😄",
            "curious": "Curious 👀",
            "relaxed": "Relaxed 😌",
            "blank": "Blank 😐",
            "sneaky": "Sneaky 🕵️",
            "sleepy": "Sleepy 😴",
            "sad": "Sad ☹️",
            "chaotic": "Chaotic ⚡",
        }
        self.displayed_emotion = labels.get(emotion, "Blank 😐")
        self.emotion_label_text = self.displayed_emotion
        self.emotion_label_timer = 2.2
        self.emotion_label_target_alpha = 0.95
        self.emotion_label_alpha = 0.0

    def save_settings(self):
        self.data["pos_x"] = self.x()
        self.data["pos_y"] = self.y()
        save_data(self.data)

    def update_mask(self):
        """Updates QRegion bounding mask to ensure click transparency outside sprite and emotion bubble."""
        frame_pixmap = self.anim_manager.get_current_frame(self.get_render_scale())
        if frame_pixmap.isNull():
            return
            
        sprite_w = frame_pixmap.width()
        sprite_h = frame_pixmap.height()
        
        # Centered coordinates inside the buffer window
        lx = (self.width() - sprite_w) / 2.0 + self.sprite_offset_x
        ly = (self.height() - sprite_h) / 2.0 + self.sprite_offset_y
        
        # Get the non-transparent pixels mask region
        mask = frame_pixmap.mask()
        if not mask.isNull():
            region = QRegion(mask)
        else:
            region = QRegion(0, 0, sprite_w, sprite_h)
            
        region.translate(int(lx), int(ly))
        
        # Add the label box region if visible
        if self.label_opacity > 0.05:
            font = QFont("Courier New", 9, QFont.Weight.Bold)
            fm = QFontMetrics(font)
            text_w = fm.horizontalAdvance(self.displayed_emotion)
            text_h = fm.height()
            bubble_w = text_w + 14
            bubble_h = text_h + 8
            bx = (self.width() - bubble_w) / 2.0
            by = ly - bubble_h - 6
            bubble_rect = QRect(int(bx), int(by), bubble_w, bubble_h)
            region = region.united(QRegion(bubble_rect))
        
        # Add particles to prevent clipping
        for p in self.particles.smoke_particles:
            pr = QRect(int(p["x"] - p["size"]/2.0), int(p["y"] - p["size"]/2.0), int(p["size"]) + 1, int(p["size"]) + 1)
            region = region.united(QRegion(pr))
            
        for t in self.particles.trail_particles:
            ts_w = t["pixmap"].width()
            tr = QRect(int(t["x"]), int(t["y"]), ts_w, ts_w)
            region = region.united(QRegion(tr))
            
        for b in self.particles.bubble_particles:
            br = QRect(int(b["x"] - b["size"]/2.0), int(b["y"] - b["size"]/2.0), int(b["size"]) + 2, int(b["size"]) + 2)
            region = region.united(QRegion(br))
            
        self.setMask(region)

    def paintEvent(self, event):
        painter = QPainter(self)
        # Disable anti-aliasing and smooth pixmap transform for crisp pixel art scaling/rotation
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        
        # 1. Draw active particles and shadow trails
        self.particles.draw(painter)
        
        # 2. Draw active Ghost Sprite
        if self.state == "teleporting":
            phase_frames = {
                "out_squash": 0,
                "out_shadow": 1,
                "out_fade": 2,
                "out_invisible": 3,
                "in_smoke": 3,
                "in_emerge": 3,
                "in_stretch": 4,
                "in_done": 5
            }
            frame_idx = phase_frames.get(self.teleport_phase, 0)
            sprite = self.anim_manager.get_current_frame(
                scale=1.0,
                override_anim="teleport",
                override_frame_idx=frame_idx
            )
        elif self.blink_active:
            sprite = self.anim_manager.get_current_frame(
                scale=1.0,
                override_anim="sleep",
                override_frame_idx=0
            )
        else:
            sprite = self.anim_manager.get_current_frame(scale=1.0)
            
        sprite_w = sprite.width()
        sprite_h = sprite.height()
        
        # Draw sprite with lower opacity if hiding
        if self.state == "hiding":
            painter.setOpacity(0.55)
        else:
            painter.setOpacity(self.current_opacity)
            
        # Draw function that draws sprite and red eye glow overlay
        def draw_sprite_and_glow(p_painter, rx, ry):
            p_painter.drawPixmap(int(rx), int(ry), sprite)
            
            # Glowing red eye pulse overlay for evolved forms during idle/moving/chase (if not blinking)
            if not self.blink_active and self.data["form"] in ["haunter", "gengar", "mega_gengar", "gigantamax_gengar"]:
                self.eye_glow_phase += 0.05
                glow_alpha = int(40 + 35 * math.sin(self.eye_glow_phase))
                glow_color = QColor(224, 57, 57, glow_alpha)
                p_painter.setPen(Qt.PenStyle.NoPen)
                p_painter.setBrush(glow_color)
                
                # Eye offset and size calculations
                eye_size = max(4, int(sprite_w * 0.06))
                eye_y = int(ry + sprite_h * 0.35)
                eye_left_x = int(rx + sprite_w * 0.35)
                eye_right_x = int(rx + sprite_w * 0.58)
                
                # Gigantamax Gengar eye adjustment
                if self.data["form"] == "gigantamax_gengar":
                    eye_y = int(ry + sprite_h * 0.45)
                    eye_left_x = int(rx + sprite_w * 0.32)
                    eye_right_x = int(rx + sprite_w * 0.56)
                    
                p_painter.drawEllipse(eye_left_x, eye_y, eye_size, eye_size)
                p_painter.drawEllipse(eye_right_x, eye_y, eye_size, eye_size)
        
        # 3. Determine rotation/scale state and draw using painter transforms
        painter.save()
        # Translate to the center of the widget buffer
        painter.translate(self.width() / 2.0, self.height() / 2.0)
        
        # Apply rotation ONLY during the spinning state
        if self.state == "spinning":
            painter.rotate(self.spin_angle)
            
        # Apply stretch and squash scaling (including base form size scale and teleport squashing)
        sx = self.get_render_scale() * self.squash_stretch_x
        sy = self.get_render_scale() * self.squash_stretch_y
        
        painter.scale(sx, sy)
        
        # Calculate offsets relative to the transformed painter
        rx = -sprite_w / 2.0 + self.sprite_offset_x / sx
        ry = -sprite_h / 2.0 + self.sprite_offset_y / sy
        
        draw_sprite_and_glow(painter, rx, ry)
        painter.restore()
        
        # Reset painter opacity for UI drawing
        painter.setOpacity(1.0)
        
        # 4. Draw the custom floating text box (using unscaled top limit for stable UI position)
        if self.label_opacity > 0.05:
            painter.save()
            font = QFont("Courier New", 9, QFont.Weight.Bold)
            painter.setFont(font)
            fm = QFontMetrics(font)
            text_w = fm.horizontalAdvance(self.displayed_emotion)
            text_h = fm.height()
            bubble_w = text_w + 14
            bubble_h = text_h + 8
            
            # Position text bubble stably above the character's bounding area
            bx = int((self.width() - bubble_w) / 2.0)
            ly = (self.height() - sprite_h * self.get_render_scale() * self.squash_stretch_y) / 2.0 + self.sprite_offset_y
            by = int(ly - bubble_h - 6)
            
            # Semi-transparent background
            bg_color = QColor(18, 16, 32, int(200 * self.label_opacity))
            painter.setBrush(bg_color)
            
            # Pixel-art style border (cyan outline)
            border_color = QColor(115, 239, 247, int(255 * self.label_opacity))
            painter.setPen(border_color)
            
            # Draw double border for pixel art style
            painter.drawRect(bx, by, bubble_w, bubble_h)
            
            # Inside padding rect border (dark purple)
            inner_color = QColor(81, 46, 120, int(150 * self.label_opacity))
            painter.setPen(inner_color)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(bx + 2, by + 2, bubble_w - 4, bubble_h - 4)
            
            # Draw text centered perfectly within the bubble_rect bounds to ensure zero clipping
            bubble_rect = QRect(bx, by, bubble_w, bubble_h)
            text_color = QColor(244, 244, 244, int(255 * self.label_opacity))
            painter.setPen(text_color)
            painter.drawText(bubble_rect, Qt.AlignmentFlag.AlignCenter, self.displayed_emotion)
            painter.restore()

    # Widget Mouse Event Overrides (Dragging / Clicking)
    def draw_emotion_label(self, painter, sprite_w, sprite_h):
        if self.emotion_label_alpha <= 0.01:
            return
        font = QFont("Segoe UI", 9)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        text = self.emotion_label_text
        text_w = metrics.horizontalAdvance(text)
        text_h = metrics.height()
        pad_x = 8
        pad_y = 4
        x = max(6, int((self.width() - text_w - pad_x * 2) / 2))
        y = max(6, int(8 + self.sprite_offset_y))
        bg = QColor(15, 16, 30, int(120 * self.emotion_label_alpha))
        border = QColor(115, 218, 224, int(140 * self.emotion_label_alpha))
        painter.setOpacity(self.emotion_label_alpha)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg)
        painter.drawRoundedRect(QRectF(x - pad_x, y - pad_y, text_w + pad_x * 2, text_h + pad_y * 2), 6, 6)
        painter.setPen(border)
        painter.drawText(QRectF(x, y, text_w, text_h), Qt.AlignmentFlag.AlignCenter, text)
        painter.setOpacity(1.0)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_held = True
            self.drag_offset = event.globalPosition().toPoint() - self.pos()
            self.cursor_mgr.reset_drag(self.pos())
            self.cursor_mgr.begin_drag(event.globalPosition().toPoint(), self.drag_offset)
            self.behavior.note_interaction(2.0)
            event.accept()
        elif event.button() == Qt.MouseButton.RightButton:
            # Display menu locally
            self.context_menu.exec(event.globalPosition().toPoint())
            event.accept()
            
    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_held = False
            self.cursor_mgr.end_drag()
            self.save_settings()
            event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.open_chat_dialog()
            event.accept()

    def open_chat_dialog(self):
        if not hasattr(self, "chat_dialog") or self.chat_dialog is None:
            from chat import ChatDialog
            self.chat_dialog = ChatDialog(self.data, self)
            
        self.chat_dialog.update_title()
        self.chat_dialog.refresh_chat_log()
        
        # Center chat window relative to pet, or just show it nearby
        pet_geom = self.frameGeometry()
        self.chat_dialog.move(pet_geom.left() - 410 if pet_geom.left() > 410 else pet_geom.right() + 10, pet_geom.top())
        
        self.chat_dialog.show()
        self.chat_dialog.raise_()
        self.chat_dialog.activateWindow()

    def exit_app(self):
        # Save state before shut down
        self.save_settings()
        if hasattr(self, "chat_dialog") and self.chat_dialog:
            try:
                self.chat_dialog.close()
            except Exception:
                pass
        self.tray_icon.hide()
        self.close()
        from PyQt6.QtWidgets import QApplication
        QApplication.quit()
