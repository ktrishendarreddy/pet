import random
import math
from PyQt6.QtGui import QColor, QBrush, QPen
from PyQt6.QtCore import Qt, QRectF

class ParticleEngine:
    def __init__(self):
        self.smoke_particles = []
        self.trail_particles = []
        self.bubble_particles = []
        
    def add_smoke(self, x, y, count=1, color=None, speed_scale=1.0):
        """Adds rising, expanding smoke particles near the specified location."""
        for _ in range(count):
            life = random.uniform(15.0, 30.0)
            size = random.uniform(4.0, 10.0)
            
            # Default to Gastly/spooky purple colors
            if color is None:
                color = random.choice([
                    QColor(115, 62, 172),  # Purple
                    QColor(163, 110, 220), # Light purple
                    QColor(81, 46, 120)    # Dark purple
                ])
                
            vx = random.uniform(-0.8, 0.8) * speed_scale
            vy = random.uniform(-1.5, -0.2) * speed_scale
            
            self.smoke_particles.append({
                "x": x,
                "y": y,
                "vx": vx,
                "vy": vy,
                "size": size,
                "color": color,
                "life": life,
                "max_life": life
            })
            
    def add_teleport_burst(self, cx, cy, radius=30):
        """Spawns an expanding ring of smoke particles for teleportation transitions."""
        for i in range(24):
            angle = (i / 24.0) * 2 * math.pi + random.uniform(-0.15, 0.15)
            speed = random.uniform(2.0, 4.0)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed
            
            life = random.uniform(20.0, 35.0)
            size = random.uniform(5.0, 9.0)
            
            # Mix purple and white ethereal particles
            color = random.choice([
                QColor(163, 110, 220),  # Light purple
                QColor(255, 255, 255),  # White mist
                QColor(81, 46, 120)     # Dark purple
            ])
            
            # Spawn in a ring shape with random offset
            spawn_x = cx + math.cos(angle) * 5.0 + random.uniform(-10.0, 10.0)
            spawn_y = cy + math.sin(angle) * 5.0 + random.uniform(-10.0, 10.0)
            
            self.smoke_particles.append({
                "x": spawn_x,
                "y": spawn_y,
                "vx": vx,
                "vy": vy,
                "size": size,
                "color": color,
                "life": life,
                "max_life": life
            })

    def add_trail(self, pixmap, x, y, max_life=12.0):
        """Adds a ghostly shadow trail silhouette of the active sprite."""
        self.trail_particles.append({
            "pixmap": pixmap,
            "x": x,
            "y": y,
            "life": max_life,
            "max_life": max_life
        })

    def add_bubble(self, x, y):
        """Adds a small rising ghost bubble for sleep mode."""
        life = random.uniform(40.0, 60.0)
        size = random.uniform(4.0, 8.0)
        wobble_phase = random.uniform(0, 2 * math.pi)
        
        color = random.choice([
            QColor(163, 110, 220, 180),  # Light purple
            QColor(115, 218, 224, 180),  # Light cyan/blue
            QColor(220, 220, 255, 180)   # Pale blue-white
        ])
        
        self.bubble_particles.append({
            "x": x,
            "y": y,
            "start_x": x,
            "size": size,
            "color": color,
            "life": life,
            "max_life": life,
            "wobble_phase": wobble_phase
        })

    def update(self):
        """Updates physics and lifetimes of all active particles."""
        # 1. Update Smoke
        for p in self.smoke_particles:
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            # Apply slight drag and float buoyancy
            p["vx"] *= 0.98
            p["vy"] -= 0.02  # Float upwards
            p["life"] -= 1.0
            # Gradually shrink
            p["size"] = max(1.0, p["size"] - 0.15)
            
        self.smoke_particles = [p for p in self.smoke_particles if p["life"] > 0]
        
        # 2. Update Trail Shadows
        for t in self.trail_particles:
            t["life"] -= 1.0
            
        self.trail_particles = [t for t in self.trail_particles if t["life"] > 0]
        
        # 3. Update Bubbles
        from settings import BUBBLE_RISE_SPEED, BUBBLE_WOBBLE_FREQ, BUBBLE_WOBBLE_AMP
        for b in self.bubble_particles:
            b["y"] -= BUBBLE_RISE_SPEED
            b["wobble_phase"] += BUBBLE_WOBBLE_FREQ
            # Wobble horizontally
            b["x"] = b["start_x"] + math.sin(b["wobble_phase"]) * (b["size"] * BUBBLE_WOBBLE_AMP)
            b["life"] -= 1.0
            
        self.bubble_particles = [b for b in self.bubble_particles if b["life"] > 0]

    def draw(self, painter):
        """Draws all active particles on the QPainter canvas."""
        # A. Draw Trail Shadows first (rendered behind the ghost itself)
        painter.setPen(Qt.PenStyle.NoPen)
        for t in self.trail_particles:
            # Opacity fades out linearly with lifetime
            opacity = max(0.0, min(0.6, t["life"] / t["max_life"]))
            painter.setOpacity(opacity)
            painter.drawPixmap(int(t["x"]), int(t["y"]), t["pixmap"])
            
        # Restore painter opacity
        painter.setOpacity(1.0)
        
        # B. Draw Smoke Particles
        for p in self.smoke_particles:
            alpha = int((p["life"] / p["max_life"]) * 180)  # Max opacity 180
            color = p["color"]
            
            painter.setBrush(QBrush(QColor(color.red(), color.green(), color.blue(), alpha)))
            painter.setPen(Qt.PenStyle.NoPen)
            
            painter.drawEllipse(QRectF(
                p["x"] - p["size"]/2.0, 
                p["y"] - p["size"]/2.0, 
                p["size"], 
                p["size"]
            ))
            
        # C. Draw Bubble Particles (translucent outline with a white shine dot)
        for b in self.bubble_particles:
            alpha = int((b["life"] / b["max_life"]) * 255)
            c = b["color"]
            bubble_color = QColor(c.red(), c.green(), c.blue(), int(alpha * (c.alpha() / 255.0)))
            
            # Setup bubble pen
            pen = QPen(bubble_color, 1)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            
            # Draw main bubble body
            bx = b["x"] - b["size"]/2.0
            by = b["y"] - b["size"]/2.0
            painter.drawEllipse(QRectF(bx, by, b["size"], b["size"]))
            
            # Draw tiny specular highlight dot
            highlight_color = QColor(255, 255, 255, alpha)
            painter.setPen(QPen(highlight_color, 1))
            # Put highlight in the top-right quadrant
            hx = int(b["x"] + b["size"] * 0.15)
            hy = int(b["y"] - b["size"] * 0.15)
            painter.drawPoint(hx, hy)

