import os
import sys
from PyQt6.QtGui import QPixmap, QTransform, QPainter
from PyQt6.QtCore import Qt
from settings import FORM_SIZES, ANIMATION_SPEED

def resource_path(relative_path):
    """Get absolute path to resource, supporting PyInstaller bundles and dev directory."""
    try:
        base_path = sys._MEIPASS
    except AttributeError:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)

FORM_ANIMATIONS = {
    "gastly":            ["idle", "drift", "teleport", "mischief", "mouse", "sleep", "chaotic", "blank", "sad"],
    "haunter":           ["idle", "drift", "teleport", "mischief", "mouse", "sleep", "chaotic", "blank", "sad"],
    "gengar":            ["idle", "drift", "teleport", "mischief", "mouse", "sleep", "chaotic", "blank", "sad"],
    "mega_gengar":       ["idle", "drift", "teleport", "mischief", "mouse", "sleep", "chaotic", "blank", "sad"],
    "gigantamax_gengar": ["idle", "drift", "teleport", "mischief", "mouse", "sleep", "chaotic", "blank", "sad"],
}

FORM_ALIASES = {
    "gasly": "gastly",
}

ANIMATION_ALIASES = {
    "move": "drift",
    "wander": "drift",
    "peek": "mouse",
    "play": "mischief",
    "laugh": "mischief",
    "chaos": "chaotic",
}


