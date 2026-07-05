from PyQt6.QtWidgets import QMenu
from PyQt6.QtGui import QAction, QActionGroup

class GhostMenu(QMenu):
    def __init__(self, data, ghost_pet):
        """
        Creates a custom stylized context menu shared between the widget
        and the system tray icon, keeping action states synchronized.
        """
        super().__init__(ghost_pet)
        self.data = data
        self.ghost = ghost_pet
        self.init_ui()
        
    def init_ui(self):
        # Spooky Purple QSS Styling
        self.setStyleSheet("""
            QMenu {
                background-color: #121020;
                color: #f4f4f4;
                border: 1px solid #73eff7;
                font-family: 'Segoe UI', Arial, sans-serif;
                font-size: 12px;
            }
            QMenu::item {
                padding: 6px 28px 6px 22px;
            }
            QMenu::item:selected {
                background-color: #512e78;
                color: #73eff7;
            }
            QMenu::item:disabled {
                color: #4b5070;
            }
            QMenu::separator {
                height: 1px;
                background-color: #3b3a50;
                margin: 4px 6px 4px 6px;
            }
            QMenu::right-arrow {
                image: none; /* remove default arrow to replace with character */
                color: #73eff7;
            }
        """)
        
        # 1. Change Form Submenu
        self.form_menu = QMenu("Change Form", self)
        self.form_menu.setStyleSheet(self.styleSheet())
        self.form_group = QActionGroup(self)
        self.form_group.setExclusive(True)
        
        forms = [
            ("Gastly", "gastly"),
            ("Haunter", "haunter"),
            ("Gengar", "gengar"),
            ("Mega Gengar", "mega_gengar"),
            ("Gigantamax Gengar", "gigantamax_gengar")
        ]
        
        self.form_actions = {}
        for label, code in forms:
            action = QAction(label, self.form_menu, checkable=True)
            action.setData(code)
            if self.data["form"] == code:
                action.setChecked(True)
            action.triggered.connect(self.on_form_selected)
            self.form_group.addAction(action)
            self.form_menu.addAction(action)
            self.form_actions[code] = action
            
        self.addMenu(self.form_menu)
        
        # 2. Activity Intensity Submenu
        self.behavior_menu = QMenu("Activity Intensity", self)
        self.behavior_menu.setStyleSheet(self.styleSheet())
        self.behavior_group = QActionGroup(self)
        self.behavior_group.setExclusive(True)
        
        modes = [
            ("Calm", "calm"),
            ("Normal", "normal"),
            ("Chaos", "chaotic")
        ]
        
        self.behavior_actions = {}
        for label, code in modes:
            action = QAction(label, self.behavior_menu, checkable=True)
            action.setData(code)
            if self.data["behavior_mode"] == code:
                action.setChecked(True)
            action.triggered.connect(self.on_behavior_selected)
            self.behavior_group.addAction(action)
            self.behavior_menu.addAction(action)
            self.behavior_actions[code] = action
            
        self.addMenu(self.behavior_menu)
        
        # 2.5 Size Submenu
        self.size_menu = QMenu("Size", self)
        self.size_menu.setStyleSheet(self.styleSheet())
        self.size_group = QActionGroup(self)
        self.size_group.setExclusive(True)
        
        from settings import SIZE_PRESETS
        
        self.size_actions = {}
        for label, scale_val in SIZE_PRESETS.items():
            action = QAction(f"{label} ({int(scale_val * 100)}%)", self.size_menu, checkable=True)
            action.setData(scale_val)
            # Find closest matching scale
            if abs(self.data["scale_factor"] - scale_val) < 0.01:
                action.setChecked(True)
            action.triggered.connect(self.on_size_selected)
            self.size_group.addAction(action)
            self.size_menu.addAction(action)
            self.size_actions[label] = action
            
        self.addMenu(self.size_menu)
        self.addSeparator()
        
        # 3. Sound Effects Toggle
        self.sound_action = QAction("Enable Sounds", self, checkable=True)
        self.sound_action.setChecked(self.data["sounds_enabled"])
        self.sound_action.triggered.connect(self.on_sound_toggled)
        self.addAction(self.sound_action)
        
        # 4. Sleep Mode Toggle
        self.sleep_action = QAction("Go to Sleep", self, checkable=True)
        self.sleep_action.setChecked(self.data["sleep_mode"])
        self.sleep_action.triggered.connect(self.on_sleep_toggled)
        self.addAction(self.sleep_action)
        
        # 5. Follow Mouse Toggle
        self.follow_action = QAction("Follow Mouse", self, checkable=True)
        self.follow_action.setChecked(self.data["follow_mouse"])
        self.follow_action.triggered.connect(self.on_follow_toggled)
        self.addAction(self.follow_action)

        # 6. Stay In Place Toggle
        self.stay_action = QAction("Stay In Place", self, checkable=True)
        self.stay_action.setChecked(self.data["stay_in_place"])
        self.stay_action.triggered.connect(self.on_stay_toggled)
        self.addAction(self.stay_action)

        # 7. Click-Through Toggle
        self.click_through_action = QAction("Toggle Click Through", self, checkable=True)
        self.click_through_action.setChecked(self.data["click_through"])
        self.click_through_action.triggered.connect(self.on_click_through_toggled)
        self.addAction(self.click_through_action)
        
        self.addSeparator()
        
        # 7.5 AI Converse
        pet_name = self.data["form"].replace("_", " ").title()
        self.chat_action = QAction(f"Converse with {pet_name}", self)
        self.chat_action.triggered.connect(self.on_chat_triggered)
        self.addAction(self.chat_action)
        
        self.addSeparator()
        
        # 8. Exit App
        exit_action = QAction("Exit Ghost Pet", self)
        exit_action.triggered.connect(self.ghost.exit_app)
        self.addAction(exit_action)
        
    def on_form_selected(self):
        action = self.sender()
        if action and action.isChecked():
            form_code = action.data()
            self.ghost.change_form(form_code)
            
    def on_behavior_selected(self):
        action = self.sender()
        if action and action.isChecked():
            mode_code = action.data()
            self.ghost.change_behavior_mode(mode_code)
            
    def on_sound_toggled(self, checked):
        self.data["sounds_enabled"] = checked
        self.ghost.save_settings()
        
    def on_follow_toggled(self, checked):
        self.data["follow_mouse"] = checked
        # Uncheck sleep if follow is enabled
        if checked and self.data["sleep_mode"]:
            self.data["sleep_mode"] = False
            self.ghost.save_settings()
            self.update_action_checks()
        self.ghost.save_settings()
        
    def on_stay_toggled(self, checked):
        self.data["stay_in_place"] = checked
        # Uncheck sleep if stay in place is enabled
        if checked and self.data["sleep_mode"]:
            self.data["sleep_mode"] = False
            self.ghost.save_settings()
            self.update_action_checks()
        self.ghost.save_settings()
        
    def on_sleep_toggled(self, checked):
        self.data["sleep_mode"] = checked
        if checked:
            # Uncheck mutually exclusive actions
            self.data["follow_mouse"] = False
            self.data["stay_in_place"] = False
            self.update_action_checks()
        self.ghost.save_settings()
        
    def on_click_through_toggled(self, checked):
        self.ghost.set_click_through(checked)
        
    def on_size_selected(self):
        action = self.sender()
        if action and action.isChecked():
            scale_val = action.data()
            self.ghost.change_scale(scale_val)

    def update_action_checks(self):
        """Forces updating action checkboxes if parameters are changed programmatically."""
        if hasattr(self, "sound_action"):
            self.sound_action.setChecked(self.data["sounds_enabled"])
        if hasattr(self, "follow_action"):
            self.follow_action.setChecked(self.data["follow_mouse"])
        if hasattr(self, "stay_action"):
            self.stay_action.setChecked(self.data["stay_in_place"])
        if hasattr(self, "sleep_action"):
            self.sleep_action.setChecked(self.data["sleep_mode"])
        if hasattr(self, "click_through_action"):
            self.click_through_action.setChecked(self.data["click_through"])
        
        form_act = self.form_actions.get(self.data["form"])
        if form_act:
            form_act.setChecked(True)
            
        behav_act = self.behavior_actions.get(self.data["behavior_mode"])
        if behav_act:
            behav_act.setChecked(True)

        for label, action in self.size_actions.items():
            scale_val = action.data()
            if abs(self.data["scale_factor"] - scale_val) < 0.01:
                action.setChecked(True)

        if hasattr(self, "chat_action"):
            pet_name = self.data["form"].replace("_", " ").title()
            self.chat_action.setText(f"Converse with {pet_name}")

    def on_chat_triggered(self):
        self.ghost.open_chat_dialog()

