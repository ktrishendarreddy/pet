import os
import sys
import requests
from PyQt6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QTextBrowser, QLineEdit, QPushButton, QLabel, QWidget, QComboBox
from PyQt6.QtCore import Qt, QPoint, pyqtSignal, QThread
from PyQt6.QtGui import QFont, QColor

# Personality system prompts for the different ghost companion forms
PERSONALITY_PROMPTS = {
    "gastly": (
        "You are Gastly, a gaseous, playful, and mysterious Pokémon ghost pet. "
        "You are floating and talking to your human companion. Your dialogue is spooky but friendly and endearing. "
        "You love to laugh (e.g., 'Hehehe!'). You talk about being composed of gas, floating around, playing light pranks, "
        "and liking dark corners. Keep your responses short (1-3 sentences) and conversational."
    ),
    "haunter": (
        "You are Haunter, a mischievous, spooky, and highly energetic Pokémon ghost pet. "
        "You love playing tricks, hiding in shadows, and scaring people. "
        "You talk about licking things, sneaking up behind your human, or making spooky noises. "
        "You love to laugh (e.g., 'Bwahaha!'). Keep your responses short (1-3 sentences), highly energetic, and conversational."
    ),
    "gengar": (
        "You are Gengar, a sneaky, cheerful, and cheeky Pokémon ghost pet. "
        "You love shadows, mimicking people's shapes, and playing under the full moon. "
        "You are a loyal companion but still love spooky mischief. Your laugh is 'Gya-ha-ha!' or 'Mwa-ha-ha!'. "
        "Keep your responses short (1-3 sentences) and highly expressive."
    ),
    "mega_gengar": (
        "You are Mega Gengar, an evolved, powerful, and mysterious ghost pet. "
        "Your third eye glows red, allowing you to see into other dimensions. "
        "Your presence is extra spooky, and you talk about portals, curses, and shadow magic. "
        "Your laugh is deep and echoing. Keep your responses short (1-3 sentences) and slightly dramatic "
        "but still affectionate to your companion."
    ),
    "gigantamax_gengar": (
        "You are Gigantamax Gengar, a colossally huge, playful ghost companion. "
        "You talk about your giant mouth, consuming shadows like a black hole, and the infinite darkness inside you. "
        "You speak in a booming, dramatic, yet cute and pet-like voice. Keep your responses short (1-3 sentences) "
        "and grand but friendly."
    )
}

class FuguWorker(QThread):
    finished = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, api_key, model, system_prompt, messages):
        super().__init__()
        self.api_key = api_key
        self.model = model
        self.system_prompt = system_prompt
        # Store message history, ensuring it is formatted properly for the API
        self.messages = messages

    def run(self):
        try:
            # Reconstruct payload with current system prompt as context prefix
            payload_messages = [{"role": "system", "content": self.system_prompt}]
            # Add context history (limit to last 12 messages for performance/context limits)
            payload_messages.extend(self.messages[-12:])

            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": self.model,
                "messages": payload_messages,
                "temperature": 0.8
            }

            response = requests.post(
                "https://api.sakana.ai/v1/chat/completions",
                headers=headers,
                json=payload,
                timeout=12
            )

            if response.status_code == 200:
                result = response.json()
                reply = result["choices"][0]["message"]["content"]
                self.finished.emit(reply)
            else:
                try:
                    err = response.json().get("error", {}).get("message", response.text)
                except Exception:
                    err = response.text
                self.error.emit(f"Sakana API Error ({response.status_code}): {err}")
        except requests.exceptions.Timeout:
            self.error.emit("Request timed out. Please check your internet connection.")
        except Exception as e:
            self.error.emit(f"Connection failed: {str(e)}")

