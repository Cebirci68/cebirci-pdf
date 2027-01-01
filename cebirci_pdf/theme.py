"""Cebirci PDF için modern koyu ve açık temalar, QPalette ve QSS kuralları."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QStandardPaths
from PyQt6.QtGui import QColor, QPalette

from .icons import svg_markup

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#0f1115",
        "surface": "#161a21",
        "surface_alt": "#1e232c",
        "surface_hover": "#252b36",
        "border": "#2a303b",
        "text": "#e6e9ef",
        "text_muted": "#8b94a5",
        "accent": "#4c8dff",
        "accent_hover": "#3b7cf0",
        "accent_soft": "rgba(76, 141, 255, 0.16)",
        "canvas_bg": "#0b0d11",
        "edit": "#34d399",
        "edit_soft": "rgba(52, 211, 153, 0.14)",
        "danger": "#f05252",
        "icon": "#c3cad6",
        "icon_on": "#8ab4ff",
        "icon_disabled": "#4a5160",
        "indicator_bg": "rgba(15, 17, 21, 0.85)",
    },
    "light": {
        "bg": "#f5f7fa",
        "surface": "#ffffff",
        "surface_alt": "#eef1f6",
        "surface_hover": "#e6eaf1",
        "border": "#dde2ea",
        "text": "#1b2230",
        "text_muted": "#667085",
        "accent": "#2f6fed",
        "accent_hover": "#245fd6",
        "accent_soft": "rgba(47, 111, 237, 0.12)",
        "canvas_bg": "#e8ebf0",
        "edit": "#0f9d58",
        "edit_soft": "rgba(15, 157, 88, 0.12)",
        "danger": "#dc2626",
        "icon": "#475467",
        "icon_on": "#2f6fed",
        "icon_disabled": "#b4bccb",
        "indicator_bg": "rgba(27, 34, 48, 0.85)",
    },
}

PRINT_DIALOG_DARK_COLORS: dict[str, str] = {
    "bg": "#2b2f36",
    "surface": "#343942",
    "surface_alt": "#252930",
    "surface_hover": "#404754",
    "border": "#4a5260",
    "text": "#f0f2f6",
    "text_muted": "#b2bac6",
    "accent": "#4c8dff",
    "accent_hover": "#3b7cf0",
    "accent_soft": "rgba(76, 141, 255, 0.22)",
    "canvas_bg": "#22262c",
    "edit": "#34d399",
    "edit_soft": "rgba(52, 211, 153, 0.18)",
    "danger": "#f87171",
    "icon": "#d4dae3",
    "icon_on": "#8ab4ff",
    "icon_disabled": "#666f7d",
    "indicator_bg": "rgba(34, 38, 44, 0.90)",
}


def colors(theme: str = "dark") -> dict[str, str]:
    """Tema renk sözlüğünü döner (bilinmeyen tema koyu temaya düşer)."""
    return THEMES.get(theme, THEMES["dark"])


def print_dialog_colors(theme: str = "dark") -> dict[str, str]:
    """Yazdırma penceresi renk paletini döner (koyu modda yumuşak koyu gri tonlar)."""
    if theme == "light":
        return THEMES["light"]
    return PRINT_DIALOG_DARK_COLORS


def build_palette(theme: str = "dark") -> QPalette:
    """Fusion stiliyle uyumlu tam QPalette oluşturur."""
    c = colors(theme)
    pal = QPalette()

    pairs = [
        (QPalette.ColorRole.Window, c["bg"]),
        (QPalette.ColorRole.WindowText, c["text"]),
        (QPalette.ColorRole.Base, c["surface_alt"]),
        (QPalette.ColorRole.AlternateBase, c["surface"]),
        (QPalette.ColorRole.Text, c["text"]),
        (QPalette.ColorRole.Button, c["surface_alt"]),
        (QPalette.ColorRole.ButtonText, c["text"]),
        (QPalette.ColorRole.ToolTipBase, c["surface"]),
        (QPalette.ColorRole.ToolTipText, c["text"]),
        (QPalette.ColorRole.Highlight, c["accent"]),
        (QPalette.ColorRole.HighlightedText, "#ffffff"),
        (QPalette.ColorRole.PlaceholderText, c["text_muted"]),
        (QPalette.ColorRole.Link, c["accent"]),
        (QPalette.ColorRole.BrightText, "#ffffff"),
        (QPalette.ColorRole.Mid, c["border"]),
        (QPalette.ColorRole.Dark, c["border"]),
        (QPalette.ColorRole.Shadow, c["border"]),
        (QPalette.ColorRole.Light, c["surface_hover"]),
        (QPalette.ColorRole.Midlight, c["surface_hover"]),
    ]
    for role, val in pairs:
        pal.setColor(role, QColor(val))

    muted = QColor(c["text_muted"])
    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        pal.setColor(QPalette.ColorGroup.Disabled, role, muted)

    return pal


def _qss_assets(theme: str, palette_override: dict[str, str] | None = None, ns: str | None = None) -> dict[str, str]:
    c = palette_override or colors(theme)
    cache_root = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)
    base_dir = Path(cache_root) if cache_root else (Path.home() / ".cache" / "cebirci-pdf")
    asset_dir = base_dir / "qss" / (ns or theme)
    asset_dir.mkdir(parents=True, exist_ok=True)

    check_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" '
        'fill="none" stroke="#ffffff" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="20 6 9 17 4 12"/></svg>'
    )
    radio_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 14 14">'
        '<circle cx="7" cy="7" r="3.4" fill="#ffffff"/></svg>'
    )

    specs = {
        "chevron_down": ("chevron-down.svg", svg_markup("chevron_down", color=c["text_muted"], size=16)),
        "chevron_up": ("chevron-up.svg", svg_markup("chevron_up", color=c["text_muted"], size=16)),
        "close": ("close.svg", svg_markup("close", color=c["text_muted"], size=14)),
        "check_white": ("check-white.svg", check_svg),
        "radio_dot": ("radio-dot.svg", radio_svg),
    }
    paths: dict[str, str] = {}
    for key, (fname, content) in specs.items():
        p = asset_dir / fname
        if not p.is_file() or p.read_text(encoding="utf-8") != content:
            p.write_text(content, encoding="utf-8")
        paths[key] = p.as_posix()
    return paths


def get_stylesheet(theme: str = "dark") -> str:
    """Hedeflenmiş, global QWidget kuralları içermeyen modern QSS döner."""
    c = colors(theme)
    a = _qss_assets(theme)

    return f"""
    QMainWindow, QDialog {{
        background-color: {c["bg"]};
    }}

    QToolTip {{
        background-color: {c["surface"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        border-radius: 6px;
        padding: 5px 8px;
    }}

    QToolBar#mainToolbar {{
        background-color: {c["surface"]};
        border: none;
        border-bottom: 1px solid {c["border"]};
        padding: 6px 10px;
        spacing: 4px;
    }}

    QToolBar#mainToolbar::separator {{
        background-color: {c["border"]};
        width: 1px;
        margin: 6px 6px;
    }}

    QWidget#toolGroup {{
        background-color: {c["surface_alt"]};
        border-radius: 10px;
    }}

    QToolButton {{
        background-color: transparent;
        color: {c["text"]};
        border: 1px solid transparent;
        border-radius: 8px;
        padding: 4px;
        font-weight: 500;
    }}

    QToolButton:hover {{
        background-color: {c["surface_hover"]};
    }}

    QToolButton:pressed {{
        border-color: {c["border"]};
    }}

    QToolButton:checked {{
        background-color: {c["accent_soft"]};
        color: {c["accent"]};
        border: 1px solid transparent;
    }}

    QToolButton::menu-indicator {{
        image: none;
        width: 0px;
    }}

    QToolButton#editToggleBtn {{
        background-color: {c["surface_alt"]};
        border: 1px solid {c["border"]};
        padding: 5px 12px;
        border-radius: 9px;
        font-weight: 600;
    }}

    QToolButton#editToggleBtn:hover {{
        background-color: {c["surface_hover"]};
    }}

    QToolButton#editToggleBtn:checked {{
        background-color: {c["edit_soft"]};
        color: {c["edit"]};
        border: 1px solid {c["edit"]};
    }}

    QPushButton {{
        background-color: {c["surface_alt"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        border-radius: 8px;
        padding: 6px 14px;
        font-weight: 500;
    }}

    QPushButton:hover {{
        background-color: {c["surface_hover"]};
    }}

    QPushButton:default {{
        background-color: {c["accent"]};
        color: #ffffff;
        border: none;
    }}

    QPushButton:default:hover {{
        background-color: {c["accent_hover"]};
    }}

    QPushButton#primaryBtn {{
        background-color: {c["accent"]};
        color: #ffffff;
        border: none;
        padding: 10px 22px;
        border-radius: 10px;
        font-size: 14px;
        font-weight: 600;
    }}

    QPushButton#primaryBtn:hover {{
        background-color: {c["accent_hover"]};
    }}

    QPushButton#linkBtn {{
        background-color: transparent;
        border: none;
        color: {c["accent"]};
        padding: 2px 4px;
    }}

    QPushButton#linkBtn:hover {{
        text-decoration: underline;
    }}

    QLineEdit, QAbstractSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{
        background-color: {c["surface_alt"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        border-radius: 8px;
        padding: 4px 8px;
        selection-background-color: {c["accent"]};
        selection-color: #ffffff;
    }}

    QLineEdit:focus, QAbstractSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{
        border-color: {c["accent"]};
    }}

    QComboBox {{
        padding-right: 26px;
    }}

    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: center right;
        width: 22px;
        border: none;
        background: transparent;
    }}

    QComboBox::down-arrow {{
        image: url("{a["chevron_down"]}");
        width: 12px;
        height: 12px;
    }}

    QComboBox QAbstractItemView {{
        background-color: {c["surface"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        border-radius: 8px;
        padding: 4px;
        selection-background-color: {c["accent_soft"]};
        selection-color: {c["text"]};
        outline: none;
    }}

    QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
        border: none;
        background: transparent;
        width: 18px;
    }}

    QAbstractSpinBox::up-arrow {{
        image: url("{a["chevron_up"]}");
        width: 10px;
        height: 10px;
    }}

    QAbstractSpinBox::down-arrow {{
        image: url("{a["chevron_down"]}");
        width: 10px;
        height: 10px;
    }}

    QComboBox#toolbarCombo, QLineEdit#pageInput {{
        background-color: transparent;
        border: 1px solid transparent;
    }}

    QComboBox#toolbarCombo:hover, QLineEdit#pageInput:hover {{
        background-color: {c["surface_hover"]};
    }}

    QComboBox#toolbarCombo:focus, QLineEdit#pageInput:focus {{
        border-color: {c["accent"]};
        background-color: {c["surface_alt"]};
    }}

    QCheckBox, QRadioButton {{
        spacing: 8px;
        color: {c["text"]};
        padding: 2px 0;
    }}

    QCheckBox:disabled, QRadioButton:disabled {{
        color: {c["text_muted"]};
    }}

    QCheckBox::indicator {{
        width: 17px;
        height: 17px;
        border-radius: 5px;
        border: 1.5px solid {c["border"]};
        background-color: {c["surface_alt"]};
    }}

    QCheckBox::indicator:hover {{
        border-color: {c["accent"]};
    }}

    QCheckBox::indicator:checked {{
        background-color: {c["accent"]};
        border-color: {c["accent"]};
        image: url("{a["check_white"]}");
    }}

    QCheckBox::indicator:disabled {{
        opacity: 0.5;
        border-color: {c["border"]};
    }}

    QRadioButton::indicator {{
        width: 17px;
        height: 17px;
        border-radius: 9px;
        border: 1.5px solid {c["border"]};
        background-color: {c["surface_alt"]};
    }}

    QRadioButton::indicator:hover {{
        border-color: {c["accent"]};
    }}

    QRadioButton::indicator:checked {{
        background-color: {c["accent"]};
        border-color: {c["accent"]};
        image: url("{a["radio_dot"]}");
    }}

    QToolButton#tabSidebarToggleBtn {{
        background-color: {c["surface_alt"]};
        border: 1px solid {c["border"]};
        border-radius: 7px;
        padding: 5px;
        margin: 3px 6px 2px 6px;
    }}

    QToolButton#tabSidebarToggleBtn:hover {{
        background-color: {c["surface_hover"]};
        border-color: {c["accent"]};
    }}

    QToolButton#tabSidebarToggleBtn:checked {{
        background-color: {c["accent_soft"]};
        border: 1px solid {c["accent"]};
    }}

    QTabWidget#docTabs {{
        background-color: {c["surface"]};
    }}

    QTabWidget#docTabs::pane {{
        border: none;
    }}

    QTabBar#docTabBar {{
        background-color: {c["surface"]};
    }}

    QTabBar#docTabBar::tab {{
        background-color: transparent;
        color: {c["text_muted"]};
        padding: 7px 10px 7px 14px;
        margin: 5px 2px 0 2px;
        border: 1px solid transparent;
        border-bottom: none;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        min-width: 120px;
        max-width: 240px;
    }}

    QTabBar#docTabBar::tab:selected {{
        background-color: {c["bg"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        border-bottom: none;
        font-weight: 600;
    }}

    QTabBar#docTabBar::tab:hover:!selected {{
        background-color: {c["surface_hover"]};
        color: {c["text"]};
    }}

    QTabBar#docTabBar::close-button {{
        image: url("{a["close"]}");
        subcontrol-position: right;
        margin: 2px;
        padding: 2px;
        border-radius: 4px;
    }}

    QTabBar#docTabBar::close-button:hover {{
        background-color: {c["surface_hover"]};
    }}

    QWidget#pdfSidebar {{
        background-color: {c["surface"]};
        border-right: 1px solid {c["border"]};
    }}

    QTabWidget#sidebarTabs::pane {{
        border: none;
        border-top: 1px solid {c["border"]};
    }}

    QTabBar#sidebarTabBar::tab {{
        background-color: transparent;
        color: {c["text_muted"]};
        padding: 8px 6px;
        border: none;
        border-bottom: 2px solid transparent;
        min-width: 0px;
        font-size: 12px;
    }}

    QTabBar#sidebarTabBar::tab:selected {{
        color: {c["text"]};
        border-bottom: 2px solid {c["accent"]};
        font-weight: 600;
    }}

    QListWidget, QTreeWidget {{
        background-color: {c["surface"]};
        color: {c["text"]};
        border: none;
        outline: none;
    }}

    QTreeWidget::item, QListWidget::item {{
        padding: 4px;
        border-radius: 6px;
    }}

    QTreeWidget::item:selected, QListWidget::item:selected {{
        background-color: {c["accent_soft"]};
        color: {c["text"]};
    }}

    QListWidget#recentList {{
        background-color: transparent;
    }}

    QFrame#recentRow {{
        background-color: {c["surface"]};
        border: 1px solid {c["border"]};
        border-radius: 12px;
    }}

    QLabel#fileTile {{
        background-color: {c["accent_soft"]};
        border-radius: 10px;
    }}

    QFrame#dropZone {{
        border: 2px dashed {c["border"]};
        border-radius: 16px;
        background-color: {c["surface"]};
    }}

    QFrame#dropZone[dragActive="true"] {{
        border-color: {c["accent"]};
        background-color: {c["accent_soft"]};
    }}

    QLabel#heroTitle {{
        font-size: 30px;
        font-weight: 700;
    }}

    QLabel#sectionTitle {{
        font-size: 14px;
        font-weight: 600;
    }}

    QLabel#mutedLabel {{
        color: {c["text_muted"]};
        font-size: 12px;
    }}

    QLabel#kbd {{
        background-color: {c["surface_alt"]};
        border: 1px solid {c["border"]};
        border-radius: 5px;
        padding: 2px 7px;
        font-weight: 600;
    }}

    QWidget#editToolbar {{
        background-color: {c["surface"]};
        border-bottom: 1px solid {c["border"]};
    }}

    QWidget#editToolbar QToolButton {{
        padding: 4px 7px;
        font-size: 12px;
    }}

    QScrollArea#pdfScrollArea {{
        background-color: {c["canvas_bg"]};
        border: none;
    }}

    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 0;
    }}

    QScrollBar::handle:vertical {{
        background: {c["border"]};
        min-height: 36px;
        border-radius: 4px;
    }}

    QScrollBar::handle:vertical:hover {{
        background: {c["text_muted"]};
    }}

    QScrollBar:horizontal {{
        background: transparent;
        height: 8px;
        margin: 0;
    }}

    QScrollBar::handle:horizontal {{
        background: {c["border"]};
        min-width: 36px;
        border-radius: 4px;
    }}

    QScrollBar::handle:horizontal:hover {{
        background: {c["text_muted"]};
    }}

    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        height: 0;
        width: 0;
    }}

    QStatusBar {{
        background-color: {c["surface"]};
        color: {c["text_muted"]};
        border-top: 1px solid {c["border"]};
        font-size: 12px;
    }}

    QStatusBar::item {{
        border: none;
    }}

    QMenu {{
        background-color: {c["surface"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        border-radius: 10px;
        padding: 5px;
    }}

    QMenu::item {{
        padding: 7px 24px 7px 12px;
        border-radius: 6px;
    }}

    QMenu::item:selected {{
        background-color: {c["accent_soft"]};
        color: {c["text"]};
    }}

    QMenu::separator {{
        height: 1px;
        background-color: {c["border"]};
        margin: 4px 8px;
    }}

    QMenu::icon {{
        padding-left: 8px;
    }}

    QFrame#findBar, QFrame#imageActionBar, QFrame#annotActionBar, QFrame#selectionActionBar {{
        background-color: {c["surface"]};
        border: 1px solid {c["border"]};
        border-radius: 10px;
    }}

    QWidget#signaturePad {{
        background-color: #ffffff;
        border: 1.5px dashed {c["border"]};
        border-radius: 10px;
    }}

    QFrame#modeCard {{
        background-color: {c["surface_alt"]};
        border: 1px solid {c["border"]};
        border-radius: 10px;
        padding: 8px;
    }}

    QLabel#pageIndicator {{
        background-color: {c["indicator_bg"]};
        color: #ffffff;
        border-radius: 12px;
        padding: 5px 14px;
        font-weight: 600;
    }}

    QSplitter::handle {{
        background-color: {c["border"]};
        width: 1px;
    }}

    QFrame#printCard {{
        background-color: {c["surface"]};
        border: 1px solid {c["border"]};
        border-radius: 10px;
    }}

    QLabel#printSectionTitle {{
        font-size: 12px;
        font-weight: 700;
        color: {c["text"]};
    }}

    QLabel#printErrorLabel {{
        color: {c["danger"]};
        font-size: 11px;
        font-weight: 500;
    }}

    QPushButton#printModeBtn {{
        background-color: {c["surface_alt"]};
        color: {c["text_muted"]};
        border: 1px solid {c["border"]};
        border-radius: 8px;
        padding: 5px 10px;
        font-size: 12px;
        font-weight: 600;
    }}

    QPushButton#printModeBtn:hover {{
        background-color: {c["surface_hover"]};
        color: {c["text"]};
    }}

    QPushButton#printModeBtn:checked {{
        background-color: {c["accent_soft"]};
        color: {c["accent"]};
        border: 1px solid {c["accent"]};
    }}

    QFrame#printPreviewPanel {{
        background-color: {c["canvas_bg"]};
        border: 1px solid {c["border"]};
        border-radius: 10px;
    }}

    QFrame#printPreviewHeader, QFrame#printPreviewFooter {{
        background-color: {c["surface"]};
        border: none;
    }}

    QFrame#printPreviewHeader {{
        border-bottom: 1px solid {c["border"]};
        border-top-left-radius: 10px;
        border-top-right-radius: 10px;
    }}

    QFrame#printPreviewFooter {{
        border-top: 1px solid {c["border"]};
        border-bottom-left-radius: 10px;
        border-bottom-right-radius: 10px;
    }}

    QScrollArea#printSettingsScroll {{
        background-color: transparent;
        border: none;
    }}

    QScrollArea#printSettingsScroll > QWidget > QWidget {{
        background-color: transparent;
    }}
    """


def get_print_dialog_stylesheet(theme: str = "dark") -> str:
    """Yazdırma penceresi için yumuşak koyu gri (koyu mod) veya ferah açık tema QSS döner."""
    c = print_dialog_colors(theme)
    a = _qss_assets(theme, palette_override=c, ns=f"print_{theme}")

    return f"""
    QDialog#customPrintDialog {{
        background-color: {c["bg"]};
        color: {c["text"]};
    }}

    QDialog#customPrintDialog QLabel {{
        color: {c["text"]};
    }}

    QDialog#customPrintDialog QLabel#mutedLabel {{
        color: {c["text_muted"]};
        font-size: 12px;
    }}

    QDialog#customPrintDialog QLabel#printHintLabel {{
        color: {c["text_muted"]};
        font-size: 11px;
    }}

    QDialog#customPrintDialog QLabel#printSectionTitle {{
        font-size: 12px;
        font-weight: 700;
        color: {c["text"]};
    }}

    QDialog#customPrintDialog QLabel#printErrorLabel {{
        color: {c["danger"]};
        font-size: 11px;
        font-weight: 600;
    }}

    QDialog#customPrintDialog QFrame#printCard {{
        background-color: {c["surface"]};
        border: 1px solid {c["border"]};
        border-radius: 10px;
    }}

    QDialog#customPrintDialog QFrame#printAdvancedBox {{
        background-color: {c["surface"]};
        border: 1px solid {c["border"]};
        border-radius: 10px;
    }}

    QDialog#customPrintDialog QPushButton {{
        background-color: {c["surface"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        border-radius: 8px;
        padding: 5px 12px;
        font-weight: 500;
    }}

    QDialog#customPrintDialog QPushButton:hover {{
        background-color: {c["surface_hover"]};
    }}

    QDialog#customPrintDialog QPushButton:disabled {{
        color: {c["text_muted"]};
    }}

    QDialog#customPrintDialog QPushButton#primaryBtn {{
        background-color: {c["accent"]};
        color: #ffffff;
        border: none;
        padding: 6px 18px;
        border-radius: 8px;
        font-size: 13px;
        font-weight: 600;
    }}

    QDialog#customPrintDialog QPushButton#primaryBtn:hover {{
        background-color: {c["accent_hover"]};
    }}

    QDialog#customPrintDialog QPushButton#primaryBtn:disabled {{
        background-color: {c["surface_hover"]};
        color: {c["text_muted"]};
    }}

    QDialog#customPrintDialog QPushButton#printCompactBtn {{
        background-color: {c["surface_alt"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        border-radius: 7px;
        padding: 4px 10px;
        font-size: 12px;
        font-weight: 500;
    }}

    QDialog#customPrintDialog QPushButton#printCompactBtn:hover {{
        background-color: {c["surface_hover"]};
    }}

    QDialog#customPrintDialog QPushButton#printModeBtn {{
        background-color: {c["surface_alt"]};
        color: {c["text_muted"]};
        border: 1px solid {c["border"]};
        border-radius: 7px;
        padding: 4px 8px;
        font-size: 12px;
        font-weight: 600;
    }}

    QDialog#customPrintDialog QPushButton#printModeBtn:hover {{
        background-color: {c["surface_hover"]};
        color: {c["text"]};
    }}

    QDialog#customPrintDialog QPushButton#printModeBtn:checked {{
        background-color: {c["accent"]};
        color: #ffffff;
        border: 1px solid {c["accent"]};
    }}

    QDialog#customPrintDialog QPushButton#printAccordionBtn {{
        background-color: transparent;
        color: {c["text"]};
        border: none;
        border-radius: 7px;
        padding: 4px 6px;
        text-align: left;
        font-size: 12px;
        font-weight: 600;
    }}

    QDialog#customPrintDialog QPushButton#printAccordionBtn:hover {{
        background-color: {c["surface_hover"]};
    }}

    QDialog#customPrintDialog QPushButton#printSubToggleBtn {{
        background-color: transparent;
        color: {c["text_muted"]};
        border: none;
        border-radius: 6px;
        padding: 2px 4px;
        text-align: left;
        font-size: 12px;
        font-weight: 500;
    }}

    QDialog#customPrintDialog QPushButton#printSubToggleBtn:hover {{
        color: {c["text"]};
        background-color: {c["surface_hover"]};
    }}

    QDialog#customPrintDialog QLineEdit,
    QDialog#customPrintDialog QAbstractSpinBox,
    QDialog#customPrintDialog QComboBox {{
        background-color: {c["surface_alt"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        border-radius: 6px;
        padding: 3px 7px;
        min-height: 20px;
        font-size: 12px;
        selection-background-color: {c["accent"]};
        selection-color: #ffffff;
    }}

    QDialog#customPrintDialog QLineEdit:focus,
    QDialog#customPrintDialog QAbstractSpinBox:focus,
    QDialog#customPrintDialog QComboBox:focus {{
        border-color: {c["accent"]};
    }}

    QDialog#customPrintDialog QLineEdit:disabled,
    QDialog#customPrintDialog QAbstractSpinBox:disabled,
    QDialog#customPrintDialog QComboBox:disabled {{
        color: {c["text_muted"]};
    }}

    QDialog#customPrintDialog QComboBox {{
        padding-right: 26px;
    }}

    QDialog#customPrintDialog QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: center right;
        width: 22px;
        border: none;
        background: transparent;
    }}

    QDialog#customPrintDialog QComboBox::down-arrow {{
        image: url("{a["chevron_down"]}");
        width: 12px;
        height: 12px;
    }}

    QDialog#customPrintDialog QComboBox QAbstractItemView {{
        background-color: {c["surface"]};
        color: {c["text"]};
        border: 1px solid {c["border"]};
        border-radius: 8px;
        padding: 4px;
        selection-background-color: {c["accent_soft"]};
        selection-color: {c["text"]};
        outline: none;
    }}

    QDialog#customPrintDialog QAbstractSpinBox::up-button,
    QDialog#customPrintDialog QAbstractSpinBox::down-button {{
        border: none;
        background: transparent;
        width: 18px;
    }}

    QDialog#customPrintDialog QAbstractSpinBox::up-arrow {{
        image: url("{a["chevron_up"]}");
        width: 10px;
        height: 10px;
    }}

    QDialog#customPrintDialog QAbstractSpinBox::down-arrow {{
        image: url("{a["chevron_down"]}");
        width: 10px;
        height: 10px;
    }}

    QDialog#customPrintDialog QCheckBox,
    QDialog#customPrintDialog QRadioButton {{
        spacing: 7px;
        color: {c["text"]};
        font-size: 12px;
        padding: 1px 0;
    }}

    QDialog#customPrintDialog QCheckBox:disabled,
    QDialog#customPrintDialog QRadioButton:disabled {{
        color: {c["text_muted"]};
    }}

    QDialog#customPrintDialog QCheckBox::indicator {{
        width: 16px;
        height: 16px;
        border-radius: 4px;
        border: 1.5px solid {c["border"]};
        background-color: {c["surface_alt"]};
    }}

    QDialog#customPrintDialog QCheckBox::indicator:hover {{
        border-color: {c["accent"]};
    }}

    QDialog#customPrintDialog QCheckBox::indicator:checked {{
        background-color: {c["accent"]};
        border-color: {c["accent"]};
        image: url("{a["check_white"]}");
    }}

    QDialog#customPrintDialog QRadioButton::indicator {{
        width: 16px;
        height: 16px;
        border-radius: 8px;
        border: 1.5px solid {c["border"]};
        background-color: {c["surface_alt"]};
    }}

    QDialog#customPrintDialog QRadioButton::indicator:hover {{
        border-color: {c["accent"]};
    }}

    QDialog#customPrintDialog QRadioButton::indicator:checked {{
        background-color: {c["accent"]};
        border-color: {c["accent"]};
        image: url("{a["radio_dot"]}");
    }}

    QDialog#customPrintDialog QFrame#printPreviewPanel {{
        background-color: {c["canvas_bg"]};
        border: 1px solid {c["border"]};
        border-radius: 10px;
    }}

    QDialog#customPrintDialog QFrame#printPreviewHeader,
    QDialog#customPrintDialog QFrame#printPreviewFooter {{
        background-color: {c["surface"]};
        border: none;
    }}

    QDialog#customPrintDialog QFrame#printPreviewHeader {{
        border-bottom: 1px solid {c["border"]};
        border-top-left-radius: 10px;
        border-top-right-radius: 10px;
    }}

    QDialog#customPrintDialog QFrame#printPreviewFooter {{
        border-top: 1px solid {c["border"]};
        border-bottom-left-radius: 10px;
        border-bottom-right-radius: 10px;
    }}

    QDialog#customPrintDialog QToolButton {{
        background-color: transparent;
        color: {c["text"]};
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 3px 6px;
    }}

    QDialog#customPrintDialog QToolButton:hover {{
        background-color: {c["surface_hover"]};
    }}

    QDialog#customPrintDialog QSlider#printPageSlider::groove:horizontal {{
        height: 4px;
        background: {c["surface_alt"]};
        border-radius: 2px;
    }}

    QDialog#customPrintDialog QSlider#printPageSlider::sub-page:horizontal {{
        background: {c["accent"]};
        border-radius: 2px;
    }}

    QDialog#customPrintDialog QSlider#printPageSlider::handle:horizontal {{
        background: {c["accent"]};
        border: 2px solid {c["surface"]};
        width: 14px;
        height: 14px;
        margin: -6px 0;
        border-radius: 8px;
    }}

    QDialog#customPrintDialog QSlider#printPageSlider::handle:horizontal:hover {{
        background: {c["accent_hover"]};
    }}
    """
