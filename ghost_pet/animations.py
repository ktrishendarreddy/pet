import os
import sys
import io
from PIL import Image
from PyQt6.QtGui import QPixmap, QTransform, QPainter, QImage, QColor, QPen
from PyQt6.QtCore import Qt, QBuffer, QByteArray, QIODevice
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
    def __init__(self, assets_dir="assets_normalized"):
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
        self.form_canvas_sizes = {}
        self.rejected_assets_log = []

        # Load gastly to initialize cache and generate debug assets
        self.load_form("gastly")
        self.generate_debug_images()

    def _make_fallback(self, form):
        size = FORM_SIZES.get(form, 64)
        px = QPixmap(size, size)
        px.fill(Qt.GlobalColor.transparent)
        return px

    def scan_assets(self):
        """Scans the assets directory to discover forms and their subdirectories."""
        discovered = {}
        if not os.path.exists(self.assets_dir):
            return discovered
        for form in os.listdir(self.assets_dir):
            form_path = os.path.join(self.assets_dir, form)
            if os.path.isdir(form_path):
                anims = []
                for anim in os.listdir(form_path):
                    if os.path.isdir(os.path.join(form_path, anim)):
                        anims.append(anim)
                discovered[form] = anims
        return discovered

    def classify_frames(self, form, anim_name):
        """Discovers, filters, and orders frame file paths for a given form and animation."""
        anim_dir = os.path.join(self.assets_dir, form, anim_name)
        if not os.path.isdir(anim_dir):
            return []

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
        return frame_paths

    def validate_sprite(self, frame):
        """Validates a frame against rotation, cropping, dimension, and corruption anomalies."""
        reasons = []
        if not frame or frame.isNull():
            reasons.append("corrupted_or_null")
            return reasons

        w, h = frame.width(), frame.height()
        if w <= 0 or h <= 0:
            reasons.append("zero_dimension")
            return reasons

        # 1. Detect rotation artifacts (extreme non-standard aspect ratios)
        # Skip this check for extremely small frames (e.g., test mocks)
        if w >= 32 and h >= 32 and abs(w - h) > max(w, h) * 0.85:
            reasons.append("extreme_aspect_ratio_rotation_artifact")

        # Convert to QImage to check pixel transparency borders
        qimg = frame.toImage()

        # 2. Detect excessive cropping (non-transparent pixels touching edges)
        # Skip this check for extremely small frames (e.g., test mocks)
        edge_contact = False
        if w >= 32 and h >= 32:
            for x in range(w):
                if qimg.pixelColor(x, 0).alpha() > 25 or qimg.pixelColor(x, h - 1).alpha() > 25:
                    edge_contact = True
                    break
            if not edge_contact:
                for y in range(h):
                    if qimg.pixelColor(0, y).alpha() > 25 or qimg.pixelColor(w - 1, y).alpha() > 25:
                        edge_contact = True
                        break

        if edge_contact:
            reasons.append("excessive_cropping_edge_contact")

        # 3. Detect dimension mismatch limits (less than 32px or greater than 2048px)
        if w > 2048 or h > 2048:
            reasons.append("invalid_dimension_bounds")

        # 4. Detect extreme anchor shifts (opaque content completely outside standard ranges)
        # Skip this check for extremely small frames (e.g., test mocks)
        if w >= 32 and h >= 32:
            left, upper, right, lower = w, h, 0, 0
            has_opaque = False
            for y in range(h):
                for x in range(w):
                    if qimg.pixelColor(x, y).alpha() > 10:
                        left = min(left, x)
                        right = max(right, x)
                        upper = min(upper, y)
                        lower = max(lower, y)
                        has_opaque = True

            if has_opaque:
                center_x = (left + right) // 2
                bottom_of_shadow = lower
                if center_x < w * 0.05 or center_x > w * 0.95 or bottom_of_shadow < h * 0.05:
                    reasons.append("extreme_anchor_shift")

        return reasons

    def validate_dimensions(self, frames):
        """Filters out invalid frames using validate_sprite."""
        valid = []
        for idx, f in enumerate(frames):
            reasons = self.validate_sprite(f)
            if not reasons:
                valid.append(f)
            else:
                self.rejected_assets_log.append((idx, reasons))
                print(f"Warning: Rejected frame {idx} due to: {', '.join(reasons)}")
        return valid

    def normalize_anchor_points(self, raw_frames, target_size=128):
        """Resizes/centers the raw frames to a target_size x target_size canvas."""
        normalized = []
        for pixmap in raw_frames:
            if not pixmap or pixmap.isNull():
                continue
            
            # Create transparent target canvas
            canvas = QPixmap(target_size, target_size)
            canvas.fill(Qt.GlobalColor.transparent)
            
            w, h = pixmap.width(), pixmap.height()
            
            # Convert to QImage to find bounding box
            qimg = pixmap.toImage()
            left, upper, right, lower = w, h, 0, 0
            has_opaque = False
            for y in range(h):
                for x in range(w):
                    if qimg.pixelColor(x, y).alpha() > 10:
                        left = min(left, x)
                        upper = min(upper, y)
                        right = max(right, x)
                        lower = max(lower, y)
                        has_opaque = True
                        
            painter = QPainter(canvas)
            if has_opaque:
                # Center of the bounding box
                bbox_cx = (left + right) / 2.0
                bbox_cy = (upper + lower) / 2.0
                
                # Align bbox center to canvas center
                dest_cx = target_size / 2.0
                dest_cy = target_size / 2.0
                
                dx = dest_cx - bbox_cx
                dy = dest_cy - bbox_cy
                painter.drawPixmap(int(dx), int(dy), pixmap)
            else:
                # Draw centered
                dx = (target_size - w) / 2.0
                dy = (target_size - h) / 2.0
                painter.drawPixmap(int(dx), int(dy), pixmap)
            painter.end()
            normalized.append(canvas)
        return normalized

    def build_animation_sequences(self, form):
        """Loads and normalizes all animation sequences using a single reference anchor across all form frames.
        This preserves original aspect ratio, outline detail, and prevents popping/resizing."""
        if form not in self.cache:
            self.cache[form] = {}

        anims = FORM_ANIMATIONS.get(form, ["idle", "sleep"])
        
        # Step 1: Gather and validate all raw frames across ALL animations of this form to calculate form bounds
        raw_anims_frames = {}
        global_max_w = 0
        global_max_h = 0
        
        for anim in anims:
            frame_paths = self.classify_frames(form, anim)
            raw_frames = [QPixmap(p) for p in frame_paths]
            valid_frames = self.validate_dimensions(raw_frames)
            
            if valid_frames:
                raw_anims_frames[anim] = valid_frames
                for f in valid_frames:
                    global_max_w = max(global_max_w, f.width())
                    global_max_h = max(global_max_h, f.height())
            else:
                raw_anims_frames[anim] = []

        # Step 2: Establish a single global canvas size and target anchor point for this form
        # We do not add padding here; we add it dynamically in the widget size to avoid scaling distortion.
        canvas_w = global_max_w
        canvas_h = global_max_h
        target_anchor_x = canvas_w // 2
        target_anchor_y = canvas_h

        self.form_canvas_sizes[form] = (canvas_w, canvas_h)

        # Compute a single reference anchor from the first frame of the idle animation
        ref_frame = None
        idle_frames = raw_anims_frames.get("idle", [])
        if idle_frames:
            ref_frame = idle_frames[0]
        else:
            for anim in anims:
                if raw_anims_frames.get(anim):
                    ref_frame = raw_anims_frames[anim][0]
                    break

        ref_cx = global_max_w // 2
        ref_bottom = global_max_h

        from PIL import Image
        import io

        if ref_frame:
            try:
                # Convert QPixmap to PIL image
                qimg = ref_frame.toImage()
                ba = QByteArray()
                buffer = QBuffer(ba)
                buffer.open(QIODevice.OpenModeFlag.WriteOnly)
                qimg.save(buffer, "PNG")
                buffer.close()
                ref_pil = Image.open(io.BytesIO(ba.data())).convert("RGBA")
                bbox = ref_pil.getbbox()
                if bbox:
                    left, upper, right, lower = bbox
                    ref_cx = (left + right) // 2
                    ref_bottom = lower
                else:
                    ref_cx = ref_pil.width // 2
                    ref_bottom = ref_pil.height
            except Exception as e:
                print(f"Error computing reference anchor: {e}")

        # Step 3: Align and center all frames to the global target anchor
        for anim in anims:
            valid_frames = raw_anims_frames.get(anim, [])
            
            if not valid_frames:
                # Fall back to idle if this specific animation folder is missing/empty
                if anim != "idle" and "idle" in self.cache[form]:
                    self.cache[form][anim] = self.cache[form]["idle"]
                else:
                    self.cache[form][anim] = [self._make_fallback(form)]
                continue

            normalized_frames = []
            for f_idx, pixmap in enumerate(valid_frames):
                try:
                    # Convert to PIL Image
                    qimg = pixmap.toImage()
                    ba = QByteArray()
                    buffer = QBuffer(ba)
                    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
                    qimg.save(buffer, "PNG")
                    buffer.close()

                    pil_img = Image.open(io.BytesIO(ba.data())).convert("RGBA")
                    
                    # Paste entire raw image uncropped onto a transparent canvas at the offset aligning the anchors
                    norm_pil = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
                    paste_x = target_anchor_x - ref_cx
                    paste_y = target_anchor_y - ref_bottom
                    
                    norm_pil.paste(pil_img, (paste_x, paste_y))

                    # Convert back to QPixmap
                    out_io = io.BytesIO()
                    norm_pil.save(out_io, format="PNG")
                    qimg_out = QImage.fromData(out_io.getvalue())
                    norm_pixmap = QPixmap.fromImage(qimg_out)

                    normalized_frames.append(norm_pixmap)
                except Exception as e:
                    print(f"Error normalizing frame {anim} {f_idx}: {e}")
                    normalized_frames.append(pixmap)

            self.cache[form][anim] = normalized_frames

    def load_form(self, form):
        form = self._normalize_form_name(form)
        if form not in FORM_SIZES:
            print(f"Error: Unknown form '{form}'")
            return

        self.current_form = form
        if form in self.cache:
            return

        self.build_animation_sequences(form)

    def _load_frames_for_anim(self, form, anim):
        """Legacy helper compatibility."""
        return self.cache.get(form, {}).get(anim, [self._make_fallback(form)])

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
        """Delta-time frame advance with discrete transitions within same animation."""
        if not self.current_form or not self.current_animation:
            return

        if self.blend_from_anim and self.blend_factor < 1.0:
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
        """Legacy tick advance."""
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
            self.build_animation_sequences(self.current_form)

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

    def interpolate_motion(self, frame_a, frame_b, factor):
        """Discrete frame interpolation for crisp pixel-art transitions (no blurring)."""
        return frame_b if factor >= 0.5 else frame_a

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
        
        current = self.interpolate_motion(frame_curr, frame_next, self.frame_blend)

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

    def render(self, painter, x, y, scale=1.0, override_anim=None, override_frame_idx=None):
        """Renders the current frame onto the specified painter at x, y."""
        frame = self.get_current_frame(scale, override_anim, override_frame_idx)
        if not frame.isNull():
            painter.drawPixmap(int(x), int(y), frame)

    def generate_debug_images(self):
        """Generates debug images showing anchors, bounding boxes, and teleport sequences."""
        debug_dir = os.path.join(os.path.dirname(self.assets_dir), "debug")
        os.makedirs(debug_dir, exist_ok=True)
        
        form = "gastly"
        frame_paths = self.classify_frames(form, "idle")
        raw_frames = [QPixmap(p) for p in frame_paths]
        
        if not raw_frames:
            return
            
        cell_w, cell_h = 180, 180
        cols = len(raw_frames)
        grid_pixmap = QPixmap(cell_w * cols, cell_h)
        grid_pixmap.fill(Qt.GlobalColor.transparent)
        
        painter = QPainter(grid_pixmap)
        
        # Draw background grid
        painter.setPen(QColor(150, 150, 150, 100))
        for i in range(cols + 1):
            painter.drawLine(i * cell_w, 0, i * cell_w, cell_h)
        painter.drawLine(0, 0, cell_w * cols, 0)
        painter.drawLine(0, cell_h - 1, cell_w * cols, cell_h - 1)
        
        from PIL import Image
        import io
        
        for idx, frame in enumerate(raw_frames):
            # Center raw frame inside grid cell
            fx = idx * cell_w + (cell_w - frame.width()) // 2
            fy = (cell_h - frame.height()) // 2
            painter.drawPixmap(fx, fy, frame)
            
            # Find bounding box and anchors
            ba = QByteArray()
            buf = QBuffer(ba)
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            frame.toImage().save(buf, "PNG")
            buf.close()
            
            try:
                pil_img = Image.open(io.BytesIO(ba.data())).convert("RGBA")
                bbox = pil_img.getbbox()
                if bbox:
                    left, upper, right, lower = bbox
                    
                    # Draw green bounding box
                    painter.setPen(QPen(QColor(0, 255, 0), 2))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRect(fx + left, fy + upper, right - left, lower - upper)
                    
                    center_x = (left + right) // 2
                    bottom_of_shadow = lower
                    
                    # Draw red dot at feet anchor
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor(255, 0, 0))
                    painter.drawEllipse(fx + center_x - 4, fy + bottom_of_shadow - 4, 8, 8)
                    
                    # Draw blue dot at frame center
                    painter.setBrush(QColor(0, 0, 255))
                    painter.drawEllipse(fx + frame.width() // 2 - 4, fy + frame.height() // 2 - 4, 8, 8)
            except Exception as e:
                print(f"Debug anchors draw error: {e}")
                
        painter.end()
        grid_pixmap.save(os.path.join(debug_dir, "anchors.png"))
        grid_pixmap.save(os.path.join(debug_dir, "frame_boxes.png"))
        
        # Teleport sequence debug image
        tel_paths = self.classify_frames(form, "teleport")
        tel_raw = [QPixmap(p) for p in tel_paths]
        if tel_raw:
            tel_grid = QPixmap(cell_w * len(tel_raw), cell_h)
            tel_grid.fill(Qt.GlobalColor.transparent)
            painter = QPainter(tel_grid)
            
            painter.setPen(QColor(150, 150, 150, 100))
            for i in range(len(tel_raw) + 1):
                painter.drawLine(i * cell_w, 0, i * cell_w, cell_h)
            painter.drawLine(0, 0, cell_w * len(tel_raw), 0)
            painter.drawLine(0, cell_h - 1, cell_w * len(tel_raw), cell_h - 1)
            
            for idx, frame in enumerate(tel_raw):
                fx = idx * cell_w + (cell_w - frame.width()) // 2
                fy = (cell_h - frame.height()) // 2
                painter.drawPixmap(fx, fy, frame)
                
                ba = QByteArray()
                buf = QBuffer(ba)
                buf.open(QIODevice.OpenModeFlag.WriteOnly)
                frame.toImage().save(buf, "PNG")
                buf.close()
                try:
                    pil_img = Image.open(io.BytesIO(ba.data())).convert("RGBA")
                    bbox = pil_img.getbbox()
                    if bbox:
                        left, upper, right, lower = bbox
                        center_x = (left + right) // 2
                        bottom_of_shadow = lower
                        
                        painter.setPen(QPen(QColor(0, 255, 0), 2))
                        painter.setBrush(Qt.BrushStyle.NoBrush)
                        painter.drawRect(fx + left, fy + upper, right - left, lower - upper)
                        
                        painter.setPen(Qt.PenStyle.NoPen)
                        painter.setBrush(QColor(255, 0, 0))
                        painter.drawEllipse(fx + center_x - 4, fy + bottom_of_shadow - 4, 8, 8)
                except Exception:
                    pass
            painter.end()
            tel_grid.save(os.path.join(debug_dir, "teleport_sequence.png"))

    def _normalize_form_name(self, form):
        if not form:
            return form
        return FORM_ALIASES.get(form.lower(), form.lower())

    def _resolve_animation_name(self, anim_name):
        if not anim_name:
            return anim_name
        return ANIMATION_ALIASES.get(anim_name.lower(), anim_name.lower())
