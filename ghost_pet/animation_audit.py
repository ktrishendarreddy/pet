"""
Animation audit, auto-repair, and report generation for ghost pet sprite assets.
"""
import os
import re
import json
from dataclasses import dataclass, field, asdict
from typing import Optional

from PyQt6.QtGui import QPixmap, QImage
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

from animations import FORM_ANIMATIONS, resource_path
from settings import FORM_SIZES

FRAME_PATTERN = re.compile(r"^frame(\d+)\.png$", re.IGNORECASE)

# Sprite-sheet frame widths per form (from generate_assets.py)
SHEET_FRAME_WIDTH = {
    "gastly": 32,
    "haunter": 40,
    "gengar": 48,
    "mega_gengar": 56,
    "gigantamax_gengar": 72,
}

SHEET_ANIM_ALIASES = {
    "move": "drift",
    "idle": "idle",
    "sleep": "sleep",
}


@dataclass
class AnimationReport:
    animation_name: str
    total_frames: int = 0
    missing_frames: list = field(default_factory=list)
    duplicate_frames: list = field(default_factory=list)
    frame_dimensions: list = field(default_factory=list)
    offset_problems: list = field(default_factory=list)
    fps_stability: str = "stable"
    issues: list = field(default_factory=list)
    recommended_fixes: list = field(default_factory=list)
    repairs_applied: list = field(default_factory=list)


@dataclass
class FormReport:
    form: str
    animations: list = field(default_factory=list)
    total_issues: int = 0
    repairs_applied: list = field(default_factory=list)