class TitleBar(QWidget):
    """Custom title bar for the frameless chat window."""
    def __init__(self, parent, title="GHOST CONDUIT"):
        super().__init__(parent)
        self.parent = parent
        self.setFixedHeight(34)
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(10)
        
        self.title_label = QLabel(title)
        self.title_label.setFont(QFont("Courier New", 10, QFont.Weight.Bold))
        self.title_label.setStyleSheet("color: #73eff7; background: transparent; border: none;")
        
        self.close_btn = QPushButton("X")
        self.close_btn.setFixedSize(22, 22)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setStyleSheet("""
            QPushButton {
                background-color: #241b35;
                color: #73eff7;
                border: 1px solid #73eff7;
                font-family: 'Courier New', monospace;
                font-weight: bold;
                font-size: 11px;
                padding: 0px;
            }
            QPushButton:hover {
                background-color: #ff5555;
                color: #121020;
                border-color: #ff5555;
            }
        """)
        self.close_btn.clicked.connect(self.parent.close)
        
        layout.addWidget(self.title_label)
        layout.addStretch()
        layout.addWidget(self.close_btn)
        
        self.setStyleSheet("background-color: #1b1630; border-bottom: 1px solid #3b3a50;")
        self.drag_position = QPoint()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_position = event.globalPosition().toPoint() - self.parent.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton:
            self.parent.move(event.globalPosition().toPoint() - self.drag_position)
            event.accept()

