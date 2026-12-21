"""Application stylesheet generated from palette tokens."""
from __future__ import annotations

from PySide6.QtGui import QColor

from novatube.ui.themes.palette import Palette


def rgba(hex_color: str, alpha: float) -> str:
    c = QColor(hex_color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {max(0, min(255, int(alpha * 255)))})"


def build_stylesheet(p: Palette, intensity: float, ui_family: str, display_family: str) -> str:
    accent_soft = rgba(p.accent, 0.16 * intensity if p.dark else 0.10 * intensity)
    accent_line = rgba(p.accent, min(1.0, 0.55 * intensity))
    hover = p.card_hover
    return f"""
* {{ outline: none; }}
QWidget {{ color: {p.text}; font-family: "{ui_family}"; }}
QMainWindow, QWidget#Root, QWidget#Content, QStackedWidget#PageStack {{ background: {p.bg}; }}
QWidget#Page, QWidget#PageBody {{ background: {p.bg}; }}
QFrame#TopBar {{ background: {p.bg_deep}; }}
QFrame#Sidebar {{ background: {p.bg_deep}; border-right: 1px solid {p.border if not p.dark else "#16181D"}; }}
QToolTip {{ background: {p.elevated}; color: {p.text}; border: 1px solid {p.border_strong};
            border-radius: 6px; padding: 5px 8px; font-size: 12px; }}

QScrollArea, QScrollArea > QWidget > QWidget#PageBody {{ background: {p.bg}; border: none; }}
QScrollArea[transparent="true"], QScrollArea[transparent="true"] > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 11px; margin: 3px 2px 3px 0; }}
QScrollBar::handle:vertical {{ background: {p.scrollbar}; border-radius: 4px; min-height: 36px; }}
QScrollBar::handle:vertical:hover {{ background: {p.text_muted}; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 0 3px 2px 3px; }}
QScrollBar::handle:horizontal {{ background: {p.scrollbar}; border-radius: 4px; min-width: 36px; }}
QScrollBar::handle:horizontal:hover {{ background: {p.text_muted}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; background: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

QLabel {{ background: transparent; }}
QLabel[role="h1"] {{ font-family: "{display_family}"; font-size: 30px; font-weight: 800; font-style: italic; }}
QLabel[role="h2"] {{ font-size: 21px; font-weight: 700; }}
QLabel[role="h3"] {{ font-size: 17px; font-weight: 700; }}
QLabel[role="title"] {{ font-size: 15px; font-weight: 600; }}
QLabel[role="secondary"] {{ color: {p.text_secondary}; }}
QLabel[role="muted"] {{ color: {p.text_muted}; }}
QLabel[role="accent"] {{ color: {p.accent_fg}; font-weight: 600; }}
QLabel[role="caps"] {{ color: {p.text_muted}; font-size: 12px; font-weight: 700; }}
QLabel[role="error"] {{ color: {p.danger}; }}
QLabel[role="success"] {{ color: {p.success}; }}
QLabel a {{ color: {p.accent_fg}; }}

QPushButton {{ background: {p.card}; color: {p.text}; border: 1px solid {p.border}; border-radius: 17px;
              padding: 8px 16px; min-height: 20px; font-size: 14px; font-weight: 600; }}
QPushButton:hover {{ background: {hover}; border-color: {p.border_strong}; }}
QPushButton:pressed {{ background: {p.surface}; }}
QPushButton:disabled {{ color: {p.text_muted}; background: {p.surface}; border-color: {p.border}; }}
QPushButton:checked {{ background: {accent_soft}; border-color: {accent_line}; color: {p.text}; }}
QPushButton[variant="primary"] {{ color: {p.on_accent}; border: 1px solid {p.accent_hover};
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {p.accent_hover}, stop:1 {p.accent_pressed}); }}
QPushButton[variant="primary"]:hover {{ background: {p.accent_hover}; }}
QPushButton[variant="primary"]:pressed {{ background: {p.accent_pressed}; }}
QPushButton[variant="primary"]:disabled {{ background: {rgba(p.accent, 0.35)}; color: {rgba(p.on_accent, 0.7)}; border-color: transparent; }}
QPushButton[variant="outline"] {{ background: transparent; border: 1px solid {p.border_strong}; }}
QPushButton[variant="outline"]:hover {{ background: {hover}; }}
QPushButton[variant="outline-accent"] {{ background: transparent; border: 1px solid {accent_line}; }}
QPushButton[variant="outline-accent"]:hover {{ background: {accent_soft}; border-color: {p.accent}; }}
QPushButton[variant="ghost"] {{ background: transparent; border: 1px solid transparent; color: {p.text_secondary}; }}
QPushButton[variant="ghost"]:hover {{ background: {hover}; color: {p.text}; }}
QPushButton[variant="ghost"]:checked {{ background: {accent_soft}; color: {p.text}; }}
QPushButton[variant="link"] {{ background: transparent; border: none; color: {p.accent_fg}; padding: 4px 6px; }}
QPushButton[variant="link"]:hover {{ text-decoration: underline; }}
QPushButton[variant="danger"] {{ background: transparent; border: 1px solid {rgba(p.danger, 0.6)}; color: {p.danger}; }}
QPushButton[variant="danger"]:hover {{ background: {rgba(p.danger, 0.12)}; }}
QPushButton[variant="chip"] {{ background: {p.card}; border: 1px solid {p.border}; border-radius: 14px;
    padding: 5px 13px; min-height: 18px; font-size: 13px; font-weight: 600; color: {p.text_secondary}; }}
QPushButton[variant="chip"]:hover {{ color: {p.text}; background: {hover}; }}
QPushButton[variant="chip"]:checked {{ color: {p.on_accent}; background: {p.accent}; border-color: {p.accent}; }}
QPushButton[sz="sm"] {{ padding: 5px 12px; min-height: 18px; border-radius: 14px; font-size: 13px; }}
QPushButton[sz="lg"] {{ padding: 10px 22px; min-height: 24px; border-radius: 22px; font-size: 16px; }}

QToolButton {{ background: transparent; border: none; border-radius: 10px; padding: 0; }}
QToolButton:hover {{ background: {hover}; }}
QToolButton:pressed {{ background: {p.surface}; }}
QToolButton:checked {{ background: {accent_soft}; }}
QToolButton:disabled {{ background: transparent; }}
QToolButton[shape="circle"] {{ border-radius: 17px; }}
QToolButton[flat="true"]:hover {{ background: transparent; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QKeySequenceEdit {{
    background: {p.input_bg}; border: 1px solid {p.border_strong}; border-radius: 10px; padding: 7px 10px;
    selection-background-color: {p.accent}; selection-color: {p.on_accent}; font-size: 14px; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {p.accent}; }}
QLineEdit:disabled {{ color: {p.text_muted}; }}
QLineEdit#SearchInput {{ background: transparent; border: none; padding: 0 2px; font-size: 15px; }}
QFrame#SearchBox {{ background: {p.input_bg}; border: 1px solid {p.border_strong}; border-radius: 22px; }}
QFrame#SearchBox[focused="true"] {{ border: 1px solid {p.accent}; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0; border: none; }}

QTextBrowser {{ background: transparent; border: none; selection-background-color: {p.accent}; }}
QListView#SearchPopup {{ background: {p.elevated}; border: 1px solid {p.border_strong}; border-radius: 8px; padding: 6px;
    font-size: 15px; outline: none; }}
QListView#SearchPopup::item {{ padding: 7px 8px; border-radius: 8px; color: {p.text}; }}
QListView#SearchPopup::item:selected, QListView#SearchPopup::item:hover {{ background: {hover}; color: {p.text}; }}

QComboBox {{ background: {p.input_bg}; border: 1px solid {p.border_strong}; border-radius: 10px;
            padding: 6px 30px 6px 10px; font-size: 14px; min-height: 20px; }}
QComboBox:hover {{ border-color: {p.text_muted}; }}
QComboBox:focus {{ border-color: {p.accent}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: none; width: 0; height: 0; }}
QComboBox QAbstractItemView {{ background: {p.elevated}; border: 1px solid {p.border_strong}; border-radius: 8px;
    padding: 4px; selection-background-color: {hover}; selection-color: {p.text}; outline: none; }}

QMenu {{ background: {p.elevated}; border: 1px solid {p.border_strong}; border-radius: 12px; padding: 6px; }}
QMenu::item {{ padding: 8px 18px 8px 10px; border-radius: 8px; font-size: 14px; color: {p.text}; }}
QMenu::item:selected {{ background: {hover}; }}
QMenu::item:disabled {{ color: {p.text_muted}; }}
QMenu::separator {{ height: 1px; background: {p.border}; margin: 5px 8px; }}
QMenu::icon {{ padding-left: 8px; }}
QMenu::indicator {{ width: 14px; height: 14px; padding-left: 6px; }}

QCheckBox {{ spacing: 8px; font-size: 14px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {p.border_strong}; background: {p.input_bg}; }}
QCheckBox::indicator:checked {{ background: {p.accent}; border-color: {p.accent}; }}
QRadioButton {{ spacing: 8px; font-size: 14px; }}
QRadioButton::indicator {{ width: 16px; height: 16px; border-radius: 9px; border: 1px solid {p.border_strong}; background: {p.input_bg}; }}
QRadioButton::indicator:checked {{ background: {p.accent}; border: 4px solid {p.input_bg}; outline: 1px solid {p.accent}; }}

QSlider::groove:horizontal {{ height: 4px; background: {p.border_strong}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {p.accent}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {"#FFFFFF" if p.dark else p.accent}; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }}

QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ border-radius: 10px; padding: 8px 10px; color: {p.text_secondary}; }}
QListWidget::item:hover {{ background: {hover}; color: {p.text}; }}
QListWidget::item:selected {{ background: {accent_soft}; color: {p.text}; }}

QProgressBar {{ background: {p.border}; border: none; border-radius: 4px; height: 8px; text-align: center; }}
QProgressBar::chunk {{ background: {p.accent}; border-radius: 4px; }}

QDialog {{ background: {p.surface}; }}
QFrame[card="true"] {{ background: {p.card}; border: 1px solid {p.border}; border-radius: 14px; }}
QFrame[panel="true"] {{ background: {p.surface}; border: 1px solid {p.border}; border-radius: 14px; }}
QFrame#Popover {{ background: {p.elevated}; border: 1px solid {p.border_strong}; border-radius: 14px; }}
QFrame#Divider {{ background: {p.border}; max-height: 1px; min-height: 1px; border: none; }}
QFrame#Banner {{ background: {rgba(p.warning, 0.12)}; border: 1px solid {rgba(p.warning, 0.45)}; border-radius: 12px; }}
QFrame#Banner[kind="error"] {{ background: {rgba(p.danger, 0.10)}; border-color: {rgba(p.danger, 0.45)}; }}
QFrame#Banner[kind="info"] {{ background: {accent_soft}; border-color: {accent_line}; }}
QFrame#Toast {{ background: {p.elevated}; border: 1px solid {p.border_strong}; border-radius: 12px; }}
QFrame#Description {{ background: {p.surface}; border: 1px solid {p.border}; border-radius: 14px; }}
QFrame#SettingsRow {{ background: transparent; border-bottom: 1px solid {p.border}; }}
"""
