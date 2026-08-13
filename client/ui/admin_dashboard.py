"""Professional, proportioned BonTie admin dashboard."""
from PySide6.QtCore import Qt
from pathlib import Path
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QFrame, QHBoxLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QTabWidget, QVBoxLayout, QWidget
from client.controllers.chat_controller import ChatController
from client.ui.brand import BrandMark
from client.ui.theme import COLOR_ACCENT, COLOR_BORDER, COLOR_PANEL_ALT, COLOR_PANEL_RAISED, COLOR_TEXT_DIM, add_shadow


class AdminDashboard(QWidget):
    def __init__(self, controller: ChatController):
        super().__init__()
        self.controller = controller
        self.setWindowIcon(QIcon(str(Path(__file__).resolve().parents[2] / "assets" / "bontie_logo.svg")))
        self.setWindowTitle("BonTie — Admin Dashboard")
        self.setMinimumSize(780, 560)
        self.resize(980, 680)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 20)
        root.setSpacing(12)

        header = QFrame()
        header.setObjectName("DashHeader")
        header.setStyleSheet(f"#DashHeader {{ background:{COLOR_PANEL_ALT}; border:1px solid {COLOR_BORDER}; border-radius:16px; }}")
        add_shadow(header, blur=24, y=6, opacity=.22)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(14, 12, 14, 12)
        mark = BrandMark(48)
        hl.addWidget(mark)
        title_col = QVBoxLayout(); title_col.setSpacing(2)
        title = QLabel("Admin Dashboard"); title.setObjectName("Title")
        sub = QLabel("Manage users, rooms, bans and moderation activity")
        sub.setStyleSheet(f"color:{COLOR_TEXT_DIM}; font-size:11px;")
        title_col.addWidget(title); title_col.addWidget(sub); hl.addLayout(title_col, 1)
        live = QLabel("●  LIVE")
        live.setStyleSheet(f"color:{COLOR_ACCENT}; background:#183B39; border:1px solid #3E6D67; border-radius:10px; padding:7px 10px; font-size:10px; font-weight:800;")
        hl.addWidget(live)
        refresh = QPushButton("↻  Refresh"); refresh.setObjectName("Secondary"); refresh.setFixedHeight(38); refresh.clicked.connect(self.refresh); hl.addWidget(refresh)
        root.addWidget(header)

        self.stats_label = QLabel("Loading dashboard data…")
        self.stats_label.setStyleSheet(f"background:{COLOR_PANEL_RAISED}; border:1px solid {COLOR_BORDER}; border-radius:12px; padding:11px 14px; color:{COLOR_TEXT_DIM}; font-size:11px; font-weight:650;")
        root.addWidget(self.stats_label)

        self.tabs = QTabWidget()
        add_shadow(self.tabs, blur=22, y=6, opacity=.20)
        root.addWidget(self.tabs, 1)

        self.users_list = self._make_list(); self.rooms_list = self._make_list(); self.bans_list = self._make_list(); self.log_list = self._make_list()
        self._add_users_tab(); self._add_rooms_tab(); self._add_bans_tab(); self._add_logs_tab()

        for widget in (self.users_list, self.rooms_list, self.bans_list, self.log_list):
            widget.setStyleSheet(
                f"QListWidget {{ background:{COLOR_PANEL_ALT}; border:1px solid {COLOR_BORDER}; border-radius:12px; padding:7px; }}"
                f"QListWidget::item {{ padding:10px; border-radius:8px; margin:2px 0; }}"
                f"QListWidget::item:selected {{ background:#183B39; border:1px solid #3E6D67; }}"
                f"QListWidget::item:hover {{ background:{COLOR_PANEL_RAISED}; }}"
            )
        controller.user_list_updated.connect(self._on_user_list)
        controller.room_list_updated.connect(self._on_room_list)
        controller.admin_response.connect(self._on_admin_response)

    def _make_list(self):
        return QListWidget()

    def _add_users_tab(self):
        tab = QWidget(); layout = QVBoxLayout(tab); layout.setContentsMargins(10,10,10,10); layout.setSpacing(10); layout.addWidget(self.users_list, 1)
        row = QHBoxLayout(); kick=QPushButton("Kick Selected"); kick.setObjectName("Secondary"); kick.setFixedHeight(40); kick.clicked.connect(self._kick_selected); ban=QPushButton("Ban Selected"); ban.setObjectName("Danger"); ban.setFixedHeight(40); ban.clicked.connect(self._ban_selected); row.addWidget(kick,1); row.addWidget(ban,1); layout.addLayout(row); self.tabs.addTab(tab,"Connected Users")

    def _add_rooms_tab(self):
        tab=QWidget(); l=QVBoxLayout(tab); l.setContentsMargins(10,10,10,10); l.addWidget(self.rooms_list); self.tabs.addTab(tab,"Rooms")
    def _add_bans_tab(self):
        tab=QWidget(); l=QVBoxLayout(tab); l.setContentsMargins(10,10,10,10); l.setSpacing(10); l.addWidget(self.bans_list,1); b=QPushButton("Unban Username…"); b.setObjectName("Secondary"); b.setFixedHeight(40); b.clicked.connect(self._unban_prompt); l.addWidget(b); self.tabs.addTab(tab,"Bans")
    def _add_logs_tab(self):
        tab=QWidget(); l=QVBoxLayout(tab); l.setContentsMargins(10,10,10,10); l.addWidget(self.log_list); self.tabs.addTab(tab,"Moderation Log")

    def showEvent(self,event):
        super().showEvent(event); self.refresh()

    def refresh(self):
        self.stats_label.setText("Refreshing dashboard data…")
        self.controller.request_admin_dashboard()

    def _empty(self, listing, text):
        listing.clear(); item=QListWidgetItem(text); item.setFlags(Qt.NoItemFlags); listing.addItem(item)

    def _on_user_list(self, users):
        self.users_list.clear()
        if not users: self._empty(self.users_list,"No users are currently connected."); return
        for user in sorted(users,key=str.lower): self.users_list.addItem(user)

    def _fill_bans(self,bans):
        self.bans_list.clear()
        if not bans: self._empty(self.bans_list,"No banned users."); return
        for ban in bans: self.bans_list.addItem(f"{ban.get('username','Unknown')}   •   by {ban.get('banned_by','Unknown')}   •   {ban.get('reason') or 'No reason provided'}")

    def _fill_logs(self,logs):
        self.log_list.clear()
        if not logs: self._empty(self.log_list,"No moderation actions have been recorded yet."); return
        for entry in logs: self.log_list.addItem(f"{entry.get('action','UNKNOWN')}   •   {entry.get('actor','Unknown')} → {entry.get('target','Unknown')}   •   {entry.get('reason') or 'No reason provided'}")

    def _on_room_list(self, rooms):
        self.rooms_list.clear()
        if not rooms: self._empty(self.rooms_list,"No rooms have been created yet."); return
        for room in rooms: self.rooms_list.addItem(f"# {room.get('room_name','Unknown')}   •   created by {room.get('created_by','Unknown')}")

    def _on_admin_response(self, packet):
        if packet.get("action") == "dashboard_snapshot":
            if packet.get("success"):
                users=packet.get("users",[]); rooms=packet.get("rooms",[]); bans=packet.get("bans",[]); logs=packet.get("logs",[]); stats=packet.get("stats",{})
                self._on_user_list(users); self._on_room_list(rooms); self._fill_bans(bans); self._fill_logs(logs)
                self.stats_label.setText(f"Connected  {stats.get('connected_users',len(users))}   •   Accounts  {stats.get('total_users',0)}   •   Rooms  {stats.get('active_rooms',len(rooms))}   •   Messages  {stats.get('total_messages',0)}   •   Banned  {stats.get('banned_users',len(bans))}")
            elif packet.get("message"):
                self.stats_label.setText("Could not load dashboard data."); QMessageBox.warning(self,"Admin dashboard",packet["message"])
        elif not packet.get("success") and packet.get("message"):
            QMessageBox.warning(self,"Admin action failed",packet["message"])

    def _selected_username(self):
        item=self.users_list.currentItem()
        if not item or not (item.flags() & Qt.ItemIsSelectable): return None
        return item.text()
    def _kick_selected(self):
        username=self._selected_username()
        if not username: QMessageBox.information(self,"Kick user","Select a connected user first."); return
        reason,ok=QInputDialog.getText(self,"Kick user","Reason (optional):")
        if ok: self.controller.kick_user(username,reason.strip())
    def _ban_selected(self):
        username=self._selected_username()
        if not username: QMessageBox.information(self,"Ban user","Select a connected user first."); return
        if QMessageBox.question(self,"Confirm ban",f"Ban '{username}'?",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        reason,ok=QInputDialog.getText(self,"Ban user","Reason (optional):")
        if ok:self.controller.ban_user(username,reason.strip())
    def _unban_prompt(self):
        username,ok=QInputDialog.getText(self,"Unban user","Username:")
        if ok and username.strip():self.controller.unban_user(username.strip())
