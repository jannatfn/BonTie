"""Soft, polished BonTie login and registration window."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget

from client.controllers.chat_controller import ChatController
from client.ui.brand import BrandLockup, BrandMark
from client.ui.theme import COLOR_ACCENT, COLOR_TEXT_DIM, COLOR_PANEL_ALT, COLOR_BORDER, COLOR_PANEL_RAISED, add_shadow
from shared.config import APP_NAME, APP_TAGLINE, HOST, PORT


class LoginWindow(QWidget):
    def __init__(self, controller: ChatController, on_success):
        super().__init__()
        self.controller = controller
        self.on_success = on_success
        self._connected = False
        logo = Path(__file__).resolve().parents[2] / "assets" / "bontie_logo.svg"
        self.setWindowIcon(QIcon(str(logo)))
        self.setWindowTitle(f"{APP_NAME} - {APP_TAGLINE}")
        self.setMinimumSize(900, 620)
        self.resize(1100, 720)
        controller.login_result.connect(self._on_login_result)
        controller.register_result.connect(self._on_register_result)
        controller.disconnected.connect(self._on_disconnected)
        self._build_ui()

    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(40, 36, 40, 36)
        root.setSpacing(24)

        brand_panel = QFrame()
        brand_panel.setObjectName("LoginBrand")
        brand_panel.setMinimumWidth(360)
        brand_panel.setStyleSheet("#LoginBrand { background:#10222B; border:1px solid #29414B; border-radius:22px; }")
        add_shadow(brand_panel, blur=30, y=8, opacity=.18)
        bl = QVBoxLayout(brand_panel)
        bl.setContentsMargins(28, 28, 28, 28)
        bl.setSpacing(12)
        bl.addWidget(BrandLockup())
        bl.addStretch(1)
        mark = BrandMark(130)
        bl.addWidget(mark, alignment=Qt.AlignCenter)
        hero = QLabel("Connect with confidence.")
        hero.setWordWrap(True)
        hero.setStyleSheet("font-size:25px; font-weight:800; color:#E9F0EF;")
        bl.addWidget(hero)
        sub = QLabel("Private conversations, friendly rooms and simple moderation in one calm desktop workspace.")
        sub.setWordWrap(True)
        sub.setStyleSheet(f"color:{COLOR_TEXT_DIM}; font-size:12px;")
        bl.addWidget(sub)
        pill = QLabel("Connected • Private • Approachable")
        pill.setStyleSheet(f"color:{COLOR_ACCENT}; background:#183B39; border:1px solid #3E6D67; border-radius:10px; padding:8px 10px; font-size:10px; font-weight:700;")
        bl.addWidget(pill)
        root.addWidget(brand_panel, 5)

        card = QFrame()
        card.setObjectName("Card")
        add_shadow(card, blur=34, y=10, opacity=.20)
        form = QVBoxLayout(card)
        form.setContentsMargins(32, 30, 32, 30)
        form.setSpacing(11)

        heading = QLabel("Welcome to BonTie")
        heading.setObjectName("Title")
        form.addWidget(heading)
        subtitle = QLabel("Sign in or create your account to continue.")
        subtitle.setStyleSheet(f"color:{COLOR_TEXT_DIM}; font-size:12px;")
        form.addWidget(subtitle)
        form.addSpacing(8)

        section = QLabel("SERVER")
        section.setObjectName("SectionHeader")
        form.addWidget(section)
        server_row = QHBoxLayout(); server_row.setSpacing(8)
        self.host_input = QLineEdit(HOST); self.host_input.setMinimumHeight(42)
        self.port_input = QSpinBox(); self.port_input.setRange(1,65535); self.port_input.setValue(PORT); self.port_input.setMinimumHeight(42); self.port_input.setFixedWidth(100)
        server_row.addWidget(self.host_input, 1); server_row.addWidget(self.port_input)
        form.addLayout(server_row)

        account = QLabel("ACCOUNT")
        account.setObjectName("SectionHeader")
        form.addWidget(account)
        self.username_input = QLineEdit(); self.username_input.setPlaceholderText("Username"); self.username_input.setMinimumHeight(44)
        self.password_input = QLineEdit(); self.password_input.setPlaceholderText("Password"); self.password_input.setEchoMode(QLineEdit.Password); self.password_input.setMinimumHeight(44); self.password_input.returnPressed.connect(self._handle_login)
        form.addWidget(self.username_input); form.addWidget(self.password_input)

        self.status_label = QLabel("")
        self.status_label.setMinimumHeight(28); self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(f"color:{COLOR_TEXT_DIM}; font-size:11px;")
        form.addWidget(self.status_label)

        buttons = QHBoxLayout(); buttons.setSpacing(10)
        self.login_btn = QPushButton("Log In"); self.login_btn.setMinimumHeight(44); self.login_btn.clicked.connect(self._handle_login)
        self.register_btn = QPushButton("Create Account"); self.register_btn.setObjectName("Secondary"); self.register_btn.setMinimumHeight(44); self.register_btn.clicked.connect(self._handle_register)
        buttons.addWidget(self.login_btn,1); buttons.addWidget(self.register_btn,1); form.addLayout(buttons)
        form.addStretch(1)
        note = QLabel("Your credentials are sent only to the BonTie server you specify.")
        note.setWordWrap(True); note.setAlignment(Qt.AlignCenter); note.setStyleSheet(f"color:{COLOR_TEXT_DIM}; font-size:10px;")
        form.addWidget(note)
        root.addWidget(card, 6)

    def _ensure_connected(self):
        if self._connected:
            return True
        try:
            self.controller.connect_to_server(self.host_input.text().strip(), self.port_input.value())
            self._connected = True
            return True
        except OSError as exc:
            QMessageBox.critical(self, "Connection failed", f"Could not reach the BonTie server:\n{exc}")
            return False

    def _handle_login(self):
        if not self._ensure_connected(): return
        username = self.username_input.text().strip(); password = self.password_input.text()
        if not username or not password:
            self.status_label.setText("Enter both username and password."); return
        self.status_label.setText("Signing you in..."); self.login_btn.setEnabled(False); self.register_btn.setEnabled(False)
        self.controller.login(username, password)

    def _handle_register(self):
        if not self._ensure_connected(): return
        username = self.username_input.text().strip(); password = self.password_input.text()
        if not username or not password:
            self.status_label.setText("Enter both username and password."); return
        self.status_label.setText("Creating your account..."); self.login_btn.setEnabled(False); self.register_btn.setEnabled(False)
        self.controller.register(username, password)

    def _restore_buttons(self):
        self.login_btn.setEnabled(True); self.register_btn.setEnabled(True)

    def _on_login_result(self, success, username, message):
        self._restore_buttons()
        if success:
            self.status_label.clear(); self.on_success(username)
        else:
            self.status_label.setText(message or "Login failed.")

    def _on_register_result(self, success, message):
        self._restore_buttons()
        if success:
            self.status_label.setText("Account created. You can log in now."); self.password_input.clear(); self.username_input.setFocus()
        else:
            self.status_label.setText(message or "Registration failed.")

    def _on_disconnected(self, reason):
        self._connected = False; self._restore_buttons(); self.status_label.setText(reason)

    def reset(self):
        """Prepare the login screen to be shown again after a logout.

        The previous session's socket was already closed by
        ChatController.logout(), so _connected must be cleared or the next
        login attempt would skip reconnecting and silently fail.
        """
        self._connected = False
        self.password_input.clear()
        self.status_label.clear()
        self._restore_buttons()
