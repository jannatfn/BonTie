#!/usr/bin/env python3
"""
main_client.py

Entry point for the BonTie PySide6 desktop client.

Usage:
    python main_client.py

Run one instance per user for multi-client testing. Each instance
connects independently to the server started via main_server.py.
"""

import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from client.controllers.chat_controller import ChatController
from client.ui.login_window import LoginWindow
from client.ui.main_window import MainWindow
from client.ui.theme import QSS


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    logo_path = Path(__file__).resolve().parent / "assets" / "bontie_logo.svg"
    app.setWindowIcon(QIcon(str(logo_path)))

    controller = ChatController()
    main_window_holder = {"window": None}

    def on_login_success(username: str):
        login_window.hide()
        window = MainWindow(controller)
        window.set_logged_in(controller.username, controller.role)
        window.logged_out.connect(on_logout)
        # Open maximized so the chat workspace fills the available screen
        # space rather than a fixed-size box, and to avoid ambiguity when
        # comparing it against another BonTie window opened for a second
        # test account.
        window.showMaximized()
        main_window_holder["window"] = window

    def on_logout():
        # Bring the login screen back up before the chat window finishes
        # closing, so the app never momentarily has zero visible windows
        # (which would otherwise quit the whole application instead of
        # returning to the login screen).
        login_window.reset()
        login_window.show()
        login_window.raise_()
        login_window.activateWindow()
        main_window_holder["window"] = None

    login_window = LoginWindow(controller, on_login_success)
    login_window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
