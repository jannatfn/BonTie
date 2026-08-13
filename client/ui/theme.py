"""BonTie soft, professional dark theme."""
from PySide6.QtWidgets import QGraphicsDropShadowEffect
from PySide6.QtGui import QColor

COLOR_BG = "#141F26"
COLOR_BG_DEEP = "#101920"
COLOR_PANEL = "#1A2B34"
COLOR_PANEL_ALT = "#20333C"
COLOR_PANEL_RAISED = "#243842"
COLOR_PANEL_SOFT = "#1C2F38"
COLOR_BORDER = "#33474F"
COLOR_BORDER_SOFT = "#2B3E46"
COLOR_ACCENT = "#7FBEB1"
COLOR_ACCENT_HOVER = "#8FC9BE"
COLOR_ACCENT_DIM = "#6BA89C"
COLOR_ACCENT_SOFT = "#25403D"
COLOR_PURPLE = "#A79DD4"
COLOR_TEXT = "#D9E2E1"
# Lightened so secondary text keeps a WCAG AA-passing (>=4.5:1) contrast ratio
# against every surface it's actually drawn on, including the "me" message
# bubble (COLOR_BUBBLE_ME), which is the darkest surface this color sits on.
COLOR_TEXT_DIM = "#ACB9B7"
# Lightened from the original #7A8A8F, which fell to ~3.1:1 (fails AA) on
# QPushButton:disabled's COLOR_BORDER_SOFT background. This value clears
# 4.5:1 on every background it's used against (BG, PANEL, PANEL_ALT, BORDER_SOFT).
COLOR_TEXT_MUTED = "#9AA8AC"
COLOR_BUBBLE_ME = "#2A4E4A"
COLOR_BUBBLE_OTHER = "#22343C"
COLOR_DANGER = "#C17A7A"
COLOR_DANGER_HOVER = "#CC8888"
# Text-only variant of danger red: COLOR_DANGER itself only reaches ~3.9:1-4.4:1
# when used as *text* on PANEL/PANEL_ALT (it's tuned for dark text laid on top
# of it as a button fill, not for use as foreground text). Use this instead
# anywhere danger red is the text color rather than a fill.
COLOR_DANGER_TEXT = "#D4948F"
COLOR_WARNING = "#D3BC81"
COLOR_INFO = "#84AFC4"


def add_shadow(widget, color="#000000", blur=24, y=6, x=0, opacity=0.20):
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(x, y)
    c = QColor(color)
    c.setAlphaF(opacity)
    effect.setColor(c)
    widget.setGraphicsEffect(effect)
    return effect


