"""Design tokens and the QSS shared by the whole interface."""

from enum import StrEnum
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication, QFrame, QLabel

# ``border`` only separates areas; ``control`` outlines what can be used, with a
# contrast of at least 3:1 against the surfaces.
LIGHT_COLORS = {
    "background": "#F1F1EF",
    "surface": "#FFFFFF",
    "surface_alt": "#E9E9E6",
    "console": "#F7F7F5",
    "primary": "#1D4F7C",
    "primary_hover": "#163D61",
    "primary_soft": "#DCE8F2",
    "text_primary": "#1C1D1F",
    "text_secondary": "#5C5F66",
    "border": "#D3D3CF",
    "control": "#85878C",
    "disabled": "#9B9DA1",
    "success": "#1B6B41",
    "warning": "#7A4D05",
    "danger": "#A32A35",
    "danger_soft": "#F8E6E7",
    "on_primary": "#FFFFFF",
}
DARK_COLORS = {
    "background": "#202225",
    "surface": "#17191C",
    "surface_alt": "#2B2E32",
    "console": "#121416",
    "primary": "#93C0E8",
    "primary_hover": "#B3D3F0",
    "primary_soft": "#24384A",
    "text_primary": "#E9EAEC",
    "text_secondary": "#B4B7BD",
    "border": "#383B40",
    "control": "#777B82",
    "disabled": "#6E7278",
    "success": "#83CDA3",
    "warning": "#E5B968",
    "danger": "#F0A0A6",
    "danger_soft": "#42282B",
    "on_primary": "#17191C",
}


class Theme(StrEnum):
    LIGHT = "light"
    DARK = "dark"


PALETTES = {Theme.LIGHT: LIGHT_COLORS, Theme.DARK: DARK_COLORS}
FONT_FAMILY = "Segoe UI"
MONO_FAMILIES = ("Cascadia Mono", "Consolas", "DejaVu Sans Mono", "monospace")
# Points, so the text follows the scale of the system. Nothing goes below 9.
TYPE_SIZE = {"small": 9, "body": 10, "heading": 11}
SPACE = {"xs": 4, "sm": 8, "inner": 12, "md": 16, "lg": 24}
RADIUS = 3
ICONS_DIRECTORY = Path(__file__).resolve().parent / "resources" / "icons"
CONTROL = {"field": 30, "button": 30, "navigation": 38, "row": 28}
SIDE_PANEL_WIDTH = 296
WINDOW_SIZE = (1200, 760)
WINDOW_MINIMUM = (720, 480)


def mono_font(size=TYPE_SIZE["body"]):
    """Font of codes, times and numbers, which line up in columns."""
    font = QFont(list(MONO_FAMILIES), size)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