class AnimationManager:
    def __init__(self, assets_dir="assets"):
        self.assets_dir = resource_path(assets_dir)
        self.current_form = None
        self.current_animation = "idle"
        self.previous_animation = "idle"
        self.frame_index = 0
        self.frame_blend = 0.0
        self.facing_right = True

        self.blend_factor = 1.0
        self.blend_from_anim = None
        self.blend_duration = 0.25
        self.blend_elapsed = 0.25

        self._frame_time = 0.0
        self._last_frame_idx = 0

        self.cache = {}
        self._back_buffer = None

    def _make_fallback(self, form):
        size = FORM_SIZES.get(form, 64)
        px = QPixmap(size, size)
        px.fill(Qt.GlobalColor.transparent)
        return px

    def validate_frames(self, frames):
        """Filters out corrupted (null) or duplicate frames."""
        valid = []
        for f in frames:
            if f and not f.isNull():
                valid.append(f)
        return valid

    def normalize_dimensions(self, frames, base_size):
        """Enforces identical sprite boundaries and dimensions across all frames."""
        if not frames:
            return frames
        normalized = []
        for f in frames:
            if f.size() != base_size:
                f = f.scaled(
                    base_size,
                    Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.FastTransformation,
                )
            normalized.append(f)
        return normalized

    def load_frames(self, form, anim):
        """Loads and processes frames from disk for the specified form and animation."""
        anim_dir = os.path.join(self.assets_dir, form, anim)
        raw_frames = []

        if os.path.isdir(anim_dir):
            frame_paths = []
            for entry in os.listdir(anim_dir):
                if entry.lower().endswith(".png") and entry.lower().startswith("frame"):
                    frame_paths.append(os.path.join(anim_dir, entry))

            # Enforce correct frame ordering by sorting filenames numerically
            def frame_key(path):
                name = os.path.basename(path).lower()
                num_str = "".join(c for c in name if c.isdigit())
                return int(num_str) if num_str else name

            frame_paths.sort(key=frame_key)

            for path in frame_paths:
                px = QPixmap(path)
                raw_frames.append(px)

        # Validate frames
        valid_frames = self.validate_frames(raw_frames)

        if not valid_frames:
            return [self._make_fallback(form)]

        # Determine common anchor size (first frame's size)
        base_size = valid_frames[0].size()

        # Normalize dimensions
        return self.normalize_dimensions(valid_frames, base_size)

    def _load_frames_for_anim(self, form, anim):
        """Internal wrapper to map to load_frames."""
        return self.load_frames(form, anim)

    def render(self, painter, x, y, scale=1.0, override_anim=None, override_frame_idx=None):
        """Renders the current frame onto the specified painter at x, y."""
        frame = self.get_current_frame(scale, override_anim, override_frame_idx)
        if not frame.isNull():
            painter.drawPixmap(int(x), int(y), frame)

    def _normalize_form_name(self, form):
        if not form:
            return form
        return FORM_ALIASES.get(form.lower(), form.lower())

    def _resolve_animation_name(self, anim_name):
        if not anim_name:
            return anim_name
        return ANIMATION_ALIASES.get(anim_name.lower(), anim_name.lower())

    def load_form(self, form):
        form = self._normalize_form_name(form)
        if form not in FORM_SIZES:
            print(f"Error: Unknown form '{form}'")
            return

        self.current_form = form
        if form in self.cache:
            return

        self.cache[form] = {}
        anims = FORM_ANIMATIONS.get(form, ["idle", "sleep"])

        for anim in anims:
            self.cache[form][anim] = self._load_frames_for_anim(form, anim)

    def set_animation(self, anim_name, blend=True):
        if not self.current_form:
            return

        if self.current_form not in self.cache:
            self.load_form(self.current_form)

        resolved = self._resolve_animation_name(anim_name)
        available = self.cache.get(self.current_form, {})
        if resolved not in available:
            resolved = "idle"

        if self.current_animation != resolved:
            if blend:
                self.blend_from_anim = self.current_animation
                self.blend_factor = 0.0
                self.blend_elapsed = 0.0
            self.previous_animation = self.current_animation
            self.current_animation = resolved
            self.frame_index = 0
            self.frame_blend = 0.0
            self._last_frame_idx = 0

    def update(self, dt):
        """Delta-time frame advance with sub-frame blend for smooth playback."""
        if not self.current_form or not self.current_animation:
            return

        if self.blend_elapsed < self.blend_duration:
            self.blend_elapsed += dt
            self.blend_factor = min(1.0, self.blend_elapsed / self.blend_duration)
        else:
            self.blend_factor = 1.0
            self.blend_from_anim = None

        self._frame_time += dt
        while self._frame_time >= ANIMATION_SPEED:
            self._frame_time -= ANIMATION_SPEED
            frames = self.cache[self.current_form].get(self.current_animation, [])
            if frames:
                self._last_frame_idx = self.frame_index
                self.frame_index = (self.frame_index + 1) % len(frames)

        if ANIMATION_SPEED > 0:
            self.frame_blend = self._frame_time / ANIMATION_SPEED

    def next_frame(self):
        """Legacy tick-based advance — prefer update(dt)."""
        frames = self.cache.get(self.current_form, {}).get(self.current_animation, [])
        if frames:
            self._last_frame_idx = self.frame_index
            self.frame_index = (self.frame_index + 1) % len(frames)

    def _get_frame_pixmap(self, anim, frame_idx, scale=1.0):
        if not self.current_form:
            return QPixmap()

        anim = self._resolve_animation_name(anim)
        form_cache = self.cache.get(self.current_form, {})
        if anim not in form_cache:
            form_cache[anim] = self._load_frames_for_anim(self.current_form, anim)

        frames = form_cache.get(anim, [])
        if not frames:
            return QPixmap()

        idx = frame_idx % len(frames)
        frame = frames[idx]

        if not self.facing_right:
            transform = QTransform().scale(-1, 1)
            frame = frame.transformed(transform, Qt.TransformationMode.FastTransformation)

        if scale != 1.0:
            target_w = int(frame.width() * scale)
            target_h = int(frame.height() * scale)
            frame = frame.scaled(
                target_w, target_h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.FastTransformation,
            )
            # Disable smoothing for pixel-perfect rendering
            frame.setDevicePixelRatio(1.0)
        return frame

    def _blend_frames(self, frame_a, frame_b, factor):
        if frame_a.isNull():
            return frame_b
        if frame_b.isNull() or factor <= 0.01:
            return frame_a
        if factor >= 0.99:
            return frame_b

        w = max(frame_a.width(), frame_b.width())
        h = max(frame_a.height(), frame_b.height())
        result = QPixmap(w, h)
        result.fill(Qt.GlobalColor.transparent)

        painter = QPainter(result)
        painter.setOpacity(1.0 - factor)
        painter.drawPixmap(0, 0, frame_a)
        painter.setOpacity(factor)
        painter.drawPixmap(0, 0, frame_b)
        painter.end()
        return result

    def get_current_frame(self, scale=1.0, override_anim=None, override_frame_idx=None):
        if not self.current_form or not self.current_animation:
            return QPixmap()

        anim = self._resolve_animation_name(
            override_anim if override_anim else self.current_animation
        )

        if override_frame_idx is not None:
            return self._get_frame_pixmap(anim, override_frame_idx, scale)

        frames = self.cache.get(self.current_form, {}).get(anim, [])
        if not frames:
            return QPixmap()

        curr_idx = self.frame_index % len(frames)
        next_idx = (curr_idx + 1) % len(frames)
        frame_curr = self._get_frame_pixmap(anim, curr_idx, scale)
        frame_next = self._get_frame_pixmap(anim, next_idx, scale)
        current = self._blend_frames(frame_curr, frame_next, self.frame_blend)

        if self.blend_from_anim and self.blend_factor < 1.0:
            prev = self._get_frame_pixmap(self.blend_from_anim, curr_idx, scale)
            current = self._blend_frames(prev, current, self.blend_factor)

        return current

    def get_sprite_size(self, scale=1.0):
        if not self.current_form:
            return 32

        frames = self.cache.get(self.current_form, {}).get(self.current_animation, [])
        if frames and not frames[0].isNull():
            return int(frames[0].width() * scale)

        return int(FORM_SIZES.get(self.current_form, 64) * scale)