QSS = f"""
QWidget {{ background:{COLOR_BG}; color:{COLOR_TEXT}; font-family:'Segoe UI','Inter',sans-serif; font-size:13px; }}
QMainWindow,QDialog {{ background:{COLOR_BG}; }}
#SidePanel {{ background:{COLOR_PANEL}; border-right:1px solid {COLOR_BORDER_SOFT}; }}
#ChatArea {{ background:{COLOR_BG_DEEP}; }}
#TopBar {{ background:{COLOR_PANEL}; border-bottom:1px solid {COLOR_BORDER}; }}
#ProfileCard {{ background:{COLOR_PANEL_ALT}; border:1px solid {COLOR_BORDER}; border-radius:14px; }}
#Card {{ background:{COLOR_PANEL}; border:1px solid {COLOR_BORDER}; border-radius:20px; }}
#BrandTag {{ color:{COLOR_TEXT_DIM}; font-size:11px; }}
QLineEdit,QTextEdit,QPlainTextEdit,QSpinBox {{ background:{COLOR_PANEL_ALT}; border:1px solid {COLOR_BORDER}; border-radius:11px; padding:9px 12px; color:{COLOR_TEXT}; selection-background-color:{COLOR_ACCENT}; selection-color:#10201E; placeholder-text-color:{COLOR_TEXT_DIM}; }}
QLineEdit:hover,QTextEdit:hover,QSpinBox:hover {{ border-color:#3A5660; }}
QLineEdit:focus,QTextEdit:focus,QSpinBox:focus {{ border:1px solid {COLOR_ACCENT}; background:{COLOR_PANEL_RAISED}; }}
QPushButton {{ background:{COLOR_ACCENT}; color:#10201E; border:1px solid transparent; border-radius:11px; padding:9px 15px; font-weight:700; min-height:20px; }}
QPushButton:hover {{ background:{COLOR_ACCENT_HOVER}; }}
QPushButton:pressed {{ background:{COLOR_ACCENT_DIM}; }}
QPushButton:disabled {{ background:{COLOR_BORDER_SOFT}; color:{COLOR_TEXT_MUTED}; }}
QPushButton#Secondary {{ background:{COLOR_PANEL_ALT}; border:1px solid {COLOR_BORDER}; color:{COLOR_TEXT}; }}
QPushButton#Secondary:hover {{ background:{COLOR_PANEL_RAISED}; border-color:{COLOR_ACCENT_DIM}; color:{COLOR_ACCENT}; }}
QPushButton#Secondary:checked {{ background:{COLOR_ACCENT_SOFT}; border-color:{COLOR_ACCENT}; color:{COLOR_ACCENT}; }}
QPushButton#Ghost {{ background:transparent; border:1px solid {COLOR_BORDER}; color:{COLOR_TEXT_DIM}; }}
QPushButton#Ghost:hover {{ background:{COLOR_PANEL_ALT}; color:{COLOR_TEXT}; }}
QPushButton#Danger {{ background:{COLOR_DANGER}; color:#271212; }}
QPushButton#Danger:hover {{ background:{COLOR_DANGER_HOVER}; }}
QPushButton#IconButton {{ background:{COLOR_PANEL_ALT}; border:1px solid {COLOR_BORDER}; color:{COLOR_TEXT_DIM}; border-radius:12px; padding:0; font-size:16px; font-weight:600; min-height:0; }}
QPushButton#IconButton:hover {{ background:{COLOR_PANEL_RAISED}; border-color:{COLOR_ACCENT_DIM}; color:{COLOR_ACCENT}; }}
QPushButton#IconButton:checked {{ background:{COLOR_ACCENT_SOFT}; border-color:{COLOR_ACCENT}; color:{COLOR_ACCENT}; }}
QLabel#DateDivider {{ color:{COLOR_TEXT_DIM}; background:{COLOR_PANEL_ALT}; border:1px solid {COLOR_BORDER}; border-radius:12px; padding:5px 16px; font-size:11px; font-weight:700; }}
QListWidget {{ background:transparent; border:none; outline:none; padding:4px 0; }}
QListWidget::item {{ padding:0px; margin:2px 0px; border-radius:12px; border:1px solid transparent; }}
QListWidget::item:selected {{ background:transparent; border:1px solid {COLOR_ACCENT_DIM}; }}
QListWidget::item:hover {{ background:{COLOR_PANEL_ALT}; }}
QLabel#Title {{ font-size:22px; font-weight:800; color:{COLOR_TEXT}; }}
QLabel#AccentTitle {{ font-size:22px; font-weight:800; color:{COLOR_ACCENT}; }}
QLabel#Subtitle {{ color:{COLOR_TEXT_DIM}; font-size:12px; }}
QLabel#SectionHeader {{ color:{COLOR_TEXT_DIM}; font-size:10px; font-weight:800; letter-spacing:1px; }}
QScrollArea {{ border:none; background:transparent; }}
QScrollBar:vertical {{ background:transparent; width:8px; margin:4px 2px; }}
QScrollBar::handle:vertical {{ background:#314A54; border-radius:4px; min-height:28px; }}
QScrollBar::handle:vertical:hover {{ background:{COLOR_ACCENT_DIM}; }}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{ height:0px; }}
QTabWidget::pane {{ background:{COLOR_PANEL}; border:1px solid {COLOR_BORDER}; border-radius:12px; top:-1px; }}
QTabBar::tab {{ background:{COLOR_PANEL_ALT}; padding:9px 16px; margin-right:3px; border:1px solid transparent; border-top-left-radius:9px; border-top-right-radius:9px; color:{COLOR_TEXT_DIM}; }}
QTabBar::tab:hover {{ color:{COLOR_TEXT}; background:{COLOR_PANEL_RAISED}; }}
QTabBar::tab:selected {{ background:{COLOR_ACCENT_SOFT}; border:1px solid {COLOR_ACCENT_DIM}; color:{COLOR_ACCENT}; }}
QTableWidget {{ background:{COLOR_PANEL_ALT}; border:1px solid {COLOR_BORDER}; border-radius:11px; gridline-color:{COLOR_BORDER_SOFT}; alternate-background-color:{COLOR_PANEL_SOFT}; }}
QHeaderView::section {{ background:{COLOR_PANEL}; color:{COLOR_TEXT_DIM}; padding:8px; border:none; border-bottom:1px solid {COLOR_BORDER}; font-weight:700; }}
QToolTip {{ background:{COLOR_PANEL_RAISED}; color:{COLOR_TEXT}; border:1px solid {COLOR_BORDER}; padding:6px 8px; border-radius:7px; }}
/* Safety net: never let Qt auto-draw its native dropdown-arrow indicator on
   buttons that carry a QMenu. Any button whose own label already includes an
   icon/glyph would otherwise show two arrow-like marks side by side. */
QPushButton::menu-indicator {{ image:none; width:0px; height:0px; }}
"""
