"""BonTie brand mark and lockup widgets."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QBrush, QLinearGradient, QFont
from PySide6.QtWidgets import QSizePolicy, QWidget, QHBoxLayout, QVBoxLayout, QLabel

from client.ui.theme import COLOR_TEXT, COLOR_ACCENT, COLOR_TEXT_DIM


class BrandMark(QWidget):
    """Meaningful BonTie mark: conversation bubble + shield + crown."""
    def __init__(self, size=54, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TranslucentBackground)

    def paintEvent(self, event):
        s = float(min(self.width(), self.height()))
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pad = s * 0.07
        r = s * 0.20

        # Soft glow behind the mark.
        glow = QPainterPath()
        glow.addRoundedRect(pad, pad, s - 2 * pad, s - 2 * pad, r, r)
        p.fillPath(glow, QColor(18, 210, 190, 28))

        grad = QLinearGradient(0, 0, s, s)
        grad.setColorAt(0.0, QColor("#18E5D0"))
        grad.setColorAt(0.55, QColor("#43B5FF"))
        grad.setColorAt(1.0, QColor("#8B5CF6"))
        pen = QPen(QBrush(grad), max(2.0, s * 0.055))
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        # Chat bubble.
        bubble = QPainterPath()
        bubble.moveTo(s * .22, s * .30)
        bubble.quadTo(s * .22, s * .18, s * .36, s * .18)
        bubble.lineTo(s * .72, s * .18)
        bubble.quadTo(s * .84, s * .18, s * .84, s * .31)
        bubble.lineTo(s * .84, s * .57)
        bubble.quadTo(s * .84, s * .69, s * .70, s * .69)
        bubble.lineTo(s * .47, s * .69)
        bubble.lineTo(s * .34, s * .82)
        bubble.lineTo(s * .36, s * .69)
        bubble.lineTo(s * .34, s * .69)
        bubble.quadTo(s * .22, s * .69, s * .22, s * .57)
        bubble.closeSubpath()
        p.drawPath(bubble)

        # Shield in the center.
        shield = QPainterPath()
        shield.moveTo(s * .50, s * .30)
        shield.lineTo(s * .64, s * .35)
        shield.lineTo(s * .63, s * .50)
        shield.quadTo(s * .61, s * .61, s * .50, s * .67)
        shield.quadTo(s * .39, s * .61, s * .37, s * .50)
        shield.lineTo(s * .36, s * .35)
        shield.closeSubpath()
        p.setBrush(QColor(8, 16, 24, 225))
        p.drawPath(shield)

        # Tiny crown above shield: trust + premium identity.
        crown = QPainterPath()
        crown.moveTo(s * .41, s * .30)
        crown.lineTo(s * .43, s * .23)
        crown.lineTo(s * .50, s * .28)
        crown.lineTo(s * .57, s * .23)
        crown.lineTo(s * .59, s * .30)
        crown.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFD65A"))
        p.drawPath(crown)
        p.end()


class BrandLockup(QWidget):
    """Mark on the left; wordmark + tagline stacked as one unit on the right.

    Previously the mark, the "Bon"/"Tie" labels, and the tagline were all
    packed into a single QHBoxLayout with equal footing. In the narrow login
    brand panel (and the sidebar) that row didn't have room for all three,
    so Qt would squeeze/wrap it and "Bon" and "Tie" could end up looking like
    two separate words instead of one wordmark, with the tagline crowding
    right up against - or past - the panel's rounded border.

    Now the wordmark and tagline live in their own vertical column next to
    the mark, so the whole lockup reads as one compact block regardless of
    the available width, and the tagline elides instead of overflowing.
    """
    def __init__(self, compact=False, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        mark = BrandMark(40 if compact else 58)
        layout.addWidget(mark, 0, Qt.AlignVCenter)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(1)

        word_row = QHBoxLayout()
        word_row.setContentsMargins(0, 0, 0, 0)
        word_row.setSpacing(0)
        font_size = 18 if compact else 25
        name = QLabel("Bon")
        name.setStyleSheet(f"color: {COLOR_TEXT}; font-size: {font_size}px; font-weight: 850; background:transparent;")
        tie = QLabel("Tie")
        tie.setStyleSheet(f"color: {COLOR_ACCENT}; font-size: {font_size}px; font-weight: 850; background:transparent;")
        word_row.addWidget(name)
        word_row.addWidget(tie)
        word_row.addStretch(1)
        text_col.addLayout(word_row)

        tagline = QLabel("Connect • Share • Stay Safe")
        tagline.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 10px; font-weight: 600; background:transparent;")
        # Elide rather than overflow into whatever sits beside/below the
        # lockup (the panel border, in the compact sidebar case).
        tagline.setMaximumWidth(230 if compact else 320)
        text_col.addWidget(tagline)

        layout.addLayout(text_col, 1)
        layout.setAlignment(text_col, Qt.AlignVCenter)
