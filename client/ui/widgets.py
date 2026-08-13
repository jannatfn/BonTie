"""Reusable BonTie widgets with soft, consistent proportions."""
from PySide6.QtCore import Qt, QSize, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QVBoxLayout, QWidget
from client.ui.theme import COLOR_ACCENT, COLOR_ACCENT_HOVER, COLOR_BUBBLE_ME, COLOR_BUBBLE_OTHER, COLOR_TEXT, COLOR_TEXT_DIM, COLOR_BORDER, COLOR_PANEL_ALT, COLOR_PURPLE
from shared.utils import format_timestamp

TICKS = {"SENT":"✓", "DELIVERED":"✓✓", "READ":"✓✓"}


class ProfileHead(QLabel):
    def __init__(self, name: str, size: int = 38, parent=None):
        super().__init__(parent)
        self._name = name or "?"
        self.setFixedSize(size, size)
        self.setAlignment(Qt.AlignCenter)
        self._apply()

    def _apply(self):
        name = self._name
        colors = ["#72C9BA", "#7BA9C2", "#A18FE5", "#D5B66B", "#C98686", "#9C8BC9"]
        index = sum(ord(c) for c in name) % len(colors) if name else 0
        first = name[0].upper() if name and name[0].isalnum() else "?"
        self.setText(first)
        size = self.width()
        self.setStyleSheet(
            f"QLabel {{ background:{colors[index]}; color:#152028; border:2px solid #0B151C; "
            f"border-radius:{size//2}px; font-size:{max(12,size//2)}px; font-weight:800; }}"
        )

    def set_name(self, name):
        self._name = name or "?"
        self._apply()


