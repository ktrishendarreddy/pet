import sys
import os
from PyQt6.QtWidgets import QApplication
from save_manager import load_save
from ghost import GhostPet

# Ensure the working directory is the script's directory
# so that assets/ and save.json resolve correctly regardless
# of how the app is launched.
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(_SCRIPT_DIR)

def check_assets():
    """Checks if the required ghost assets exist (per-frame directory layout)."""
    assets_dir = os.path.join(_SCRIPT_DIR, "assets")

    # Only Gastly is required at startup; other forms fall back gracefully
    required_check = os.path.join(assets_dir, "gastly", "idle", "frame1.png")

    if not os.path.exists(required_check):
        print(f"Warning: Core asset missing: {required_check}")
        print("Place frame1.png+ files under assets/gastly/<animation>/")


def main():
    # 1. Ensure assets are ready
    check_assets()
    
    # 2. Load persistent save data
    state_data = load_save()
    
    # 3. Create the PyQt Application
    app = QApplication(sys.argv)
    app.setApplicationName("Pixel Ghost Companion")
    
    # Keep app alive via tray icon even when the main window is
    # hidden or in click-through mode
    app.setQuitOnLastWindowClosed(False)
    
    # 4. Instantiate and show the pet window
    pet = GhostPet(state_data)
    pet.show()
    
    # 5. Run the Qt loop
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
