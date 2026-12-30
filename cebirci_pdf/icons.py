"""Cebirci PDF için tek renkli, ince çizgili modern vektörel SVG ikon seti."""

from __future__ import annotations

from PyQt6.QtCore import QByteArray, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtSvg import QSvgRenderer

_SVG_PATHS: dict[str, str] = {
    "sidebar": (
        '<rect x="3" y="4" width="18" height="16" rx="2"/>'
        '<line x1="9" y1="4" x2="9" y2="20"/>'
    ),
    "open": (
        '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'
    ),
    "save": (
        '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/>'
        '<polyline points="17 21 17 13 7 13 7 21"/>'
        '<polyline points="7 3 7 8 15 8"/>'
    ),
    "save_as": (
        '<path d="M15 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h10l4 4v5"/>'
        '<polyline points="7 3 7 8 14 8"/>'
        '<path d="M18.5 14.5l3 3-5.5 5.5H13v-3z"/>'
    ),
    "export": (
        '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>'
        '<polyline points="17 8 12 3 7 8"/>'
        '<line x1="12" y1="3" x2="12" y2="15"/>'
    ),
    "print": (
        '<polyline points="6 9 6 2 18 2 18 9"/>'
        '<path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/>'
        '<rect x="6" y="14" width="12" height="8"/>'
    ),
    "undo": (
        '<path d="M9 14L4 9l5-5"/>'
        '<path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>'
    ),
    "redo": (
        '<path d="M15 14l5-5-5-5"/>'
        '<path d="M20 9H9.5a5.5 5.5 0 0 0 0 11H13"/>'
    ),
    "prev_page": (
        '<circle cx="12" cy="12" r="9"/>'
        '<polyline points="15 13 12 10 9 13"/>'
    ),
    "next_page": (
        '<circle cx="12" cy="12" r="9"/>'
        '<polyline points="9 11 12 14 15 11"/>'
    ),
    "cursor": (
        '<path d="M5 3l14 8-6 2-3 6z"/>'
    ),
    "hand": (
        '<path d="M18 11V6a2 2 0 0 0-4 0v4"/>'
        '<path d="M14 10V4a2 2 0 0 0-4 0v6"/>'
        '<path d="M10 10.5V6a2 2 0 0 0-4 0v8"/>'
        '<path d="M6 14l-1.5-1.5a2 2 0 0 0-2.8 2.8l4.8 4.8A5 5 0 0 0 10 21.5h3a6 6 0 0 0 6-6v-4.5a2 2 0 0 0-4 0"/>'
    ),
    "zoom_out": (
        '<circle cx="12" cy="12" r="9"/>'
        '<line x1="8" y1="12" x2="16" y2="12"/>'
    ),
    "zoom_in": (
        '<circle cx="12" cy="12" r="9"/>'
        '<line x1="12" y1="8" x2="12" y2="16"/>'
        '<line x1="8" y1="12" x2="16" y2="12"/>'
    ),
    "fit_width": (
        '<rect x="4" y="4" width="16" height="16" rx="2"/>'
        '<polyline points="9 9 6 12 9 15"/>'
        '<polyline points="15 9 18 12 15 15"/>'
        '<line x1="6" y1="12" x2="18" y2="12"/>'
    ),
    "fit_page": (
        '<polyline points="15 3 21 3 21 9"/>'
        '<polyline points="9 21 3 21 3 15"/>'
        '<line x1="21" y1="3" x2="14" y2="10"/>'
        '<line x1="3" y1="21" x2="10" y2="14"/>'
    ),
    "rotate": (
        '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/>'
        '<polyline points="21 3 21 8 16 8"/>'
    ),
    "edit": (
        '<path d="M12 19l7-7 3 3-7 7-3-3z"/>'
        '<path d="M18 13l-1.5-7.5L2 2l3.5 14.5L13 18l5-5z"/>'
        '<path d="M2 2l7.586 7.586"/>'
        '<circle cx="11" cy="11" r="2"/>'
    ),
    "search": (
        '<circle cx="11" cy="11" r="7"/>'
        '<line x1="21" y1="21" x2="16.65" y2="16.65"/>'
    ),
    "more": (
        '<circle cx="12" cy="5" r="1.4" fill="currentColor" stroke="none"/>'
        '<circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none"/>'
        '<circle cx="12" cy="19" r="1.4" fill="currentColor" stroke="none"/>'
    ),
    "select_edit": (
        '<path d="M4 4l6 15 2.5-5.5L18 11z"/>'
        '<rect x="13" y="13" width="8" height="8" rx="1"/>'
    ),
    "add_text": (
        '<polyline points="4 7 4 4 20 4 20 7"/>'
        '<line x1="9" y1="20" x2="15" y2="20"/>'
        '<line x1="12" y1="4" x2="12" y2="20"/>'
    ),
    "add_image": (
        '<rect x="3" y="3" width="18" height="18" rx="2"/>'
        '<circle cx="8.5" cy="8.5" r="1.5"/>'
        '<polyline points="21 15 16 10 5 21"/>'
    ),
    "highlight": (
        '<path d="M9 11l-6 6v3h9l3-3"/>'
        '<path d="M22 12l-4.6 4.6a2 2 0 0 1-2.8 0l-5.2-5.2a2 2 0 0 1 0-2.8L14 4"/>'
    ),
    "pen": (
        '<path d="M17 3a2.85 2.85 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5z"/>'
    ),
    "rect": (
        '<rect x="4" y="5" width="16" height="14" rx="2"/>'
    ),
    "ellipse": (
        '<ellipse cx="12" cy="12" rx="9" ry="7"/>'
    ),
    "arrow": (
        '<line x1="5" y1="19" x2="19" y2="5"/>'
        '<polyline points="9 5 19 5 19 15"/>'
    ),
    "note": (
        '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>'
        '<line x1="8" y1="8" x2="16" y2="8"/>'
        '<line x1="8" y1="12" x2="13" y2="12"/>'
    ),
    "redact": (
        '<rect x="3" y="5" width="18" height="14" rx="2" fill="currentColor" fill-opacity="0.7"/>'
    ),
    "palette": (
        '<circle cx="12" cy="12" r="9"/>'
        '<circle cx="9" cy="10" r="1.2" fill="currentColor" stroke="none"/>'
        '<circle cx="13" cy="8.5" r="1.2" fill="currentColor" stroke="none"/>'
        '<circle cx="15.5" cy="12" r="1.2" fill="currentColor" stroke="none"/>'
    ),
    "close": (
        '<line x1="18" y1="6" x2="6" y2="18"/>'
        '<line x1="6" y1="6" x2="18" y2="18"/>'
    ),
    "file": (
        '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/>'
        '<polyline points="14 3 14 8 19 8"/>'
    ),
    "sun": (
        '<circle cx="12" cy="12" r="4"/>'
        '<path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41'
        'M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/>'
    ),
    "moon": (
        '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>'
    ),
    "chevron_up": '<polyline points="18 15 12 9 6 15"/>',
    "chevron_down": '<polyline points="6 9 12 15 18 9"/>',
    "chevron_left": '<polyline points="15 18 9 12 15 6"/>',
    "chevron_right": '<polyline points="9 18 15 12 9 6"/>',
    "first_page": (
        '<polyline points="17 18 11 12 17 6"/>'
        '<line x1="7" y1="6" x2="7" y2="18"/>'
    ),
    "last_page": (
        '<polyline points="7 18 13 12 7 6"/>'
        '<line x1="17" y1="6" x2="17" y2="18"/>'
    ),
    "settings": (
        '<circle cx="12" cy="12" r="3"/>'
        '<path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06'
        'a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09'
        'A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06'
        'a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09'
        'A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06'
        'a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09'
        'a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06'
        'a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09'
        'a1.65 1.65 0 0 0-1.51 1z"/>'
    ),
    "plus": (
        '<line x1="12" y1="5" x2="12" y2="19"/>'
        '<line x1="5" y1="12" x2="19" y2="12"/>'
    ),
    "trash": (
        '<polyline points="3 6 5 6 21 6"/>'
        '<path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>'
        '<path d="M10 11v6M14 11v6"/>'
        '<path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>'
    ),
    "check": '<polyline points="20 6 9 17 4 12"/>',
    "stamp": (
        '<path d="M5 20h14"/>'
        '<path d="M7 16h10a2 2 0 0 0-2-2h-1.5v-3.5a2.5 2.5 0 1 0-3 0V14H9a2 2 0 0 0-2 2z"/>'
    ),
    "eraser": (
        '<path d="M7 21h10"/>'
        '<path d="M5.5 14.5l9-9a2 2 0 0 1 2.8 0l3.2 3.2a2 2 0 0 1 0 2.8L11 21H7.5l-4-4a2 2 0 0 1 0-2.8z"/>'
        '<line x1="11" y1="9" x2="17" y2="15"/>'
    ),
    "whiteout": (
        '<rect x="3" y="8" width="18" height="8" rx="2"/>'
        '<line x1="7" y1="12" x2="17" y2="12"/>'
        '<line x1="6" y1="19" x2="18" y2="19"/>'
    ),
    "crop": (
        '<path d="M6 2v14a2 2 0 0 0 2 2h14"/>'
        '<path d="M18 22V8a2 2 0 0 0-2-2H2"/>'
    ),
    "replace": (
        '<polyline points="17 2 21 6 17 10"/>'
        '<path d="M3 6h18"/>'
        '<polyline points="7 22 3 18 7 14"/>'
        '<path d="M21 18H3"/>'
    ),
    "duplicate": (
        '<rect x="9" y="9" width="12" height="12" rx="2"/>'
        '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>'
    ),
    "watermark": (
        '<path d="M12 2.7l5.3 6.2a7.5 7.5 0 1 1-10.6 0L12 2.7z"/>'
    ),
    "page_num": (
        '<line x1="4" y1="9" x2="20" y2="9"/>'
        '<line x1="4" y1="15" x2="20" y2="15"/>'
        '<line x1="10" y1="3" x2="8" y2="21"/>'
        '<line x1="16" y1="3" x2="14" y2="21"/>'
    ),
    "text_select": (
        '<path d="M5 4h5M7.5 4v16M5 20h5"/>'
        '<line x1="13" y1="7" x2="20" y2="7"/>'
        '<line x1="13" y1="12" x2="20" y2="12"/>'
        '<line x1="13" y1="17" x2="18" y2="17"/>'
    ),
    "copy": (
        '<rect x="9" y="9" width="12" height="12" rx="2"/>'
        '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>'
    ),
    "snapshot": (
        '<path d="M4 8V6a2 2 0 0 1 2-2h2"/>'
        '<path d="M16 4h2a2 2 0 0 1 2 2v2"/>'
        '<path d="M20 16v2a2 2 0 0 1-2 2h-2"/>'
        '<path d="M8 20H6a2 2 0 0 1-2-2v-2"/>'
        '<rect x="7" y="9" width="10" height="7" rx="1.5"/>'
        '<circle cx="12" cy="12.5" r="1.8"/>'
    ),
}