def stylesheet(theme=Theme.LIGHT):
    """Return the complete theme; screens never set local styles."""
    c = PALETTES[Theme(theme)]
    name = Theme(theme).value
    arrow = (ICONS_DIRECTORY / f"arrow-{name}.svg").as_posix()
    arrow_up = (ICONS_DIRECTORY / f"arrow-up-{name}.svg").as_posix()
    check = (ICONS_DIRECTORY / f"check-{name}.svg").as_posix()
    mono = ", ".join(f'"{family}"' for family in MONO_FAMILIES)
    return f"""
    QWidget {{
        color: {c["text_primary"]};
        font-family: "{FONT_FAMILY}";
        font-size: {TYPE_SIZE["body"]}pt;
    }}
    QMainWindow, QDialog, QWidget#shell, QScrollArea, QStackedWidget {{
        background: {c["surface"]}; border: none;
    }}
    QWidget#page {{ background: {c["surface"]}; }}
    QWidget#side {{
        background: {c["background"]}; border-right: 1px solid {c["border"]};
    }}
    QFrame#line {{ background: {c["border"]}; border: none; }}
    QSplitter::handle {{
        background: {c["surface"]}; border-top: 1px solid {c["border"]};
    }}
    QSplitter::handle:hover {{ background: {c["primary_soft"]}; }}

    QLabel {{ background: transparent; border: none; }}
    QLabel[role="heading"] {{ font-size: {TYPE_SIZE["heading"]}pt; font-weight: 600; }}
    QLabel[role="section"] {{ font-weight: 600; }}
    QLabel[role="muted"] {{
        color: {c["text_secondary"]}; font-size: {TYPE_SIZE["small"]}pt;
    }}
    QLabel[role="neutral"], QLabel[role="info"] {{ color: {c["text_secondary"]}; }}
    QLabel[role="error"] {{ color: {c["danger"]}; }}
    QLabel[role="warning"] {{ color: {c["warning"]}; }}
    QLabel[role="success"] {{ color: {c["success"]}; }}
    QLabel[mono="true"] {{ font-family: {mono}; }}

    QStatusBar {{
        background: {c["background"]}; border-top: 1px solid {c["border"]};
    }}
    QStatusBar::item {{ border: none; }}
    QStatusBar QLabel {{ font-size: {TYPE_SIZE["small"]}pt; }}

    QLineEdit, QComboBox, QAbstractSpinBox {{
        background: {c["surface"]}; border: 1px solid {c["control"]};
        border-radius: {RADIUS}px; padding: 0 {SPACE["sm"]}px;
        selection-background-color: {c["primary"]};
        selection-color: {c["on_primary"]};
    }}
    QLineEdit {{ placeholder-text-color: {c["text_secondary"]}; }}
    QAbstractSpinBox {{ font-family: {mono}; }}
    QLineEdit:hover, QComboBox:hover, QAbstractSpinBox:hover {{
        border-color: {c["text_secondary"]};
    }}
    QLineEdit:focus, QComboBox:focus, QAbstractSpinBox:focus {{
        border: 2px solid {c["primary"]};
    }}
    QLineEdit:disabled, QComboBox:disabled, QAbstractSpinBox:disabled {{
        background: transparent; color: {c["disabled"]};
        border-color: {c["border"]};
    }}
    QComboBox::drop-down {{ border: none; width: 26px; }}
    QComboBox::down-arrow {{ image: url("{arrow}"); width: 14px; height: 14px; }}
    QComboBox QAbstractItemView {{
        background: {c["surface"]}; border: 1px solid {c["control"]};
        selection-background-color: {c["primary_soft"]};
        selection-color: {c["text_primary"]};
    }}
    QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
        border: none; width: 20px;
    }}
    QAbstractSpinBox::up-arrow {{
        image: url("{arrow_up}"); width: 12px; height: 12px;
    }}
    QAbstractSpinBox::down-arrow {{
        image: url("{arrow}"); width: 12px; height: 12px;
    }}

    QCheckBox {{ spacing: {SPACE["sm"]}px; min-height: 24px; }}
    QCheckBox::indicator {{
        width: 14px; height: 14px; border-radius: 2px;
        border: 1px solid {c["control"]}; background: {c["surface"]};
    }}
    QCheckBox::indicator:hover {{ border-color: {c["text_secondary"]}; }}
    QCheckBox::indicator:checked {{
        border-color: {c["primary"]}; background: {c["primary"]};
        image: url("{check}");
    }}
    QCheckBox:focus {{ color: {c["primary"]}; text-decoration: underline; }}
    QCheckBox::indicator:focus {{ border: 2px solid {c["primary"]}; }}
    QCheckBox:disabled {{ color: {c["disabled"]}; }}
    QCheckBox::indicator:disabled {{ border-color: {c["border"]}; }}
    QCheckBox::indicator:checked:disabled {{ background: {c["disabled"]}; }}

    QPushButton {{
        background: {c["surface"]}; border: 1px solid {c["control"]};
        border-radius: {RADIUS}px; padding: 0 14px;
    }}
    QPushButton:hover {{
        background: {c["surface_alt"]}; border-color: {c["text_secondary"]};
    }}
    QPushButton:pressed {{ background: {c["border"]}; }}
    QPushButton:focus {{ border: 2px solid {c["primary"]}; padding: 0 13px; }}
    QPushButton[role="primary"] {{
        background: {c["primary"]}; color: {c["on_primary"]};
        border-color: {c["primary"]}; font-weight: 600;
    }}
    QPushButton[role="primary"]:hover, QPushButton[role="primary"]:pressed {{
        background: {c["primary_hover"]}; border-color: {c["primary_hover"]};
    }}
    QPushButton[role="primary"]:focus {{ border: 2px solid {c["text_primary"]}; }}
    QPushButton[role="danger"] {{
        color: {c["danger"]}; border-color: {c["danger"]};
    }}
    QPushButton[role="danger"]:hover, QPushButton[role="danger"]:pressed {{
        background: {c["danger_soft"]};
    }}
    QPushButton[role="danger"]:focus {{ border: 2px solid {c["danger"]}; }}
    QPushButton:disabled, QPushButton[role="primary"]:disabled,
    QPushButton[role="danger"]:disabled {{
        background: transparent; color: {c["disabled"]};
        border: 1px solid {c["border"]};
    }}

    QFrame#navigation {{
        background: {c["background"]}; border: none;
        border-bottom: 1px solid {c["border"]};
    }}
    QPushButton[role="tab"], QPushButton[role="flat"] {{
        background: transparent; border: 1px solid transparent; border-radius: 0;
        border-bottom-width: 2px;
    }}
    QPushButton[role="tab"]:hover, QPushButton[role="flat"]:hover {{
        background: {c["surface_alt"]};
    }}
    QPushButton[role="tab"]:checked {{
        background: {c["surface"]}; border-left-color: {c["border"]};
        border-right-color: {c["border"]}; border-bottom-color: {c["primary"]};
    }}
    QPushButton[role="tab"]:focus, QPushButton[role="flat"]:focus {{
        border: 2px solid {c["primary"]};
    }}

    QFrame#dropzone {{
        background: {c["surface"]}; border: 2px dashed {c["control"]};
        border-radius: {RADIUS}px;
    }}
    QFrame#dropzone[filled="true"] {{ border: 1px solid {c["control"]}; }}
    QFrame#dropzone:hover {{ border-color: {c["text_secondary"]}; }}
    QFrame#dropzone:focus {{ border: 2px solid {c["primary"]}; }}
    QFrame#dropzone[dragging="true"] {{
        background: {c["primary_soft"]}; border: 2px solid {c["primary"]};
    }}
    QFrame#dropzone:disabled {{
        background: transparent; border-color: {c["border"]};
    }}
    QFrame#dropzone QLabel:disabled {{ color: {c["disabled"]}; }}

    QTableView {{
        background: {c["surface"]}; border: 1px solid {c["surface"]};
        selection-background-color: {c["primary_soft"]};
        selection-color: {c["text_primary"]};
    }}
    QTableView::item {{
        padding: 0 9px; border-bottom: 1px solid {c["surface_alt"]};
    }}
    QTableView::item:hover, QTableView::item:focus {{
        background: {c["surface"]};
    }}
    QTableView::item:selected {{
        background: {c["primary_soft"]}; color: {c["text_primary"]};
    }}
    QHeaderView, QHeaderView::section {{
        background: {c["background"]}; color: {c["text_secondary"]};
    }}
    QHeaderView::section {{
        border: none; border-bottom: 1px solid {c["border"]};
        padding: 5px {SPACE["inner"]}px; font-size: {TYPE_SIZE["small"]}pt;
    }}
    QTableCornerButton::section {{ background: {c["background"]}; border: none; }}
    QPlainTextEdit#console {{
        background: {c["console"]}; border: 1px solid {c["console"]};
        border-top-color: {c["border"]};
        padding: {SPACE["xs"]}px {SPACE["sm"]}px;
        font-family: {mono}; font-size: {TYPE_SIZE["small"]}pt;
        placeholder-text-color: {c["text_secondary"]};
        selection-background-color: {c["primary"]};
        selection-color: {c["on_primary"]};
    }}
    QTableView:focus {{ border: 1px solid {c["primary"]}; }}
    QPlainTextEdit#console:focus {{ border: 1px solid {c["primary"]}; }}

    QProgressBar {{
        border: none; background: {c["surface_alt"]};
        min-height: 6px; max-height: 6px;
    }}
    QProgressBar::chunk {{ background: {c["primary"]}; }}

    QScrollBar {{ background: transparent; border: none; }}
    QScrollBar:vertical {{ width: 12px; }}
    QScrollBar:horizontal {{ height: 12px; }}
    QScrollBar::handle {{
        background: {c["control"]}; border-radius: 3px; margin: 3px;
    }}
    QScrollBar::handle:vertical {{ min-height: 28px; }}
    QScrollBar::handle:horizontal {{ min-width: 28px; }}
    QScrollBar::handle:hover {{ background: {c["text_secondary"]}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QToolTip {{
        color: {c["text_primary"]}; background: {c["surface"]};
        border: 1px solid {c["control"]}; padding: {SPACE["xs"]}px;
    }}
    """


