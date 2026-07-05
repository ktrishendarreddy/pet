import os
import json

SAVE_FILE = "save.json"

DEFAULT_STATE = {
    "form": "gastly",
    "behavior_mode": "normal",
    "sounds_enabled": True,
    "follow_mouse": False,
    "stay_in_place": False,
    "sleep_mode": False,
    "click_through": False,
    "scale_factor": 0.15,
    "always_on_top": True,
    "pos_x": None,
    "pos_y": None,
    "sakana_api_key": "",
    "sakana_model": "fugu"
}

def load_save():
    """Loads save state from save.json. Fallbacks to default values if not found or corrupted."""
    if not os.path.exists(SAVE_FILE):
        return DEFAULT_STATE.copy()
        
    try:
        with open(SAVE_FILE, "r") as f:
            data = json.load(f)
            
        # Ensure all keys exist
        for key, val in DEFAULT_STATE.items():
            if key not in data:
                data[key] = val
                
        return data
    except Exception as e:
        print(f"Error loading save.json: {e}. Returning default state.")
        return DEFAULT_STATE.copy()

def save_data(data):
    """Saves the current configuration and position state to save.json."""
    try:
        with open(SAVE_FILE, "w") as f:
            json.dump(data, f, indent=4)
    except Exception as e:
        print(f"Error saving save.json: {e}")
