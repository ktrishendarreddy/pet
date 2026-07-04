# settings.py
from config import PET_SCALE, TARGET_FPS, ANIMATION_SPEED

# -----------------------------------------------------------------
# Size & Rendering
# -----------------------------------------------------------------
# Fraction of screen HEIGHT the sprite occupies. 0.15 = 15%.
# On a 1080p display this gives ~162px tall sprite.

# Named size presets as PET_SCALE fractions (used by the size menu)
SIZE_PRESETS = {
    "Tiny":   0.08,   #  ~86px on 1080p
    "Small":  0.12,   # ~130px on 1080p
    "Normal": 0.15,   # ~162px on 1080p  ← default
    "Large":  0.22,   # ~238px on 1080p
    "Huge":   0.30,   # ~324px on 1080p
}


# Canvas padding around the sprite (pixels added to each side)
SPRITE_PADDING   = 20

# -----------------------------------------------------------------
# Core sprite native pixel sizes (used only as fallback if no asset)
# -----------------------------------------------------------------
FORM_SIZES = {
    "gastly":            128,
    "haunter":           128,
    "gengar":            128,
    "mega_gengar":       128,
    "gigantamax_gengar": 128,
}

# -----------------------------------------------------------------
# Behavior frequency triggers
# -----------------------------------------------------------------
BEHAVIOR_TRIGGERS = {
    "calm":    0.002,   # ~every 30 s
    "normal":  0.007,   # ~every 10-15 s
    "chaotic": 0.02     # ~every 3-5 s
}

# Physics — delta-time based (units: pixels per second)
FLOAT_SPEED    = 150.0
CHASE_SPEED    = 200.0
CURIOSITY_SPEED = 110.0
DRAG_ACCEL     = 18.0
DRAG_DAMPING   = 6.0
MOVE_SMOOTHING = 12.0
BOB_AMPLITUDE  = 3.0
BOB_SPEED      = 3.0     # radians per second

# -----------------------------------------------------------------
# Drift motion
# -----------------------------------------------------------------
DRIFT_SPEED  = 0.8
DRIFT_PHASES = {
    "drift_left":  180,   # 3 s @ 60 FPS
    "pause_1":      60,
    "drift_right": 120,
    "rise":         60,
    "return":       60,
}

# -----------------------------------------------------------------
# Mouse curiosity
# -----------------------------------------------------------------
CURIOSITY_RADIUS    = 300
CURIOSITY_KEEP_AWAY = 125
CURIOSITY_SPEED     = 110.0
MAX_TILT_ANGLE      = 15.0

# -----------------------------------------------------------------
# Blinking
# -----------------------------------------------------------------
BLINK_MIN_TICKS      = 480    # ~8 s
BLINK_MAX_TICKS      = 720    # ~12 s
BLINK_DURATION_TICKS = 9      # ~150 ms

# -----------------------------------------------------------------
# Sleep-bubble particles
# -----------------------------------------------------------------
BUBBLE_SPAWN_RATE  = 0.08
BUBBLE_RISE_SPEED  = 0.6
BUBBLE_WOBBLE_FREQ = 0.1
BUBBLE_WOBBLE_AMP  = 0.8