def apply_theme(app: QApplication, theme=Theme.LIGHT):
    c = PALETTES[Theme(theme)]
    app.setStyle("Fusion")
    app.setFont(QFont(FONT_FAMILY, TYPE_SIZE["body"]))
    palette = QPalette()
    for role, token in (
        (QPalette.ColorRole.Window, "background"),
        (QPalette.ColorRole.WindowText, "text_primary"),
        (QPalette.ColorRole.Base, "surface"),
        (QPalette.ColorRole.AlternateBase, "surface_alt"),
        (QPalette.ColorRole.Text, "text_primary"),
        (QPalette.ColorRole.Button, "surface"),
        (QPalette.ColorRole.ButtonText, "text_primary"),
        (QPalette.ColorRole.Highlight, "primary"),
        (QPalette.ColorRole.HighlightedText, "on_primary"),
        (QPalette.ColorRole.ToolTipBase, "surface"),
        (QPalette.ColorRole.ToolTipText, "text_primary"),
        (QPalette.ColorRole.PlaceholderText, "text_secondary"),
        (QPalette.ColorRole.Link, "primary"),
    ):
        palette.setColor(role, QColor(c[token]))
    app.setPalette(palette)
    app.setStyleSheet(stylesheet(theme))


class ThemeManager(QObject):
    """Theme preference of the whole window; settings can be injected in tests."""

    changed = Signal()

    def __init__(self, app: QApplication, settings=None):
        super().__init__(app)
        self.app = app
        self.settings = (
            settings if settings is not None else QSettings("Cotejo", "Cotejo")
        )
        try:
            saved = str(self.settings.value("appearance/theme", "light"))
            self.current = Theme(saved)
        except ValueError, TypeError:
            self.current = Theme.LIGHT
        apply_theme(self.app, self.current)

    @property
    def colors(self):
        return PALETTES[self.current]

    def set_theme(self, theme):
        self.current = Theme(theme)
        apply_theme(self.app, self.current)
        self.settings.setValue("appearance/theme", self.current.value)
        self.settings.sync()
        self.changed.emit()

    def toggle(self):
        self.set_theme(Theme.DARK if self.current == Theme.LIGHT else Theme.LIGHT)


def label(text, role="body", *, wrap=True):
    widget = QLabel(text)
    widget.setProperty("role", role)
    widget.setWordWrap(wrap)
    return widget


def line(*, vertical=False):
    """A hairline between two areas."""
    widget = QFrame()
    widget.setObjectName("line")
    if vertical:
        widget.setFixedWidth(1)
    else:
        widget.setFixedHeight(1)
    return widget


def restyle(widget):
    """Apply the QSS again after a dynamic property changes."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def set_message(widget: QLabel, text: str = "", role: str = "neutral"):
    """Update a message and its semantic role.

    Empty messages always return to the neutral role.
    """
    widget.setText(text)
    widget.setProperty("role", role if text else "neutral")
    restyle(widget)