_ICON_CACHE: dict[tuple[str, str, int, str | None, str | None], QIcon] = {}
_SWATCH_CACHE: dict[tuple[str, int], QIcon] = {}


def svg_markup(
    name: str,
    color: str = "#cbd5e1",
    size: int = 24,
    stroke_width: float = 1.75,
) -> str:
    """Belirtilen isim ve renkte SVG işaretlemesi döner."""
    body = _SVG_PATHS.get(name, "")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'width="{size}" height="{size}" fill="none" stroke="{color}" '
        f'color="{color}" stroke-width="{stroke_width}" stroke-linecap="round" stroke-linejoin="round">'
        f"{body}</svg>"
    )


def _render_svg_pixmap(name: str, color: str, size: int) -> QPixmap:
    svg = svg_markup(name, color=color, size=size)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    px = size * 2
    pix = QPixmap(px, px)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    renderer.render(painter, QRectF(0, 0, px, px))
    painter.end()
    pix.setDevicePixelRatio(2.0)
    return pix


def get_icon(
    name: str,
    color: str = "#cbd5e1",
    size: int = 20,
    on_color: str | None = None,
    disabled_color: str | None = None,
) -> QIcon:
    """Belirtilen isim ve renkte keskin HiDPI vektörel QIcon döner."""
    key = (name, color, size, on_color, disabled_color)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]

    icon = QIcon()
    pix = _render_svg_pixmap(name, color, size)
    icon.addPixmap(pix, QIcon.Mode.Normal, QIcon.State.Off)
    if on_color:
        pix_on = _render_svg_pixmap(name, on_color, size)
        icon.addPixmap(pix_on, QIcon.Mode.Normal, QIcon.State.On)
        icon.addPixmap(pix_on, QIcon.Mode.Active, QIcon.State.On)
    if disabled_color:
        pix_dis = _render_svg_pixmap(name, disabled_color, size)
        icon.addPixmap(pix_dis, QIcon.Mode.Disabled, QIcon.State.Off)
    _ICON_CACHE[key] = icon
    return icon


def swatch_icon(hex_color: str, size: int = 16) -> QIcon:
    """Renk seçici için yumuşak kenarlıklı dolu daire ikonu döner."""
    key = (hex_color, size)
    if key in _SWATCH_CACHE:
        return _SWATCH_CACHE[key]
    px = size * 2
    pix = QPixmap(px, px)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setBrush(QColor(hex_color))
    painter.setPen(QPen(QColor(255, 255, 255, 90), 2.0))
    painter.drawEllipse(QRectF(2.5, 2.5, px - 5.0, px - 5.0))
    painter.end()
    pix.setDevicePixelRatio(2.0)
    icon = QIcon(pix)
    _SWATCH_CACHE[key] = icon
    return icon