class AnimationAuditor:
    def __init__(self, assets_dir="assets", auto_repair=True):
        self.assets_dir = resource_path(assets_dir)
        self.auto_repair = auto_repair
        self.reports: list[FormReport] = []

    def audit_all(self) -> list[FormReport]:
        self.reports = []
        for form in FORM_SIZES:
            self.reports.append(self.audit_form(form))
        return self.reports

    def audit_form(self, form: str) -> FormReport:
        report = FormReport(form=form)
        expected_anims = FORM_ANIMATIONS.get(form, ["idle", "sleep"])

        if self.auto_repair:
            self._repair_sprite_sheets(form, report)

        for anim in expected_anims:
            anim_report = self._audit_animation(form, anim)
            report.animations.append(anim_report)
            report.total_issues += len(anim_report.issues)

        return report

    def _repair_sprite_sheets(self, form: str, report: FormReport):
        """Split legacy horizontal sprite sheets into per-frame directories."""
        form_dir = os.path.join(self.assets_dir, form)
        if not os.path.isdir(form_dir):
            return

        frame_w = SHEET_FRAME_WIDTH.get(form, FORM_SIZES.get(form, 64))

        for sheet_name, anim_name in SHEET_ANIM_ALIASES.items():
            sheet_path = os.path.join(form_dir, f"{sheet_name}.png")
            anim_dir = os.path.join(form_dir, anim_name)

            if not os.path.isfile(sheet_path):
                continue
            if os.path.isdir(anim_dir) and any(
                f.lower().startswith("frame") for f in os.listdir(anim_dir)
            ):
                continue

            os.makedirs(anim_dir, exist_ok=True)
            sheet = QPixmap(sheet_path)
            if sheet.isNull():
                report.repairs_applied.append(f"Failed to load sprite sheet: {sheet_path}")
                continue

            sheet_h = sheet.height()
            num_frames = max(1, sheet.width() // frame_w)

            for i in range(num_frames):
                frame_img = sheet.copy(i * frame_w, 0, frame_w, sheet_h)
                out_path = os.path.join(anim_dir, f"frame{i + 1}.png")
                frame_img.save(out_path)

            msg = f"Split {sheet_path} -> {anim_name}/ ({num_frames} frames)"
            report.repairs_applied.append(msg)

    def _audit_animation(self, form: str, anim: str) -> AnimationReport:
        anim_dir = os.path.join(self.assets_dir, form, anim)
        result = AnimationReport(animation_name=anim)

        if not os.path.isdir(anim_dir):
            result.issues.append(f"Missing animation directory: {anim_dir}")
            result.recommended_fixes.append(f"Create {anim_dir} with frame1.png+")
            return result

        entries = sorted(os.listdir(anim_dir))
        frame_files = {}
        for entry in entries:
            match = FRAME_PATTERN.match(entry)
            if match and entry.lower().endswith(".png"):
                idx = int(match.group(1))
                frame_files[idx] = os.path.join(anim_dir, entry)

        if not frame_files:
            result.issues.append("No frame*.png files found")
            result.recommended_fixes.append("Add numbered frame1.png, frame2.png, ...")
            return result

        indices = sorted(frame_files.keys())
        result.total_frames = len(indices)

        # Missing frame sequence gaps
        expected = list(range(1, indices[-1] + 1))
        result.missing_frames = [i for i in expected if i not in indices]
        if result.missing_frames:
            result.issues.append(f"Missing frame indices: {result.missing_frames}")
            result.recommended_fixes.append("Renumber frames sequentially from frame1")

        # Duplicate detection via file hash
        seen_hashes = {}
        for idx, path in frame_files.items():
            px = QPixmap(path)
            if px.isNull():
                result.issues.append(f"Corrupt frame: {path}")
                continue

            img = px.toImage()
            digest = img.cacheKey()
            dim = (px.width(), px.height())
            result.frame_dimensions.append({"frame": idx, "width": dim[0], "height": dim[1]})

            if digest in seen_hashes:
                dup = seen_hashes[digest]
                result.duplicate_frames.append({"frame": idx, "duplicate_of": dup})
                result.issues.append(f"frame{idx} duplicates frame{dup}")
            else:
                seen_hashes[digest] = idx

        # Dimension consistency
        if result.frame_dimensions:
            base_w = result.frame_dimensions[0]["width"]
            base_h = result.frame_dimensions[0]["height"]
            for dim in result.frame_dimensions[1:]:
                if dim["width"] != base_w or dim["height"] != base_h:
                    result.issues.append(
                        f"frame{dim['frame']} size {dim['width']}x{dim['height']} "
                        f"!= base {base_w}x{base_h}"
                    )
                    result.recommended_fixes.append(
                        f"Rescale frame{dim['frame']} to {base_w}x{base_h}"
                    )
                    if self.auto_repair:
                        path = frame_files[dim["frame"]]
                        px = QPixmap(path)
                        fixed = px.scaled(
                            base_w, base_h,
                            Qt.AspectRatioMode.IgnoreAspectRatio,
                            Qt.TransformationMode.FastTransformation,
                        )
                        fixed.save(path)
                        result.repairs_applied.append(
                            f"Rescaled {path} to {base_w}x{base_h}"
                        )

            # Offset / transparency anchor check
            anchor = self._compute_anchor(frame_files[indices[0]])
            for idx in indices[1:]:
                other = self._compute_anchor(frame_files[idx])
                dx = abs(other[0] - anchor[0])
                dy = abs(other[1] - anchor[1])
                if dx > 3 or dy > 3:
                    result.offset_problems.append(
                        {"frame": idx, "anchor_drift_x": dx, "anchor_drift_y": dy}
                    )
                    result.issues.append(f"frame{idx} visual anchor drifts by ({dx}, {dy})px")

        # Timing / flicker heuristics
        if len(result.duplicate_frames) > len(indices) * 0.4:
            result.fps_stability = "unstable (excessive duplicate frames)"
        elif result.missing_frames:
            result.fps_stability = "unstable (gaps in sequence)"
        else:
            result.fps_stability = "stable"

        if not result.recommended_fixes and result.issues:
            result.recommended_fixes.append("Review frame sequence and re-export assets")

        return result

    @staticmethod
    def _compute_anchor(path: str) -> tuple[int, int]:
        """Bottom-center of opaque pixels — sprite footing anchor."""
        px = QPixmap(path)
        if px.isNull():
            return (0, 0)
        img = px.toImage()
        w, h = img.width(), img.height()
        min_x, max_x = w, 0
        bottom_y = 0
        found = False
        for y in range(h):
            for x in range(w):
                if img.pixelColor(x, y).alpha() > 20:
                    found = True
                    min_x = min(min_x, x)
                    max_x = max(max_x, x)
                    bottom_y = max(bottom_y, y)
        if not found:
            return (w // 2, h // 2)
        return ((min_x + max_x) // 2, bottom_y)

    def generate_text_report(self) -> str:
        lines = ["=" * 60, "ANIMATION AUDIT REPORT", "=" * 60, ""]
        for form_report in self.reports:
            lines.append(f"Form: {form_report.form}")
            lines.append(f"Total Issues: {form_report.total_issues}")
            if form_report.repairs_applied:
                lines.append("Repairs Applied:")
                for r in form_report.repairs_applied:
                    lines.append(f"  - {r}")
            lines.append("")

            for anim in form_report.animations:
                lines.append(f"Animation Name: {anim.animation_name}")
                lines.append(f"  Total Frames: {anim.total_frames}")
                lines.append(f"  Missing Frames: {anim.missing_frames or 'none'}")
                lines.append(f"  Duplicate Frames: {len(anim.duplicate_frames)}")
                if anim.frame_dimensions:
                    dims = {(d['width'], d['height']) for d in anim.frame_dimensions}
                    lines.append(f"  Frame Dimensions: {', '.join(f'{w}x{h}' for w, h in dims)}")
                lines.append(f"  Offset Problems: {len(anim.offset_problems)}")
                lines.append(f"  FPS Stability: {anim.fps_stability}")
                if anim.issues:
                    lines.append("  Issues:")
                    for issue in anim.issues:
                        lines.append(f"    ! {issue}")
                if anim.recommended_fixes:
                    lines.append("  Recommended Fixes:")
                    for fix in anim.recommended_fixes:
                        lines.append(f"    > {fix}")
                if anim.repairs_applied:
                    lines.append("  Auto-Repairs:")
                    for fix in anim.repairs_applied:
                        lines.append(f"    + {fix}")
                lines.append("")

        return "\n".join(lines)

    def save_json(self, path: str):
        data = []
        for form_report in self.reports:
            entry = {
                "form": form_report.form,
                "total_issues": form_report.total_issues,
                "repairs_applied": form_report.repairs_applied,
                "animations": [asdict(a) for a in form_report.animations],
            }
            data.append(entry)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)


if __name__ == "__main__":
    app = QApplication([])
    auditor = AnimationAuditor(auto_repair=True)
    auditor.audit_all()
    print(auditor.generate_text_report())
    auditor.save_json("animation_audit_report.json")
    print("\nReport saved to animation_audit_report.json")