class DateDivider(QWidget):
    """'Today, 11 November'-style pill with a divider line either side,
    dropped into the message thread whenever a new calendar day starts."""
    def __init__(self, label: str, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(20, 10, 20, 6)
        row.setSpacing(12)

        def line():
            f = QFrame()
            f.setFixedHeight(1)
            f.setStyleSheet(f"background:{COLOR_BORDER}; border:none;")
            return f

        row.addWidget(line(), 1)
        pill = QLabel(label)
        pill.setObjectName("DateDivider")
        # Fixed-height pill with generous horizontal padding (set in the QSS
        # rule) so the date text never presses against - let alone crosses -
        # the pill's own rounded border.
        pill.setAlignment(Qt.AlignCenter)
        row.addWidget(pill, 0)
        row.addWidget(line(), 1)


class ContactItemWidget(QWidget):
    ROW_HEIGHT = 68

    def __init__(self, username: str, online=False, is_public=False, room=None, member_count=None, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(self.ROW_HEIGHT)
        self.setMaximumHeight(self.ROW_HEIGHT)
        self.room = room or {}
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(10)

        self.head = ProfileHead("P", 38)
        if is_public:
            self.head.setText("◎")
            self.head.setStyleSheet("QLabel { background:#7386C5; color:#EEF2FA; border:2px solid #0B151C; border-radius:19px; font-size:18px; font-weight:700; }")
        else:
            self.head.set_name(username.lstrip("# "))
        layout.addWidget(self.head, 0, Qt.AlignVCenter)

        text_col = QVBoxLayout(); text_col.setContentsMargins(0,0,0,0); text_col.setSpacing(2)
        self.name_lbl = QLabel(username)
        self.name_lbl.setStyleSheet(f"color:{COLOR_TEXT}; font-size:13px; font-weight:750; background:transparent;")
        if is_public:
            status = "Global Chat"
        elif room:
            if room.get("is_member"):
                status = "Member"
            elif room.get("join_pending"):
                status = "Awaiting approval"
            else:
                status = f"Created by {room.get('created_by','creator')}"
        else:
            status = "Online" if online else "Offline"
        self.status_lbl = QLabel(status)
        self.status_lbl.setStyleSheet(f"color:{COLOR_ACCENT if online or is_public or (room and room.get('is_member')) else COLOR_TEXT_DIM}; font-size:10px; background:transparent;")
        text_col.addWidget(self.name_lbl); text_col.addWidget(self.status_lbl)
        layout.addLayout(text_col, 1)

        # Online/member count (Public Chat, rooms) is a separate, non-badge
        # indicator from unread_badge below - it never gets cleared on open,
        # since it isn't counting anything unread.
        self.meta_label = None
        if member_count is not None:
            self.meta_label = QLabel(f"\U0001F465 {member_count}")
            self.meta_label.setStyleSheet(
                f"color:{COLOR_ACCENT}; font-size:11px; font-weight:750; background:transparent; padding:2px 2px;"
            )
            layout.addWidget(self.meta_label, 0, Qt.AlignVCenter)

        self.unread_badge = QLabel()
        self.unread_badge.setAlignment(Qt.AlignCenter); self.unread_badge.setFixedSize(24,24)
        self.unread_badge.setStyleSheet(f"QLabel {{ background:{COLOR_ACCENT}; color:#12201F; border-radius:12px; font-size:10px; font-weight:850; }}")
        self.unread_badge.hide(); layout.addWidget(self.unread_badge,0,Qt.AlignVCenter)

        self.request_btn = None
        if room and room.get("is_creator") and room.get("pending_count", 0) > 0:
            self.request_btn = QPushButton(str(room["pending_count"]))
            self.request_btn.setObjectName("Secondary")
            self.request_btn.setFixedSize(30, 30)
            # The app-wide QPushButton QSS applies 9px/15px padding, which on
            # a fixed 30x30 button left zero pixels for the digits themselves
            # (15px + 15px horizontal padding == the full button width), so
            # the pending-request count was rendering as a blank circle.
            # Override padding locally so the number stays visible.
            self.request_btn.setStyleSheet(
                "QPushButton { padding: 0px; font-size: 11px; font-weight: 800; }"
            )
            self.request_btn.setToolTip("Pending join requests")
            layout.addWidget(self.request_btn,0,Qt.AlignVCenter)

    def set_unread(self, count):
        if count > 0:
            self.unread_badge.setText("99+" if count > 99 else str(count)); self.unread_badge.show()
        else: self.unread_badge.hide()

    def sizeHint(self):
        # QListWidgetItem.setSizeHint() (see _add_list_item) is driven by
        # this method, not by setMinimumHeight/setMaximumHeight above -
        # those only constrain the widget once it's already placed. Without
        # this override, sizeHint() falls through to the layout's own
        # unconstrained estimate, which came out shorter than ROW_HEIGHT.
        # That let the list reserve less row space than the widget actually
        # rendered at, so consecutive rows overlapped - the stray line
        # slicing through "Global Chat" was the next row's top edge bleeding
        # into this one.
        hint = super().sizeHint()
        return QSize(hint.width(), self.ROW_HEIGHT)


class MessageBubble(QFrame):
    reaction_requested = Signal(str)
    def __init__(self, sender, text, ts, is_me, state=None, reply_preview=None, parent=None):
        super().__init__(parent)
        self.reaction_counts = {}
        color = COLOR_BUBBLE_ME if is_me else COLOR_BUBBLE_OTHER
        border = "#3D766E" if is_me else COLOR_BORDER
        self.setStyleSheet(f"QFrame {{ background:{color}; border:1px solid {border}; border-radius:14px; }}")
        self.setMaximumWidth(520)
        layout=QVBoxLayout(self); layout.setContentsMargins(13,9,13,9); layout.setSpacing(4)
        if reply_preview:
            reply=QLabel(f"{reply_preview}"); reply.setWordWrap(True)
            reply.setStyleSheet(f"color:{COLOR_TEXT_DIM}; font-size:10px; background:transparent; border:none; border-left:2px solid {COLOR_ACCENT}; padding-left:6px;")
            layout.addWidget(reply)
        if not is_me:
            sender_lbl=QLabel(sender); sender_lbl.setStyleSheet(f"color:{COLOR_ACCENT}; font-size:11px; font-weight:750; background:transparent; border:none;"); layout.addWidget(sender_lbl)
        body=QLabel(text); body.setWordWrap(True); body.setTextInteractionFlags(Qt.TextSelectableByMouse); body.setStyleSheet("background:transparent; border:none; font-size:13px;"); layout.addWidget(body)
        footer=QHBoxLayout(); footer.setSpacing(5); footer.addStretch()
        time_lbl=QLabel(format_timestamp(ts)); time_lbl.setStyleSheet(f"color:{COLOR_TEXT_DIM}; font-size:10px; background:transparent; border:none;"); footer.addWidget(time_lbl)
        self.tick_label=QLabel(TICKS.get(state or "SENT","✓")) if is_me else None
        if self.tick_label:
            self.tick_label.setStyleSheet(f"color:{COLOR_ACCENT_HOVER if state=='READ' else COLOR_TEXT_DIM}; font-size:11px; background:transparent; border:none;"); footer.addWidget(self.tick_label)
        self.reaction_label=QLabel(); self.reaction_label.hide(); self.reaction_label.setStyleSheet(f"color:{COLOR_TEXT_DIM}; font-size:10px; background:transparent; border:none;"); footer.addWidget(self.reaction_label)
        # NOTE: intentionally NOT using QPushButton.setMenu() here. Qt auto-draws
        # a small dropdown-arrow indicator next to the button text whenever a
        # native menu is attached via setMenu(), which stacked with the glyph
        # already on the button produced a duplicated arrow mark next to every
        # message's timestamp. Opening the menu manually on click avoids that
        # indicator entirely while keeping identical behavior for the user.
        react=QPushButton("♡"); react.setFixedSize(26,26); react.setCursor(Qt.PointingHandCursor)
        react.setStyleSheet(
            f"QPushButton {{ background:transparent; border:none; color:{COLOR_TEXT_DIM}; font-size:16px; padding:0; }} "
            f"QPushButton:hover {{ color:{COLOR_ACCENT}; }} "
            "QPushButton::menu-indicator { image: none; width:0px; height:0px; }"
        )
        self._reaction_menu=QMenu(react)
        for emoji in ("❤️","👍","😂","😮","😢","🔥"):
            action=self._reaction_menu.addAction(emoji); action.triggered.connect(lambda checked=False,e=emoji:self.reaction_requested.emit(e))
        react.clicked.connect(lambda: self._reaction_menu.exec(react.mapToGlobal(react.rect().bottomLeft())))
        footer.addWidget(react); layout.addLayout(footer)
    def add_reaction(self,emoji):
        self.reaction_counts[emoji]=self.reaction_counts.get(emoji,0)+1; self.reaction_label.setText("   ".join(f"{e} {n}" for e,n in self.reaction_counts.items())); self.reaction_label.show()
    def update_state(self,state):
        if self.tick_label: self.tick_label.setText(TICKS.get(state,"✓")); self.tick_label.setStyleSheet(f"color:{COLOR_ACCENT_HOVER if state=='READ' else COLOR_TEXT_DIM}; font-size:11px; background:transparent; border:none;")


class BubbleRow(QWidget):
    def __init__(self,bubble,is_me,sender="",parent=None):
        super().__init__(parent)
        row=QHBoxLayout(self); row.setContentsMargins(4,3,4,3); row.setSpacing(8)
        if is_me:
            row.addStretch(1); row.addWidget(bubble,0,Qt.AlignBottom)
            if sender: row.addWidget(ProfileHead(sender,30),0,Qt.AlignBottom)
        else:
            if sender: row.addWidget(ProfileHead(sender,30),0,Qt.AlignBottom)
            row.addWidget(bubble,0,Qt.AlignBottom); row.addStretch(1)
        self.bubble=bubble