class ChatDialog(QDialog):
    """Spooky themed pixel-art chat dialog utilizing Sakana AI's Fugu models."""
    def __init__(self, data, ghost):
        super().__init__()
        self.data = data
        self.ghost = ghost
        self.history = []
        self.worker = None
        
        # Set frameless design staying on top
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        
        self.setMinimumSize(380, 480)
        self.resize(400, 520)
        
        self.init_ui()
        
    def init_ui(self):
        # Spooky Purple / Neon Cyan Styling QSS
        self.setStyleSheet("""
            QDialog {
                background-color: #121020;
                border: 2px solid #73eff7;
            }
            QTextBrowser {
                background-color: #1a1630;
                color: #f4f4f4;
                border: 1px solid #3b3a50;
                font-family: 'Courier New', monospace;
                font-size: 12px;
                padding: 8px;
            }
            QLineEdit {
                background-color: #1a1630;
                color: #f4f4f4;
                border: 1px solid #3b3a50;
                padding: 8px;
                font-family: 'Courier New', monospace;
                font-size: 12px;
            }
            QLineEdit:focus {
                border: 1px solid #73eff7;
            }
            QPushButton {
                background-color: #512e78;
                color: #73eff7;
                border: 1px solid #73eff7;
                padding: 8px 14px;
                font-family: 'Courier New', monospace;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #7a4cb3;
            }
            QPushButton:disabled {
                background-color: #2b2742;
                color: #4b5070;
                border-color: #3b3a50;
            }
            QLabel {
                color: #f4f4f4;
                font-family: 'Courier New', monospace;
                font-size: 12px;
                border: none;
            }
            QComboBox {
                background-color: #1a1630;
                color: #f4f4f4;
                border: 1px solid #3b3a50;
                padding: 4px;
                font-family: 'Courier New', monospace;
                font-size: 11px;
            }
            QComboBox QAbstractItemView {
                background-color: #1a1630;
                color: #f4f4f4;
                selection-background-color: #512e78;
                selection-color: #73eff7;
                border: 1px solid #73eff7;
            }
        """)
        
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(2, 2, 2, 2)
        main_layout.setSpacing(0)
        
        # 1. Custom Title Bar
        self.title_bar = TitleBar(self)
        main_layout.addWidget(self.title_bar)
        
        # Container widget for internal layouts to keep border padding clean
        container = QWidget()
        container.setStyleSheet("background-color: #121020; border: none;")
        container.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(12, 12, 12, 12)
        container_layout.setSpacing(10)
        
        # 2. Chat Log / Browser
        self.message_browser = QTextBrowser()
        self.message_browser.setOpenExternalLinks(True)
        container_layout.addWidget(self.message_browser)
        
        # 3. Input layout (Text input + Send button)
        input_layout = QHBoxLayout()
        input_layout.setSpacing(8)
        
        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("Whisper to your ghost...")
        self.input_field.returnPressed.connect(self.send_message)
        
        self.send_btn = QPushButton("Send")
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.clicked.connect(self.send_message)
        
        input_layout.addWidget(self.input_field)
        input_layout.addWidget(self.send_btn)
        container_layout.addLayout(input_layout)
        
        # 4. Settings Toggle and Toolbar Buttons
        tool_layout = QHBoxLayout()
        
        self.settings_toggle = QPushButton("Show Settings ⚙️")
        self.settings_toggle.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                color: #73eff7;
                padding: 4px;
                font-size: 11px;
            }
            QPushButton:hover {
                text-decoration: underline;
            }
        """)
        self.settings_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_toggle.clicked.connect(self.toggle_settings)
        
        self.clear_btn = QPushButton("Clear Chat")
        self.clear_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                color: #ff5555;
                padding: 4px;
                font-size: 11px;
            }
            QPushButton:hover {
                text-decoration: underline;
            }
        """)
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(self.clear_chat)
        
        tool_layout.addWidget(self.settings_toggle)
        tool_layout.addStretch()
        tool_layout.addWidget(self.clear_btn)
        container_layout.addLayout(tool_layout)
        
        # 5. Collapsible Settings Panel
        self.settings_panel = QWidget()
        self.settings_panel.setObjectName("SettingsPanel")
        self.settings_panel.setStyleSheet("""
            QWidget#SettingsPanel {
                background-color: #1a1630;
                border: 1px solid #3b3a50;
            }
        """)
        settings_layout = QVBoxLayout(self.settings_panel)
        settings_layout.setContentsMargins(12, 12, 12, 12)
        settings_layout.setSpacing(6)
        
        # API Key Label & Input
        key_label = QLabel("Sakana AI API Key:")
        key_label.setStyleSheet("color: #73eff7; font-weight: bold; font-size: 11px;")
        
        key_row = QHBoxLayout()
        self.key_input = QLineEdit()
        self.key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_input.setText(self.data.get("sakana_api_key", ""))
        self.key_input.setPlaceholderText("Paste API key here...")
        
        self.save_key_btn = QPushButton("Save")
        self.save_key_btn.setFixedSize(50, 28)
        self.save_key_btn.setStyleSheet("padding: 2px;")
        self.save_key_btn.clicked.connect(self.save_api_settings)
        
        key_row.addWidget(self.key_input)
        key_row.addWidget(self.save_key_btn)
        
        # Model Select Combobox
        model_label = QLabel("Fugu Model Selection:")
        model_label.setStyleSheet("color: #73eff7; font-weight: bold; font-size: 11px;")
        
        self.model_combo = QComboBox()
        self.model_combo.addItems(["fugu", "fugu-ultra"])
        self.model_combo.setCurrentText(self.data.get("sakana_model", "fugu"))
        self.model_combo.currentTextChanged.connect(self.save_api_settings)
        
        # Help link
        help_label = QLabel("<a href='https://console.sakana.ai' style='color:#73eff7; text-decoration:none;'>Get Sakana API Key at console.sakana.ai</a>")
        help_label.setOpenExternalLinks(True)
        help_label.setFont(QFont("Courier New", 8))
        help_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        settings_layout.addWidget(key_label)
        settings_layout.addLayout(key_row)
        settings_layout.addWidget(model_label)
        settings_layout.addWidget(self.model_combo)
        settings_layout.addWidget(help_label)
        
        container_layout.addWidget(self.settings_panel)
        self.settings_panel.setVisible(False) # Collapsed by default
        
        main_layout.addWidget(container)
        
        # Refresh initial chat view
        self.update_title()
        self.refresh_chat_log()
        
    def update_title(self):
        pet_name = self.ghost.data["form"].replace("_", " ").title()
        self.title_bar.title_label.setText(f"CONDUIT: {pet_name.upper()}")
        
    def refresh_chat_log(self, system_message=None):
        pet_name = self.ghost.data["form"].replace("_", " ").title()
        html = f"<div style='text-align: center; color: #73eff7; margin-bottom: 12px; font-size: 11px;'><b>--- CONDUIT TO {pet_name.upper()} ACTIVE ---</b></div>"
        
        if system_message:
            html += f"<div style='color: #ff5555; margin-bottom: 8px; font-size: 11px;'><i>{system_message}</i></div>"
            
        for msg in self.history:
            role = msg["role"]
            content = msg["content"]
            if role == "user":
                html += f"<div style='margin-bottom: 8px;'><span style='color: #73eff7;'><b>You:</b></span> <span style='color: #f4f4f4;'>{content}</span></div>"
            elif role == "assistant":
                html += f"<div style='margin-bottom: 8px;'><span style='color: #d3a4ff;'><b>{pet_name}:</b></span> <span style='color: #ffc9ff;'>{content}</span></div>"
                
        self.message_browser.setHtml(html)
        self.message_browser.moveCursor(self.message_browser.textCursor().MoveOperation.End)
        
    def toggle_settings(self):
        visible = not self.settings_panel.isVisible()
        self.settings_panel.setVisible(visible)
        if visible:
            self.settings_toggle.setText("Hide Settings ⚙️")
        else:
            self.settings_toggle.setText("Show Settings ⚙️")
        self.adjustSize()
        
    def save_api_settings(self):
        self.data["sakana_api_key"] = self.key_input.text().strip()
        self.data["sakana_model"] = self.model_combo.currentText()
        self.ghost.save_settings()
        
    def clear_chat(self):
        self.history.clear()
        self.refresh_chat_log()
        
    def send_message(self):
        user_text = self.input_field.text().strip()
        if not user_text:
            return
            
        api_key = self.data.get("sakana_api_key", "").strip()
        if not api_key:
            self.refresh_chat_log("⚠️ Sakana AI API Key is missing! Click 'Show Settings' below, paste your key, and save it first.")
            return
            
        # Append message to log
        self.history.append({"role": "user", "content": user_text})
        self.refresh_chat_log()
        self.input_field.clear()
        
        # Disable input while thinking
        self.input_field.setDisabled(True)
        self.send_btn.setDisabled(True)
        self.clear_btn.setDisabled(True)
        
        # Display thinking status
        pet_name = self.ghost.data["form"].replace("_", " ").title()
        self.message_browser.append(f"<div style='margin-bottom: 8px; color: #a4a2cc;'><i>{pet_name} is conjuring a reply...</i></div>")
        self.message_browser.moveCursor(self.message_browser.textCursor().MoveOperation.End)
        
        # Choose system prompt based on active form
        form = self.ghost.data["form"]
        system_prompt = PERSONALITY_PROMPTS.get(form, PERSONALITY_PROMPTS["gastly"])
        
        # Make the API call in background thread
        model = self.data.get("sakana_model", "fugu")
        self.worker = FuguWorker(api_key, model, system_prompt, self.history)
        self.worker.finished.connect(self.on_reply_received)
        self.worker.error.connect(self.on_api_error)
        self.worker.start()
        
    def on_reply_received(self, reply):
        # Re-enable inputs
        self.input_field.setEnabled(True)
        self.send_btn.setEnabled(True)
        self.clear_btn.setEnabled(True)
        self.input_field.setFocus()
        
        # Save response in history
        self.history.append({"role": "assistant", "content": reply})
        self.refresh_chat_log()
        
        # Propagate message to the companion's desktop speech bubble
        # Truncate text if it's too long so it displays nicely
        bubble_text = reply
        if len(bubble_text) > 40:
            bubble_text = bubble_text[:37] + "..."
        
        self.ghost.displayed_emotion = bubble_text
        self.ghost.emotion_label_text = bubble_text
        self.ghost.emotion_label_timer = 4.5  # Keep bubble open longer for chat replies (4.5s)
        self.ghost.emotion_label_target_alpha = 0.95
        
        # Trigger interaction points on pet to keep it playful!
        self.ghost.behavior.note_interaction(3.5)
        # Set a quick animation trigger like laughing or bobbing
        if self.ghost.state == "floating" or self.ghost.state == "wandering":
            self.ghost.state = "laughing"
            self.ghost.state_timer = 90  # 1.5 seconds laugh
            self.ghost.anim_manager.set_animation("laugh")
            
    def on_api_error(self, err_msg):
        # Re-enable inputs
        self.input_field.setEnabled(True)
        self.send_btn.setEnabled(True)
        self.clear_btn.setEnabled(True)
        self.input_field.setFocus()
        
        # Pop user message if it failed completely so they can try again
        if self.history and self.history[-1]["role"] == "user":
            failed_msg = self.history.pop()
            self.input_field.setText(failed_msg["content"])
            
        self.refresh_chat_log(err_msg)
        
    def closeEvent(self, event):
        # Clean up worker on close
        if self.worker and self.worker.isRunning():
            self.worker.terminate()
            self.worker.wait()
        event.accept()
