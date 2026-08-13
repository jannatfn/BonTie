"""BonTie main chat window: responsive, soft-aesthetic and room-approval aware."""
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QEvent, Signal
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QMenu, QScrollArea, QSplitter, QTextEdit,
    QVBoxLayout, QWidget, QSizePolicy
)

from client.controllers.chat_controller import ChatController
from client.ui.admin_dashboard import AdminDashboard
from client.ui.brand import BrandLockup
from client.ui.theme import (
    COLOR_ACCENT, COLOR_TEXT_DIM, COLOR_TEXT, COLOR_PANEL_ALT,
    COLOR_PANEL_RAISED, COLOR_BORDER, COLOR_DANGER, COLOR_DANGER_TEXT, add_shadow,
)
from client.ui.widgets import BubbleRow, MessageBubble, ContactItemWidget, ProfileHead, DateDivider
from shared.config import APP_NAME, ROLE_ADMIN


class ConversationStore:
    def __init__(self):
        self.conversations = {}
        self.bubbles = {}

    def add(self, key, message):
        self.conversations.setdefault(key, []).append(message)

    def get(self, key):
        return self.conversations.get(key, [])


class MainWindow(QWidget):
    logged_out = Signal()

    def __init__(self, controller: ChatController):
        super().__init__()
        self.controller = controller
        self.store = ConversationStore()
        self.online_users = set()
        self.known_contacts = set()
        self.rooms = []
        self.loaded_rooms = set()
        self.current_chat_key = None
        self.current_chat_is_room = False
        self.current_chat_is_public = False
        self.pending_reply_to = None
        self.unread_counts = {}
        self.message_rows = []
        self._last_rendered_date = None
        self.notifications_enabled = True
        self._current_tab = "chats"
        self._sidebar_last_width = 300
        self._composer_compact = False

        logo = Path(__file__).resolve().parents[2] / "assets" / "bontie_logo.svg"
        self.setWindowIcon(QIcon(str(logo)))
        self.setWindowTitle(APP_NAME)
        # Low enough to comfortably snap this window to one half of a
        # 1366px-wide laptop display (~683px) alongside a terminal in the
        # other half, while the splitter/compact-mode logic below keeps
        # everything usable rather than just clipped at that width.
        self.setMinimumSize(640, 480)
        self.resize(1440, 860)
        self._build_ui()
        self._connect_signals()
        QShortcut(QKeySequence("Ctrl+B"), self, activated=self._toggle_sidebar)

    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # A splitter (not a plain HBox) so the sidebar/chat split is
        # user-resizable and can be dragged closed - the key move for
        # working comfortably in a half-screen/split-terminal window.
        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setHandleWidth(6)
        self.splitter.setChildrenCollapsible(True)
        self.splitter.setStyleSheet(
            f"QSplitter::handle {{ background:{COLOR_BORDER}; }}"
            f"QSplitter::handle:hover {{ background:{COLOR_ACCENT}; }}"
        )
        root.addWidget(self.splitter, 1)

        # ---------------- Sidebar ----------------
        sidebar = QFrame()
        sidebar.setObjectName("SidePanel")
        sidebar.setMinimumWidth(0)
        sidebar.setMaximumWidth(380)
        sidebar.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        sl = QVBoxLayout(sidebar)
        sl.setContentsMargins(16, 16, 16, 16)
        sl.setSpacing(10)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(2, 2, 2, 2)
        brand_row.addWidget(BrandLockup(compact=True))
        brand_row.addStretch(1)
        sl.addLayout(brand_row)

        self.profile_widget = QFrame()
        self.profile_widget.setObjectName("ProfileCard")
        pl = QHBoxLayout(self.profile_widget)
        pl.setContentsMargins(10, 8, 10, 8)
        pl.setSpacing(9)
        self.profile_head = ProfileHead("?", 42)
        pl.addWidget(self.profile_head)
        profile_col = QVBoxLayout()
        profile_col.setSpacing(2)
        self.profile_label = QLabel("Not signed in")
        self.profile_label.setStyleSheet("font-size:12px; font-weight:750; background:transparent;")
        self.connection_label = QLabel("Connecting...")
        self.connection_label.setStyleSheet(f"font-size:10px; color:{COLOR_TEXT_DIM}; background:transparent;")
        profile_col.addWidget(self.profile_label)
        profile_col.addWidget(self.connection_label)
        pl.addLayout(profile_col, 1)
        self.profile_btn = QPushButton("\u2699")
        self.profile_btn.setObjectName("IconButton")
        # Fixed square button sized for a single glyph - no padded text label
        # to clip, so there's nothing left to overflow the rounded border.
        self.profile_btn.setFixedSize(40, 40)
        self.profile_btn.setToolTip("Profile settings")
        self.profile_btn.clicked.connect(self._show_profile)
        pl.addWidget(self.profile_btn)
        sl.addWidget(self.profile_widget)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search people or rooms...")
        self.search_input.setMinimumHeight(42)
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._filter_conversation_list)
        sl.addWidget(self.search_input)

        tabs = QHBoxLayout()
        tabs.setSpacing(8)
        self.tab_chats_btn = QPushButton("Chats")
        self.tab_rooms_btn = QPushButton("Rooms")
        for button in (self.tab_chats_btn, self.tab_rooms_btn):
            button.setObjectName("Secondary")
            button.setCheckable(True)
            button.setMinimumHeight(40)
        self.tab_chats_btn.setChecked(True)
        self.tab_chats_btn.clicked.connect(lambda: self._switch_tab("chats"))
        self.tab_rooms_btn.clicked.connect(lambda: self._switch_tab("rooms"))
        tabs.addWidget(self.tab_chats_btn, 1)
        tabs.addWidget(self.tab_rooms_btn, 1)
        sl.addLayout(tabs)

        self.conversation_list = QListWidget()
        self.conversation_list.setSpacing(0)
        self.conversation_list.itemClicked.connect(self._on_conversation_selected)
        sl.addWidget(self.conversation_list, 1)

        self.new_room_btn = QPushButton("+  New Room")
        self.new_room_btn.setObjectName("Secondary")
        self.new_room_btn.setMinimumHeight(42)
        self.new_room_btn.clicked.connect(self._prompt_create_room)
        sl.addWidget(self.new_room_btn)

        self.admin_btn = QPushButton("Admin Dashboard")
        self.admin_btn.setObjectName("Secondary")
        self.admin_btn.setMinimumHeight(42)
        self.admin_btn.clicked.connect(self._open_admin_dashboard)
        self.admin_btn.hide()
        sl.addWidget(self.admin_btn)

        logout_btn = QPushButton("Log Out")
        logout_btn.setObjectName("Danger")
        logout_btn.setMinimumHeight(42)
        logout_btn.clicked.connect(self._handle_logout)
        sl.addWidget(logout_btn)
        self.sidebar = sidebar
        self.splitter.addWidget(sidebar)

        # ---------------- Main chat ----------------
        chat = QWidget()
        chat.setObjectName("ChatArea")
        cl = QVBoxLayout(chat)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)

        top = QFrame()
        top.setObjectName("TopBar")
        top.setMinimumHeight(84)
        top.setMaximumHeight(92)
        tl = QHBoxLayout(top)
        tl.setContentsMargins(18, 12, 18, 12)
        tl.setSpacing(10)

        self.sidebar_toggle_btn = QPushButton("\u2630")
        self.sidebar_toggle_btn.setObjectName("IconButton")
        self.sidebar_toggle_btn.setFixedSize(40, 40)
        self.sidebar_toggle_btn.setToolTip("Show/hide the sidebar (Ctrl+B)")
        self.sidebar_toggle_btn.clicked.connect(self._toggle_sidebar)
        tl.addWidget(self.sidebar_toggle_btn)

        self.chat_avatar = ProfileHead("P", 44)
        self.chat_avatar.setText("\U0001F310")
        self.chat_avatar.setStyleSheet(
            "QLabel { background:#425A78; color:#E8EEF5; border:1px solid #526B87; "
            "border-radius:22px; font-size:18px; font-weight:800; }"
        )
        tl.addWidget(self.chat_avatar, 0, Qt.AlignVCenter)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self.chat_title = QLabel("Select a conversation")
        self.chat_title.setObjectName("Title")
        self.chat_title.setMinimumWidth(0)
        self.chat_status = QLabel("Choose a chat or room from the sidebar")
        self.chat_status.setStyleSheet(f"color:{COLOR_TEXT_DIM}; font-size:11px; background:transparent;")
        self.chat_status.setMinimumWidth(0)
        title_col.addWidget(self.chat_title)
        title_col.addWidget(self.chat_status)
        self._chat_title_full = self.chat_title.text()
        self._chat_status_full = self.chat_status.text()
        tl.addLayout(title_col, 1)

        self.message_search = QLineEdit()
        self.message_search.setPlaceholderText("Search messages...")
        self.message_search.setMinimumWidth(140)
        self.message_search.setMinimumHeight(40)
        self.message_search.setClearButtonEnabled(True)
        self.message_search.textChanged.connect(self._filter_messages)
        tl.addWidget(self.message_search)

        self.members_btn = QPushButton("\U0001F465")
        self.members_btn.setObjectName("IconButton")
        self.members_btn.setFixedSize(40, 40)
        self.members_btn.setToolTip("Members")
        self.members_btn.clicked.connect(self._show_conversation_members)
        tl.addWidget(self.members_btn)

        self.info_btn = QPushButton("\u2139")
        self.info_btn.setObjectName("IconButton")
        self.info_btn.setFixedSize(40, 40)
        self.info_btn.setToolTip("Conversation info")
        self.info_btn.clicked.connect(self._show_conversation_info)
        tl.addWidget(self.info_btn)

        self.leave_room_btn = QPushButton("\U0001F6AA  Leave")
        self.leave_room_btn.setObjectName("Ghost")
        self.leave_room_btn.setFixedHeight(40)
        self.leave_room_btn.setMinimumWidth(88)
        self.leave_room_btn.clicked.connect(self._leave_current_room)
        self.leave_room_btn.hide()
        tl.addWidget(self.leave_room_btn)
        cl.addWidget(top)

        self.notification_banner = QLabel()
        self.notification_banner.setStyleSheet(
            f"background:{COLOR_PANEL_ALT}; color:{COLOR_ACCENT}; border-bottom:1px solid {COLOR_BORDER}; "
            "padding:7px 18px; font-size:11px; font-weight:650;"
        )
        self.notification_banner.hide()
        cl.addWidget(self.notification_banner)

        self.message_scroll = QScrollArea()
        self.message_scroll.setWidgetResizable(True)
        self.message_area = QWidget()
        self.message_area.setStyleSheet("background:transparent;")
        self.message_area_layout = QVBoxLayout(self.message_area)
        self.message_area_layout.setContentsMargins(18, 16, 18, 16)
        self.message_area_layout.setSpacing(3)
        self.message_area_layout.addStretch(1)
        self.message_scroll.setWidget(self.message_area)
        cl.addWidget(self.message_scroll, 1)

        self.typing_label = QLabel("")
        self.typing_label.setStyleSheet(f"color:{COLOR_TEXT_DIM}; padding:0 20px 2px; font-size:10px;")
        cl.addWidget(self.typing_label)

        self.reply_banner = QLabel("")
        self.reply_banner.setStyleSheet(
            f"color:{COLOR_TEXT_DIM}; background:{COLOR_PANEL_ALT}; padding:5px 10px; "
            f"border-left:2px solid {COLOR_ACCENT}; font-size:10px;"
        )
        self.reply_banner.hide()
        cl.addWidget(self.reply_banner)

        # ---------------- Composer ----------------
        composer_wrap = QHBoxLayout()
        composer_wrap.setContentsMargins(16, 10, 16, 16)
        composer_frame = QFrame()
        composer_frame.setObjectName("Composer")
        composer_frame.setStyleSheet(
            f"#Composer {{ background:{COLOR_PANEL_ALT}; border:1px solid {COLOR_BORDER}; border-radius:15px; }}"
        )
        add_shadow(composer_frame, blur=20, y=5, opacity=.16)
        cf = QHBoxLayout(composer_frame)
        cf.setContentsMargins(8, 8, 8, 8)
        cf.setSpacing(8)

        self.emoji_btn = QPushButton("\U0001F60A")
        self.emoji_btn.setObjectName("IconButton")
        self.emoji_btn.setFixedSize(46, 46)
        self.emoji_btn.setToolTip("Emoji")
        self.emoji_btn.clicked.connect(self._show_emoji_menu)
        cf.addWidget(self.emoji_btn)

        self.attach_btn = QPushButton("\U0001F4CE")
        self.attach_btn.setObjectName("IconButton")
        self.attach_btn.setFixedSize(46, 46)
        self.attach_btn.setToolTip("Attach a file")
        self.attach_btn.clicked.connect(self._attachments_not_supported)
        cf.addWidget(self.attach_btn)

        self.image_btn = QPushButton("\U0001F5BC")
        self.image_btn.setObjectName("IconButton")
        self.image_btn.setFixedSize(46, 46)
        self.image_btn.setToolTip("Send an image")
        self.image_btn.clicked.connect(self._attachments_not_supported)
        cf.addWidget(self.image_btn)

        self.message_input = QTextEdit()
        self.message_input.setFixedHeight(46)
        self.message_input.setPlaceholderText("Type a message...    Ctrl + Enter to send")
        self.message_input.setStyleSheet(
            f"QTextEdit {{ background:{COLOR_PANEL_RAISED}; border:1px solid {COLOR_BORDER}; "
            "border-radius:11px; padding:8px 12px; }"
        )
        self.message_input.textChanged.connect(self._on_typing_local)
        self.message_input.textChanged.connect(self._update_char_counter)
        self.message_input.installEventFilter(self)
        cf.addWidget(self.message_input, 1)

        self.char_counter = QLabel("0 / 4000")
        self.char_counter.setAlignment(Qt.AlignCenter)
        # Wide enough for the largest string it will ever show ("4000 / 4000")
        # at this font/weight, with margin - so the count can never grow into
        # the composer's own rounded edge.
        self.char_counter.setMinimumWidth(84)
        self.char_counter.setStyleSheet(f"color:{COLOR_TEXT_DIM}; font-size:10px; background:transparent;")
        cf.addWidget(self.char_counter)

        self.send_btn = QPushButton("\u27A4  Send")
        self.send_btn.setMinimumWidth(96)
        self.send_btn.setMinimumHeight(46)
        self.send_btn.clicked.connect(self._send_current_message)
        cf.addWidget(self.send_btn)

        composer_wrap.addWidget(composer_frame, 1)
        cl.addLayout(composer_wrap)
        self.splitter.addWidget(chat)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([self._sidebar_last_width, 1])

        self.admin_dashboard = None
        self._typing_timer = QTimer(self)
        self._typing_timer.setSingleShot(True)
        self._typing_timer.setInterval(2000)

    def _connect_signals(self):
        c = self.controller
        c.public_message_received.connect(self._on_public_message)
        c.private_message_received.connect(self._on_private_message)
        c.room_message_received.connect(self._on_room_message)
        c.user_list_updated.connect(self._on_user_list)
        c.user_status_changed.connect(self._on_user_status)
        c.room_list_updated.connect(self._on_room_list)
        c.room_action_result.connect(self._on_room_action_result)
        c.room_join_request_received.connect(self._on_room_join_request)
        c.typing_received.connect(self._on_typing_remote)
        c.reaction_received.connect(self._on_reaction)
        c.delivery_update.connect(self._on_delivery_update)
        c.offline_sync_complete.connect(self._on_offline_sync_complete)
        c.error_received.connect(self._on_error)
        self._kicked_slot = lambda reason: self._on_removed("kicked", reason)
        self._banned_slot = lambda reason: self._on_removed("banned", reason)
        c.kicked.connect(self._kicked_slot)
        c.banned.connect(self._banned_slot)
        c.disconnected.connect(self._on_disconnected)

    def _disconnect_signals(self):
        """Undo _connect_signals().

        ChatController is a single long-lived object reused across login
        sessions (see main_client.py). Without this, logging out and
        logging back in would leave this old, closed window's slots still
        wired to the controller, so every future incoming packet would be
        handled twice: once by the new MainWindow and once by this stale
        one, causing duplicate unread counts/banners and unnecessary work
        on a widget that is no longer shown.
        """
        c = self.controller
        for signal, slot in (
            (c.public_message_received, self._on_public_message),
            (c.private_message_received, self._on_private_message),
            (c.room_message_received, self._on_room_message),
            (c.user_list_updated, self._on_user_list),
            (c.user_status_changed, self._on_user_status),
            (c.room_list_updated, self._on_room_list),
            (c.room_action_result, self._on_room_action_result),
            (c.room_join_request_received, self._on_room_join_request),
            (c.typing_received, self._on_typing_remote),
            (c.reaction_received, self._on_reaction),
            (c.delivery_update, self._on_delivery_update),
            (c.offline_sync_complete, self._on_offline_sync_complete),
            (c.error_received, self._on_error),
            (c.kicked, self._kicked_slot),
            (c.banned, self._banned_slot),
            (c.disconnected, self._on_disconnected),
        ):
            try:
                signal.disconnect(slot)
            except (TypeError, RuntimeError):
                pass

    def set_logged_in(self, username, role):
        self.profile_label.setText(f"{username}  ·  {role}")
        self.profile_head.set_name(username)
        self.connection_label.setText("Connected to BonTie")
        self.connection_label.setStyleSheet(f"color:{COLOR_ACCENT}; font-size:10px; background:transparent;")
        self.admin_btn.setVisible(role == ROLE_ADMIN)
        # Include the signed-in username in the title bar. When testing with
        # multiple clients side by side, every window otherwise shares the
        # exact same generic "BonTie" title, which makes two overlapping
        # windows look like one broken window instead of two separate ones.
        self.setWindowTitle(f"{APP_NAME} — {username}")
        self._switch_tab("chats")

    # ---------------- Sidebar ----------------
    def _switch_tab(self, tab):
        self._current_tab = tab
        self.tab_chats_btn.setChecked(tab == "chats")
        self.tab_rooms_btn.setChecked(tab == "rooms")
        self.conversation_list.clear()
        query = self.search_input.text().strip().lower()

        if tab == "chats":
            public_count = len(self.online_users) + (1 if self.controller.username else 0)
            self._add_list_item("public", "__public__", ContactItemWidget(
                "Public Chat", online=True, is_public=True, member_count=public_count,
            ))
            for user in sorted(self.known_contacts | self.online_users, key=str.lower):
                if user != self.controller.username:
                    self._add_contact_item(user)
        else:
            for room in self.rooms:
                room_name = room.get("room_name", "")
                widget = ContactItemWidget(f"# {room_name}", online=room.get("is_member", False), room=room)
                self._add_list_item("room", room_name, widget)
                if widget.request_btn:
                    widget.request_btn.clicked.connect(lambda checked=False, r=room: self._manage_room_requests(r))

        if query:
            self._filter_conversation_list(query)

    def _add_list_item(self, kind, name, widget):
        item = QListWidgetItem()
        item.setData(Qt.UserRole, (kind, name))
        item.setSizeHint(widget.sizeHint())
        self.conversation_list.addItem(item)
        self.conversation_list.setItemWidget(item, widget)
        return item

    def _add_contact_item(self, username):
        widget = ContactItemWidget(username, online=username in self.online_users)
        widget.set_unread(self.unread_counts.get(username, 0))
        self._add_list_item("user", username, widget)

    def _filter_conversation_list(self, text):
        query = text.lower().strip()
        for i in range(self.conversation_list.count()):
            item = self.conversation_list.item(i)
            widget = self.conversation_list.itemWidget(item)
            searchable = widget.name_lbl.text() if widget and hasattr(widget, "name_lbl") else ""
            item.setHidden(bool(query) and query not in searchable.lower())

    def _on_conversation_selected(self, item):
        data = item.data(Qt.UserRole)
        if not data:
            return
        kind, name = data
        if kind == "room":
            room = next((r for r in self.rooms if r.get("room_name") == name), None)
            if not room:
                return
            if not room.get("is_member"):
                if room.get("join_pending"):
                    self._show_banner(f"Your request to join #{name} is awaiting approval.", 4500)
                else:
                    self.controller.join_room(name)
                return

        self._open_conversation(kind, name)

    def _open_conversation(self, kind, name):
        self.current_chat_is_room = kind == "room"
        self.current_chat_is_public = kind == "public"
        self.current_chat_key = name
        self.unread_counts[name] = 0
        self.message_search.clear()
        self.pending_reply_to = None
        self.reply_banner.hide()
        self.leave_room_btn.setVisible(self.current_chat_is_room)

        if self.current_chat_is_room:
            self._set_chat_title(f"# {name}")
            self._set_chat_status("Room conversation")
            self.chat_avatar.setText("#")
        elif self.current_chat_is_public:
            self._set_chat_title("Public Chat")
            self._update_public_status_label()
            self.chat_avatar.setText("\U0001F310")
        else:
            self._set_chat_title(name)
            self._set_chat_status("Online" if name in self.online_users else "Offline")
            self.chat_avatar.set_name(name)

        self._render_conversation(name)
        for msg in self.store.get(name):
            if not msg.get("is_me") and msg.get("message_id"):
                self.controller.ack_read(msg["message_id"])

        if self.current_chat_is_room and name not in self.loaded_rooms:
            self.controller.join_room(name)

    # ---------------- Room approval ----------------
    def _manage_room_requests(self, room):
        users = list(room.get("pending_users", []))
        if not users:
            QMessageBox.information(self, "Join requests", f"There are no pending requests for #{room.get('room_name','')}.")
            return
        username, ok = QInputDialog.getItem(
            self, f"Join requests for #{room['room_name']}",
            "Select a user:", users, 0, False,
        )
        if not ok:
            return
        choice = QMessageBox.question(
            self, "Approve request",
            f"Allow '{username}' to join #{room['room_name']}?",
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
            QMessageBox.Yes,
        )
        if choice == QMessageBox.Yes:
            self.controller.approve_room_request(room["room_name"], username)
        elif choice == QMessageBox.No:
            self.controller.reject_room_request(room["room_name"], username)

    def _on_room_join_request(self, packet):
        room_name = packet.get("room_name", "")
        username = packet.get("username", "")
        if not room_name or not username:
            return
        choice = QMessageBox.question(
            self, "Room join request",
            f"{username} wants to join #{room_name}.\n\nApprove this request?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if choice == QMessageBox.Yes:
            self.controller.approve_room_request(room_name, username)
        else:
            self.controller.reject_room_request(room_name, username)

    # ---------------- Profile/search/composer ----------------
    def _show_profile(self):
        username = self.controller.username or "Unknown"
        role = self.controller.role or "USER"
        online = "Connected" if self.controller.network.is_connected else "Not connected"
        box = QMessageBox(self)
        box.setWindowTitle("My BonTie Profile")
        box.setText(f"<b>{username}</b>")
        box.setInformativeText(f"Role: {role}<br>Status: {online}<br><br>BonTie · Connect • Share • Stay Safe")
        box.exec()

    def _filter_messages(self, text):
        query = text.lower().strip()
        for row, msg in self.message_rows:
            haystack = f"{msg.get('sender','')} {msg.get('text','')} {msg.get('reply_preview') or ''}".lower()
            row.setVisible(not query or query in haystack)

    def _toggle_sidebar(self):
        sizes = self.splitter.sizes()
        if sizes and sizes[0] > 0:
            self._sidebar_last_width = sizes[0]
            self.splitter.setSizes([0, sum(sizes)])
        else:
            total = sum(sizes) if sizes else self.width()
            restored = min(max(self._sidebar_last_width, 220), total - 200)
            self.splitter.setSizes([max(restored, 0), total - max(restored, 0)])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = event.size().width()

        # Below ~760px there isn't room for both a full sidebar and a
        # comfortable chat pane at once (this is exactly the width you get
        # snapping the app to half of a 1366px display) - auto-collapse the
        # sidebar so the chat itself stays fully readable, without losing
        # your place: the toggle button un-collapses it again in one click,
        # and re-growing the window past the threshold restores it automatically.
        sizes = self.splitter.sizes()
        sidebar_open = bool(sizes) and sizes[0] > 0
        if width < 760 and sidebar_open:
            self._sidebar_last_width = sizes[0]
            self.splitter.setSizes([0, sum(sizes)])
        elif width >= 760 and not sidebar_open and getattr(self, "_auto_collapsed", False):
            self.splitter.setSizes([self._sidebar_last_width, width - self._sidebar_last_width])
        self._auto_collapsed = width < 760

        # Below ~860px the composer's attach/image buttons are the first
        # thing to get cramped against the send button - hide them rather
        # than let them visually collide; emoji stays since it's the one
        # people actually reach for constantly.
        compact = width < 860
        if compact != self._composer_compact:
            self._composer_compact = compact
            self.attach_btn.setVisible(not compact)
            self.image_btn.setVisible(not compact)

        self._elide_chat_header()

    def _set_chat_title(self, text):
        self._chat_title_full = text
        self.chat_title.setText(self.chat_title.fontMetrics().elidedText(text, Qt.ElideRight, max(self.chat_title.width(), 60)))

    def _set_chat_status(self, text):
        self._chat_status_full = text
        self.chat_status.setText(self.chat_status.fontMetrics().elidedText(text, Qt.ElideRight, max(self.chat_status.width(), 60)))

    def _elide_chat_header(self):
        if not hasattr(self, "_chat_title_full"):
            return
        self._set_chat_title(self._chat_title_full)
        self._set_chat_status(self._chat_status_full)

    def _show_conversation_members(self):
        box = QMessageBox(self)
        box.setWindowTitle("Members")
        if self.current_chat_is_public:
            names = sorted({self.controller.username} | self.online_users, key=str.lower)
            box.setText(f"<b>Public Chat</b> \u00b7 {len(names)} online")
            box.setInformativeText("<br>".join(names))
        elif self.current_chat_is_room:
            box.setText(f"<b># {self.current_chat_key}</b>")
            box.setInformativeText("Room membership isn't listed locally yet - the creator can see join requests from the Rooms tab.")
        elif self.current_chat_key:
            status = "Online" if self.current_chat_key in self.online_users else "Offline"
            box.setText(f"<b>{self.current_chat_key}</b>")
            box.setInformativeText(f"Status: {status}")
        else:
            box.setText("No conversation selected.")
        box.exec()

    def _show_conversation_info(self):
        box = QMessageBox(self)
        box.setWindowTitle("Conversation info")
        if self.current_chat_is_public:
            box.setText("<b>Public Chat</b>")
            box.setInformativeText("Global Chat \u00b7 visible to everyone connected to BonTie.")
        elif self.current_chat_is_room:
            box.setText(f"<b># {self.current_chat_key}</b>")
            box.setInformativeText("Room conversation. New members need creator approval to join.")
        elif self.current_chat_key:
            box.setText(f"<b>{self.current_chat_key}</b>")
            box.setInformativeText("Direct message conversation.")
        else:
            box.setText("No conversation selected.")
        box.exec()

    def _attachments_not_supported(self):
        QMessageBox.information(
            self, "Not available yet",
            "File and image sharing isn't supported by this build - only text messages send over the wire right now.",
        )

    def _show_emoji_menu(self):
        menu = QMenu(self)
        for emoji in ("😀", "😂", "😍", "👍", "❤️", "🔥", "🎉", "😎", "🤔", "👏", "😭", "✨"):
            action = menu.addAction(emoji)
            action.triggered.connect(lambda checked=False, e=emoji: self.message_input.insertPlainText(e))
        menu.exec(self.emoji_btn.mapToGlobal(self.emoji_btn.rect().bottomLeft()))

    def _update_char_counter(self):
        text = self.message_input.toPlainText()
        if len(text) > 4000:
            self.message_input.blockSignals(True)
            self.message_input.setPlainText(text[:4000])
            self.message_input.moveCursor(self.message_input.textCursor().MoveOperation.End)
            self.message_input.blockSignals(False)
            text = text[:4000]
        self.char_counter.setText(f"{len(text)} / 4000")
        color = COLOR_DANGER_TEXT if len(text) >= 3800 else COLOR_TEXT_DIM
        self.char_counter.setStyleSheet(f"color:{color}; font-size:10px; background:transparent;")

    def _leave_current_room(self):
        if not self.current_chat_is_room or not self.current_chat_key:
            return
        room = self.current_chat_key
        if QMessageBox.question(self, "Leave room", f"Leave #{room}?") == QMessageBox.Yes:
            self.controller.leave_room(room)

    def _prompt_create_room(self):
        name, ok = QInputDialog.getText(self, "Create Room", "Room name:")
        if ok and name.strip():
            self.controller.create_room(name.strip())

    def _open_admin_dashboard(self):
        if self.admin_dashboard is None:
            self.admin_dashboard = AdminDashboard(self.controller)
        self.admin_dashboard.show()
        self.admin_dashboard.raise_()
        self.admin_dashboard.activateWindow()

    def _handle_logout(self):
        self.controller.logout()
        self._disconnect_signals()
        # Tell whoever owns the app lifecycle (main_client.py) to bring the
        # login screen back BEFORE this window closes, so at least one
        # visible top-level window always exists. Without this, closing the
        # last visible window quits the whole application instead of
        # returning the user to the login screen.
        self.logged_out.emit()
        self.close()
        self.deleteLater()

    def _send_current_message(self):
        text = self.message_input.toPlainText().strip()
        if not text or not self.current_chat_key:
            return
        self.message_input.clear()
        if self.current_chat_is_room:
            self.controller.send_room_message(self.current_chat_key, text)
        elif self.current_chat_is_public:
            self.controller.send_public_message(text)
        elif self.pending_reply_to:
            self.controller.send_reply(self.current_chat_key, text, self.pending_reply_to)
            self.pending_reply_to = None
            self.reply_banner.hide()
        else:
            self.controller.send_private_message(self.current_chat_key, text)

    def _on_typing_local(self):
        if self.current_chat_key and not self._typing_timer.isActive():
            self.controller.send_typing(self.current_chat_key)
            self._typing_timer.start()

    # ---------------- Rendering ----------------
    def _clear_message_area(self):
        self.message_rows = []
        self._last_rendered_date = None
        while self.message_area_layout.count() > 1:
            item = self.message_area_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

    def _render_conversation(self, key):
        self._clear_message_area()
        for msg in self.store.get(key):
            self._render_message_widget(msg)

    def _date_divider_label(self, ts):
        day = time.localtime(ts)
        today = time.localtime()
        yday = time.localtime(time.time() - 86400)
        if (day.tm_year, day.tm_yday) == (today.tm_year, today.tm_yday):
            prefix = "Today"
        elif (day.tm_year, day.tm_yday) == (yday.tm_year, yday.tm_yday):
            prefix = "Yesterday"
        else:
            return time.strftime("%d %B %Y", day)
        return f"{prefix}, {time.strftime('%d %B', day)}"

    def _maybe_insert_date_divider(self, ts):
        day_key = time.localtime(ts)[:3]  # (year, month, day) tuple
        if day_key == getattr(self, "_last_rendered_date", None):
            return
        self._last_rendered_date = day_key
        divider = DateDivider(self._date_divider_label(ts))
        self.message_area_layout.insertWidget(self.message_area_layout.count() - 1, divider)

    def _append_bubble(self, key, sender, text, is_me, state=None, message_id=None, ts=None, reply_preview=None):
        msg = {
            "sender": sender, "text": text, "is_me": is_me, "state": state,
            "message_id": message_id, "ts": ts or time.time(), "reply_preview": reply_preview,
        }
        self.store.add(key, msg)
        if self.current_chat_key == key:
            self._render_message_widget(msg)
        elif not is_me:
            self.unread_counts[key] = self.unread_counts.get(key, 0) + 1
            self._refresh_current_tab()
            if self.notifications_enabled:
                self._show_banner(f"New message from {sender}", 3500)

    def _render_message_widget(self, msg):
        self._maybe_insert_date_divider(msg["ts"])
        bubble = MessageBubble(
            msg["sender"], msg["text"], msg["ts"], msg["is_me"],
            msg.get("state"), msg.get("reply_preview"),
        )
        if msg.get("message_id"):
            self.store.bubbles[msg["message_id"]] = bubble
        bubble.reaction_requested.connect(
            lambda emoji, mid=msg.get("message_id"): self.controller.send_reaction(mid, emoji) if mid else None
        )
        row = BubbleRow(bubble, msg["is_me"], sender=msg["sender"])
        self.message_rows.append((row, msg))
        self.message_area_layout.insertWidget(self.message_area_layout.count() - 1, row)
        QTimer.singleShot(0, lambda: self.message_scroll.verticalScrollBar().setValue(self.message_scroll.verticalScrollBar().maximum()))

    def _show_banner(self, text, timeout=3500):
        self.notification_banner.setText(text)
        self.notification_banner.show()
        QTimer.singleShot(timeout, self.notification_banner.hide)

    # ---------------- Incoming packets ----------------
    def _on_public_message(self, packet):
        self._append_bubble("__public__", packet["sender"], packet["text"], packet["sender"] == self.controller.username, message_id=packet.get("message_id"), ts=packet.get("ts"))

    def _on_private_message(self, packet):
        sender, recipient, me = packet.get("sender"), packet.get("to"), self.controller.username
        peer = recipient if sender == me else sender
        is_me = sender == me
        self.known_contacts.add(peer)
        self._append_bubble(peer, sender, packet["text"], is_me, state=packet.get("state", "DELIVERED"), message_id=packet.get("message_id"), ts=packet.get("ts"))
        if not is_me and self.current_chat_key == peer and packet.get("message_id"):
            self.controller.ack_read(packet["message_id"])
        self._refresh_current_tab_if_chats()

    def _on_room_message(self, packet):
        room = packet["room_name"]
        self._append_bubble(room, packet["sender"], packet["text"], packet["sender"] == self.controller.username, message_id=packet.get("message_id"), ts=packet.get("ts"))

    def _on_user_list(self, users):
        me = self.controller.username
        self.online_users = {u for u in users if u != me}
        self.known_contacts |= self.online_users
        self._refresh_current_tab_if_chats()
        if self.current_chat_is_public:
            self._update_public_status_label()

    def _on_user_status(self, username, status):
        if status == "online":
            self.online_users.add(username)
            self.known_contacts.add(username)
        else:
            self.online_users.discard(username)
        if self.current_chat_key == username and not self.current_chat_is_room:
            self._set_chat_status("Online" if status == "online" else "Offline")
        if self.current_chat_is_public:
            self._update_public_status_label()
        self._refresh_current_tab_if_chats()

    def _update_public_status_label(self):
        # +1 counts the signed-in user themself, who is inherently online but
        # excluded from online_users (that set only tracks *other* people).
        count = len(self.online_users) + (1 if self.controller.username else 0)
        self._set_chat_status(f"\U0001F7E2 {count} Online")

    def _refresh_current_tab(self):
        self._switch_tab(getattr(self, "_current_tab", "chats"))

    def _refresh_current_tab_if_chats(self):
        if getattr(self, "_current_tab", "chats") == "chats":
            self._switch_tab("chats")

    def eventFilter(self, obj, event):
        if obj is self.message_input and event.type() == QEvent.KeyPress:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter) and event.modifiers() & Qt.ControlModifier:
                self._send_current_message()
                return True
        return super().eventFilter(obj, event)

    def _on_room_list(self, rooms):
        self.rooms = rooms
        if self._current_tab == "rooms":
            self._switch_tab("rooms")

    def _on_room_action_result(self, packet):
        action = packet.get("action")
        if action == "room_join" and packet.get("success"):
            room_name = packet.get("room_name")
            if packet.get("joined"):
                self.loaded_rooms.add(room_name)
                self._open_conversation("room", room_name)
                for m in packet.get("history", []):
                    self._append_bubble(room_name, m["sender"], m["text"], m["sender"] == self.controller.username, message_id=m.get("message_id"), ts=m.get("created_at"))
                return
            if packet.get("pending"):
                self._show_banner(packet.get("message") or f"Join request sent for #{room_name}.", 5000)
                return

        if action == "room_join_approved" and packet.get("success"):
            room_name = packet.get("room_name")
            self.loaded_rooms.add(room_name)
            self._open_conversation("room", room_name)
            for m in packet.get("history", []):
                self._append_bubble(room_name, m["sender"], m["text"], m["sender"] == self.controller.username, message_id=m.get("message_id"), ts=m.get("created_at"))
            self._show_banner(f"Your request to join #{room_name} was approved.", 5000)
            return

        if action == "room_join_rejected":
            self._show_banner(packet.get("message") or "Your room request was rejected.", 5000)
            return

        if action == "room_leave" and packet.get("success"):
            room_name = packet.get("room_name")
            self.loaded_rooms.discard(room_name)
            if self.current_chat_key == room_name:
                self.current_chat_key = None
                self.current_chat_is_room = False
                self.leave_room_btn.hide()
                self._set_chat_title("Select a conversation")
                self._set_chat_status("Choose a chat or room from the sidebar")
                self._clear_message_area()
            self._switch_tab("rooms")
            return

        if action == "room_request_update" and packet.get("success"):
            self._refresh_current_tab()
            return

        if not packet.get("success") and packet.get("message"):
            QMessageBox.warning(self, "Room action", packet["message"])

    def _on_typing_remote(self, sender):
        if sender == self.current_chat_key:
            self.typing_label.setText(f"{sender} is typing...")
            QTimer.singleShot(2500, lambda: self.typing_label.setText(""))

    def _on_reaction(self, packet):
        bubble = self.store.bubbles.get(packet.get("message_id"))
        if bubble and packet.get("emoji"):
            bubble.add_reaction(packet["emoji"])

    def _on_delivery_update(self, message_id, state):
        bubble = self.store.bubbles.get(message_id)
        if bubble:
            bubble.update_state(state)

    def _on_offline_sync_complete(self, count):
        if count > 0:
            self._show_banner(f"Welcome back - {count} waiting message{'s' if count != 1 else ''}.", 6000)

    def _on_error(self, message):
        QMessageBox.warning(self, "BonTie", message)

    def _on_removed(self, action, reason):
        QMessageBox.critical(self, "BonTie", f"You have been {action} from the server.\n{reason}")
        self._disconnect_signals()
        self.logged_out.emit()
        self.close()
        self.deleteLater()

    def _on_disconnected(self, reason):
        self.connection_label.setText("Disconnected")
        self.connection_label.setStyleSheet(f"color:{COLOR_DANGER_TEXT}; font-size:10px; background:transparent;")
        QMessageBox.warning(self, "Disconnected", reason)
