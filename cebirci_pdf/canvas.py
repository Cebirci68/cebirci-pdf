"""Sanallaştırılmış yüksek performanslı PDF tuvali ve etkileşimli düzenleme katmanı."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pymupdf as fitz
from PyQt6.QtCore import QBuffer, QElapsedTimer, QIODevice, QPoint, QPointF, QRectF, Qt, QUrl, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from PyQt6.QtGui import (
    QAction,
    QColor,
    QDesktopServices,
    QFont,
    QImage,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QShortcut,
    QWheelEvent,
)

from .icons import get_icon
from .pdf_engine import AnnotItem, CharItem, ImageItem, PdfEngine, SearchHit, TextItem

PAGE_GAP = 18
OUTER_PAD = 24
HANDLE_SIZE = 10


@dataclass
class PageLayout:
    page_idx: int
    rect: QRectF  # Widget koordinatlarında sayfa dikdörtgeni
    scale: float


class ImageActionBar(QFrame):
    """Düzenle modunda seçili resmin üstünde beliren gelişmiş mini araç çubuğu."""

    delete_clicked = pyqtSignal()
    lock_toggled = pyqtSignal(bool)
    rotate_clicked = pyqtSignal()
    replace_clicked = pyqtSignal()
    duplicate_clicked = pyqtSignal()
    export_clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("imageActionBar")
        self.setFrameShape(QFrame.Shape.StyledPanel)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 4)
        lay.setSpacing(5)

        self.size_label = QLabel("0 × 0 pt")
        self.size_label.setStyleSheet("font-size: 11px; font-weight: 600;")
        lay.addWidget(self.size_label)

        self.lock_btn = QToolButton()
        self.lock_btn.setText("Oran")
        self.lock_btn.setToolTip("En/Boy Oranını Koru")
        self.lock_btn.setCheckable(True)
        self.lock_btn.setChecked(True)
        self.lock_btn.toggled.connect(self.lock_toggled.emit)
        lay.addWidget(self.lock_btn)

        self.rot_btn = QToolButton()
        self.rot_btn.setText("↻ 90°")
        self.rot_btn.setToolTip("Resmi Sağa 90° Döndür")
        self.rot_btn.clicked.connect(self.rotate_clicked.emit)
        lay.addWidget(self.rot_btn)

        self.rep_btn = QToolButton()
        self.rep_btn.setText("Değiştir")
        self.rep_btn.setToolTip("Başka bir resimle değiştir")
        self.rep_btn.clicked.connect(self.replace_clicked.emit)
        lay.addWidget(self.rep_btn)

        self.dup_btn = QToolButton()
        self.dup_btn.setText("Çoğalt")
        self.dup_btn.setToolTip("Resmi çoğalt (Ctrl+D)")
        self.dup_btn.clicked.connect(self.duplicate_clicked.emit)
        lay.addWidget(self.dup_btn)

        self.exp_btn = QToolButton()
        self.exp_btn.setText("Kaydet")
        self.exp_btn.setToolTip("Resmi PNG olarak dışa aktar")
        self.exp_btn.clicked.connect(self.export_clicked.emit)
        lay.addWidget(self.exp_btn)

        self.del_btn = QPushButton("Sil (Del)")
        self.del_btn.setStyleSheet("color: #f05252; font-weight: 600; padding: 3px 8px;")
        self.del_btn.clicked.connect(self.delete_clicked.emit)
        lay.addWidget(self.del_btn)

    def set_dimensions(self, w_pt: float, h_pt: float) -> None:
        self.size_label.setText(f"{int(round(w_pt))} × {int(round(h_pt))} pt")
        self.adjustSize()


class AnnotActionBar(QFrame):
    """Düzenle modunda seçili şekil, çizim, vurgu veya not için yüzer araç çubuğu."""

    color_changed = pyqtSignal(tuple)
    width_changed = pyqtSignal(float)
    edit_note_clicked = pyqtSignal()
    delete_clicked = pyqtSignal()

    _TYPE_LABELS = {
        "Square": "Kutu",
        "Circle": "Daire",
        "Line": "Ok / Çizgi",
        "Ink": "Serbest Çizim",
        "Highlight": "Vurgu",
        "Underline": "Alt Çizgi",
        "StrikeOut": "Üstü Çizili",
        "Text": "Yapışkan Not",
        "FreeText": "Serbest Metin",
        "Stamp": "Damga",
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("annotActionBar")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self._color_rgb: tuple[float, float, float] = (0.23, 0.51, 0.96)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 4)
        lay.setSpacing(6)

        self.kind_label = QLabel("Nesne")
        self.kind_label.setStyleSheet("font-size: 11px; font-weight: 700;")
        lay.addWidget(self.kind_label)

        self.color_btn = QToolButton()
        self.color_btn.setText("Renk")
        self.color_btn.clicked.connect(self._pick_color)
        lay.addWidget(self.color_btn)

        self.width_spin = QDoubleSpinBox()
        self.width_spin.setRange(0.5, 16.0)
        self.width_spin.setSingleStep(0.5)
        self.width_spin.setDecimals(1)
        self.width_spin.setSuffix(" pt")
        self.width_spin.setFixedWidth(74)
        self.width_spin.valueChanged.connect(self.width_changed.emit)
        lay.addWidget(self.width_spin)

        self.note_btn = QToolButton()
        self.note_btn.setText("Notu Düzenle")
        self.note_btn.clicked.connect(self.edit_note_clicked.emit)
        lay.addWidget(self.note_btn)

        self.del_btn = QPushButton("Sil (Del)")
        self.del_btn.setStyleSheet("color: #f05252; font-weight: 600; padding: 3px 8px;")
        self.del_btn.clicked.connect(self.delete_clicked.emit)
        lay.addWidget(self.del_btn)

    def load_annot(self, item: AnnotItem) -> None:
        self.kind_label.setText(self._TYPE_LABELS.get(item.type_name, item.type_name))
        self._color_rgb = item.stroke_rgb or item.fill_rgb or (0.23, 0.51, 0.96)
        r, g, b = [int(max(0, min(255, c * 255))) for c in self._color_rgb]
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        fg = "#000000" if lum > 140 else "#ffffff"
        self.color_btn.setStyleSheet(
            f"background-color: rgb({r},{g},{b}); color: {fg}; border-radius: 4px; padding: 2px 7px;"
        )
        self.width_spin.blockSignals(True)
        self.width_spin.setValue(max(0.5, min(16.0, item.border_width)))
        self.width_spin.blockSignals(False)
        self.width_spin.setVisible(item.type_name in ("Square", "Circle", "Line", "Ink"))
        self.note_btn.setVisible(item.type_name in ("Text", "FreeText"))
        self.adjustSize()

    def _pick_color(self) -> None:
        r, g, b = [int(max(0, min(255, c * 255))) for c in self._color_rgb]
        chosen = QColorDialog.getColor(QColor(r, g, b), self, "Nesne Rengi")
        if chosen.isValid():
            self._color_rgb = (chosen.redF(), chosen.greenF(), chosen.blueF())
            self.color_changed.emit(self._color_rgb)


class SelectionActionBar(QFrame):
    """Okuma modunda metin seçimi veya ekran görüntüsü sonrası beliren yüzer araç çubuğu."""

    copy_clicked = pyqtSignal()
    highlight_clicked = pyqtSignal()
    save_png_clicked = pyqtSignal()
    close_clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("selectionActionBar")
        self.setFrameShape(QFrame.Shape.StyledPanel)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 4)
        lay.setSpacing(5)

        self.info_label = QLabel("Metin Seçildi")
        self.info_label.setStyleSheet("font-size: 11px; font-weight: 600;")
        lay.addWidget(self.info_label)

        self.copy_btn = QPushButton("Kopyala")
        self.copy_btn.setStyleSheet("font-weight: 600; padding: 3px 9px;")
        self.copy_btn.clicked.connect(self.copy_clicked.emit)
        lay.addWidget(self.copy_btn)

        self.hl_btn = QToolButton()
        self.hl_btn.setText("Vurgula")
        self.hl_btn.clicked.connect(self.highlight_clicked.emit)
        lay.addWidget(self.hl_btn)

        self.save_png_btn = QPushButton("PNG Kaydet...")
        self.save_png_btn.setStyleSheet("font-weight: 600; padding: 3px 9px;")
        self.save_png_btn.clicked.connect(self.save_png_clicked.emit)
        lay.addWidget(self.save_png_btn)

        self.close_btn = QToolButton()
        self.close_btn.setText("✕")
        self.close_btn.setToolTip("Seçimi Kapat (Esc)")
        self.close_btn.clicked.connect(self.close_clicked.emit)
        lay.addWidget(self.close_btn)

    def show_text_mode(self) -> None:
        self.info_label.setText("Metin Seçildi")
        self.copy_btn.setVisible(True)
        self.hl_btn.setVisible(True)
        self.save_png_btn.setVisible(False)
        self.adjustSize()

    def show_snapshot_mode(self) -> None:
        self.info_label.setText("✓ Panoya Kopyalandı")
        self.copy_btn.setVisible(False)
        self.hl_btn.setVisible(False)
        self.save_png_btn.setVisible(True)
        self.adjustSize()


class TextFormatBar(QFrame):
    """PDF üzerindeki metin kutusunun hemen üstünde açılan zengin biçimlendirme çubuğu."""

    format_changed = pyqtSignal()
    color_changed = pyqtSignal(tuple)
    apply_clicked = pyqtSignal()
    delete_clicked = pyqtSignal()
    cancel_clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("imageActionBar")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self._color_rgb: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self._bg_rgb: tuple[float, float, float] = (1.0, 1.0, 1.0)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 3, 6, 3)
        lay.setSpacing(4)

        self.family_combo = QComboBox()
        self.family_combo.addItem("Sans", "sans")
        self.family_combo.addItem("Serif", "serif")
        self.family_combo.addItem("Mono", "mono")
        self.family_combo.setToolTip("Yazı Tipi Ailesi")
        self.family_combo.setFixedWidth(74)
        self.family_combo.currentIndexChanged.connect(lambda _i: self.format_changed.emit())
        lay.addWidget(self.family_combo)

        self.size_spin = QDoubleSpinBox()
        self.size_spin.setRange(6.0, 96.0)
        self.size_spin.setSingleStep(1.0)
        self.size_spin.setSuffix(" pt")
        self.size_spin.setFixedWidth(72)
        self.size_spin.valueChanged.connect(lambda _v: self.format_changed.emit())
        lay.addWidget(self.size_spin)

        self.bold_btn = QToolButton()
        self.bold_btn.setText("K")
        self.bold_btn.setToolTip("Kalın")
        self.bold_btn.setCheckable(True)
        self.bold_btn.setStyleSheet("font-weight: 700;")
        self.bold_btn.toggled.connect(lambda _c: self.format_changed.emit())
        lay.addWidget(self.bold_btn)

        self.italic_btn = QToolButton()
        self.italic_btn.setText("İ")
        self.italic_btn.setToolTip("İtalik")
        self.italic_btn.setCheckable(True)
        self.italic_btn.setStyleSheet("font-style: italic;")
        self.italic_btn.toggled.connect(lambda _c: self.format_changed.emit())
        lay.addWidget(self.italic_btn)

        self.underline_btn = QToolButton()
        self.underline_btn.setText("A̲")
        self.underline_btn.setToolTip("Altı Çizili")
        self.underline_btn.setCheckable(True)
        self.underline_btn.toggled.connect(lambda _c: self.format_changed.emit())
        lay.addWidget(self.underline_btn)

        self.align_combo = QComboBox()
        self.align_combo.addItem("Sol", fitz.TEXT_ALIGN_LEFT)
        self.align_combo.addItem("Orta", fitz.TEXT_ALIGN_CENTER)
        self.align_combo.addItem("Sağ", fitz.TEXT_ALIGN_RIGHT)
        self.align_combo.currentIndexChanged.connect(lambda _i: self.format_changed.emit())
        lay.addWidget(self.align_combo)

        self.color_btn = QToolButton()
        self.color_btn.setText("Renk")
        self.color_btn.clicked.connect(self._pick_color)
        lay.addWidget(self.color_btn)

        self.fill_btn = QToolButton()
        self.fill_btn.setText("Dolgu")
        self.fill_btn.setToolTip("Metin kutusu arka planını ört / doldur")
        self.fill_btn.setCheckable(True)
        self.fill_btn.toggled.connect(lambda _c: self.format_changed.emit())
        lay.addWidget(self.fill_btn)

        self.del_btn = QToolButton()
        self.del_btn.setText("Sil")
        self.del_btn.setStyleSheet("color: #f05252; font-weight: 600;")
        self.del_btn.clicked.connect(self.delete_clicked.emit)
        lay.addWidget(self.del_btn)

        ok_btn = QToolButton()
        ok_btn.setText("✓")
        ok_btn.setToolTip("Uygula (Ctrl+Enter)")
        ok_btn.setStyleSheet("color: #34d399; font-weight: 700;")
        ok_btn.clicked.connect(self.apply_clicked.emit)
        lay.addWidget(ok_btn)

        esc_btn = QToolButton()
        esc_btn.setText("✕")
        esc_btn.setToolTip("İptal (Esc)")
        esc_btn.clicked.connect(self.cancel_clicked.emit)
        lay.addWidget(esc_btn)

    def load_style(
        self,
        font_size: float,
        color_rgb: tuple[float, float, float],
        bold: bool,
        italic: bool,
        is_new: bool,
        underline: bool = False,
        font_family: str = "sans",
        align: int = fitz.TEXT_ALIGN_LEFT,
        bg_rgb: tuple[float, float, float] = (1.0, 1.0, 1.0),
    ) -> None:
        self.family_combo.blockSignals(True)
        self.size_spin.blockSignals(True)
        self.bold_btn.blockSignals(True)
        self.italic_btn.blockSignals(True)
        self.underline_btn.blockSignals(True)
        self.align_combo.blockSignals(True)
        self.fill_btn.blockSignals(True)

        fam_idx = max(0, self.family_combo.findData(font_family))
        self.family_combo.setCurrentIndex(fam_idx)
        self.size_spin.setValue(max(6.0, min(96.0, font_size)))
        self.bold_btn.setChecked(bold)
        self.italic_btn.setChecked(italic)
        self.underline_btn.setChecked(underline)
        al_idx = max(0, self.align_combo.findData(align))
        self.align_combo.setCurrentIndex(al_idx)
        self.fill_btn.setChecked(False)
        self.del_btn.setVisible(not is_new)
        self._color_rgb = color_rgb
        self._bg_rgb = bg_rgb
        self._update_color_btn()

        self.family_combo.blockSignals(False)
        self.size_spin.blockSignals(False)
        self.bold_btn.blockSignals(False)
        self.italic_btn.blockSignals(False)
        self.underline_btn.blockSignals(False)
        self.align_combo.blockSignals(False)
        self.fill_btn.blockSignals(False)
        self.adjustSize()

    def _update_color_btn(self) -> None:
        r, g, b = [int(max(0, min(255, c * 255))) for c in self._color_rgb]
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        fg = "#000000" if lum > 140 else "#ffffff"
        self.color_btn.setStyleSheet(
            f"background-color: rgb({r},{g},{b}); color: {fg}; border-radius: 4px; padding: 2px 6px;"
        )

    def _pick_color(self) -> None:
        r, g, b = [int(max(0, min(255, c * 255))) for c in self._color_rgb]
        chosen = QColorDialog.getColor(QColor(r, g, b), self, "Metin Rengi")
        if chosen.isValid():
            self._color_rgb = (chosen.redF(), chosen.greenF(), chosen.blueF())
            self._update_color_btn()
            self.color_changed.emit(self._color_rgb)
            self.format_changed.emit()


class OnPageTextBox(QFrame):
    """Doğrudan PDF sayfası üzerinde açılan, taşınabilen ve kenarından boyutlandırılabilen metin kutusu."""

    moved = pyqtSignal()
    applied = pyqtSignal()
    cancelled = pyqtSignal()

    HANDLE_H = 16

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._drag_offset: QPoint | None = None
        self._resize_start: QPoint | None = None
        self._resize_orig_size: tuple[int, int] = (140, 52)
        self._bg_rgb: tuple[float, float, float] = (1.0, 1.0, 1.0)
        self._fg_rgb: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self._scale: float = 1.0
        self._underline: bool = False
        self._family: str = "sans"

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.drag_handle = QLabel("  ✥ Taşı   (Sağ alt köşeden boyutlandır)")
        self.drag_handle.setFixedHeight(self.HANDLE_H)
        self.drag_handle.setCursor(Qt.CursorShape.SizeAllCursor)
        self.drag_handle.setStyleSheet(
            "background-color: #4c8dff; color: #ffffff; font-size: 10px; "
            "font-weight: 700; border-top-left-radius: 4px; border-top-right-radius: 4px;"
        )
        self.drag_handle.installEventFilter(self)
        lay.addWidget(self.drag_handle)

        self.editor = QPlainTextEdit()
        self.editor.setFrameShape(QFrame.Shape.NoFrame)
        self.editor.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.editor.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.editor.textChanged.connect(self._auto_grow)
        lay.addWidget(self.editor)

        self.resize_grip = QLabel("⤡", self)
        self.resize_grip.setFixedSize(16, 16)
        self.resize_grip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.resize_grip.setCursor(Qt.CursorShape.SizeFDiagCursor)
        self.resize_grip.setStyleSheet(
            "background-color: #4c8dff; color: #ffffff; font-size: 11px; "
            "font-weight: 700; border-top-left-radius: 4px;"
        )
        self.resize_grip.installEventFilter(self)
        self.resize_grip.raise_()

        sc_apply = QShortcut(QKeySequence("Ctrl+Return"), self)
        sc_apply.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        sc_apply.activated.connect(self.applied.emit)
        sc_apply2 = QShortcut(QKeySequence("Ctrl+Enter"), self)
        sc_apply2.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        sc_apply2.activated.connect(self.applied.emit)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        if hasattr(self, "resize_grip"):
            self.resize_grip.move(self.width() - 16, self.height() - 16)
            self.resize_grip.raise_()

    def load(
        self,
        text: str,
        rect_px: QRectF,
        scale: float,
        font_size_pt: float,
        fg_rgb: tuple[float, float, float],
        bg_rgb: tuple[float, float, float],
        bold: bool,
        italic: bool,
        underline: bool = False,
        font_family: str = "sans",
    ) -> None:
        self._scale = max(0.25, scale)
        self._fg_rgb = fg_rgb
        self._bg_rgb = bg_rgb

        self.editor.blockSignals(True)
        self.editor.setPlainText(text)
        self.editor.blockSignals(False)

        self.apply_visual_style(font_size_pt, fg_rgb, bold, italic, underline=underline, font_family=font_family)

        x = max(4, int(rect_px.left()) - 2)
        y = max(4, int(rect_px.top()) - self.HANDLE_H - 2)
        w = max(160, int(rect_px.width()) + 34)
        h = max(36 + self.HANDLE_H, int(rect_px.height()) + self.HANDLE_H + 14)
        self.setGeometry(x, y, w, h)
        self._auto_grow()
        self.show()
        self.raise_()
        self.editor.setFocus()

    def apply_visual_style(
        self,
        font_size_pt: float,
        fg_rgb: tuple[float, float, float],
        bold: bool,
        italic: bool,
        underline: bool = False,
        font_family: str = "sans",
    ) -> None:
        self._fg_rgb = fg_rgb
        self._underline = underline
        self._family = font_family
        fr, fg, fb = [int(max(0, min(255, c * 255))) for c in fg_rgb]
        br, bg, bb = [int(max(0, min(255, c * 255))) for c in self._bg_rgb]
        px_size = max(9, int(round(font_size_pt * self._scale)))

        css_family = {
            "serif": '"Noto Serif", "Times New Roman", serif',
            "mono": '"Noto Sans Mono", "Consolas", monospace',
        }.get(font_family, '"Noto Sans", "Segoe UI", sans-serif')
        qfont_name = {"serif": "Noto Serif", "mono": "Noto Sans Mono"}.get(font_family, "Noto Sans")

        font = QFont(qfont_name)
        font.setPixelSize(px_size)
        font.setBold(bold)
        font.setItalic(italic)
        font.setUnderline(underline)
        self.editor.setFont(font)
        self.editor.setStyleSheet(
            f"background-color: rgb({br},{bg},{bb}); color: rgb({fr},{fg},{fb}); "
            f"font-family: {css_family}; font-size: {px_size}px; "
            f"font-weight: {700 if bold else 400}; "
            f'font-style: {"italic" if italic else "normal"}; '
            f'text-decoration: {"underline" if underline else "none"}; '
            "border: 1.5px solid #4c8dff; padding: 2px 4px;"
        )
        self._auto_grow()

    def _auto_grow(self) -> None:
        doc = self.editor.document()
        lines = max(1, self.editor.toPlainText().count("\n") + 1)
        px = max(12, self.editor.font().pixelSize())
        needed_h = int(max(doc.size().height() + 10, lines * px * 1.45 + 10))
        if needed_h + self.HANDLE_H > self.height():
            self.resize(self.width(), needed_h + self.HANDLE_H)

    def content_widget_rect(self) -> QRectF:
        """Taşıma tutamacı hariç yalnızca metin alanının tuval koordinatlarını döner."""
        return QRectF(
            self.x() + 2,
            self.y() + self.HANDLE_H,
            max(30, self.width() - 4),
            max(18, self.height() - self.HANDLE_H - 2),
        )

    def eventFilter(self, obj: Any, event: Any) -> bool:
        if obj is self.drag_handle:
            if event.type() == event.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._drag_offset = event.globalPosition().toPoint() - self.pos()
                return True
            if event.type() == event.Type.MouseMove and self._drag_offset is not None:
                new_pos = event.globalPosition().toPoint() - self._drag_offset
                parent = self.parentWidget()
                if parent is not None:
                    new_pos.setX(max(0, min(new_pos.x(), max(0, parent.width() - self.width()))))
                    new_pos.setY(max(0, min(new_pos.y(), max(0, parent.height() - self.height()))))
                self.move(new_pos)
                self.moved.emit()
                return True
            if event.type() == event.Type.MouseButtonRelease:
                self._drag_offset = None
                return True
        elif obj is self.resize_grip:
            if event.type() == event.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._resize_start = event.globalPosition().toPoint()
                self._resize_orig_size = (self.width(), self.height())
                return True
            if event.type() == event.Type.MouseMove and self._resize_start is not None:
                delta = event.globalPosition().toPoint() - self._resize_start
                nw = max(120, self._resize_orig_size[0] + delta.x())
                nh = max(44 + self.HANDLE_H, self._resize_orig_size[1] + delta.y())
                self.resize(nw, nh)
                self.moved.emit()
                return True
            if event.type() == event.Type.MouseButtonRelease:
                self._resize_start = None
                return True
        return super().eventFilter(obj, event)


class PdfCanvasWidget(QWidget):
    """Sayfaları sanallaştırarak çizen, metin ve resim düzenleme katmanını yöneten tuval."""

    document_modified = pyqtSignal()
    current_page_changed = pyqtSignal(int)
    zoom_changed = pyqtSignal(float)
    status_message = pyqtSignal(str)
    page_jump_requested = pyqtSignal(int)
    rotate_page_requested = pyqtSignal(int, int)
    delete_page_requested = pyqtSignal(int)
    duplicate_page_requested = pyqtSignal(int)
    insert_blank_requested = pyqtSignal(int)

    def __init__(self, scroll_area: PdfScrollArea) -> None:
        super().__init__(scroll_area)
        self.scroll_area = scroll_area
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.engine: PdfEngine | None = None
        self.canvas_bg: QColor = QColor("#0b0d11")
        self._icon_color: str = "#c3cad6"
        self.zoom: float = 1.25
        self.fit_mode: str = "fit_width"  # manual, fit_width, fit_page
        self.view_mode: str = "continuous"  # continuous, single, two_page
        self.reading_filter: str = "normal"  # normal, sepia, dark
        self.current_page: int = 0

        self.edit_mode: bool = False
        self.read_mode: str = "text_select"  # text_select, hand, snapshot
        self.active_tool: str = "select_edit"
        self.tool_color: tuple[float, float, float] = (0.23, 0.51, 0.96)
        self.highlight_color: tuple[float, float, float] = (1.0, 0.92, 0.23)
        self.stroke_width: float = 2.5
        self.fill_shape: bool = False
        self.pending_stamp: tuple[bytes, float] | None = None

        self._layouts: list[PageLayout] = []
        self._text_cache: dict[int, list[TextItem]] = {}
        self._image_cache: dict[int, list[ImageItem]] = {}
        self._annot_cache: dict[int, list[AnnotItem]] = {}
        self._char_cache: dict[int, list[CharItem]] = {}

        # Seçim ve etkileşim durumları
        self._hover_text: tuple[int, TextItem] | None = None
        self._hover_image: tuple[int, ImageItem] | None = None
        self._hover_annot: tuple[int, AnnotItem] | None = None
        self._selected_image: tuple[int, ImageItem] | None = None
        self._image_live_rect: fitz.Rect | None = None
        self._image_drag_mode: str | None = None  # "move" veya "nw","n","ne","e","se","s","sw","w"
        self._image_drag_start_pt: fitz.Point | None = None
        self._image_orig_rect: fitz.Rect | None = None
        self._keep_aspect: bool = True

        self._selected_annot: tuple[int, AnnotItem] | None = None
        self._annot_live_rect: fitz.Rect | None = None
        self._annot_drag_mode: str | None = None
        self._annot_drag_start_pt: fitz.Point | None = None
        self._annot_orig_rect: fitz.Rect | None = None

        # Okuma modunda Adobe Reader tarzı karakter düzeyinde metin seçimi & ekran görüntüsü (snapshot)
        self._text_sel_page: int | None = None
        self._text_sel_anchor: int | None = None
        self._text_sel_end: int | None = None
        self._text_selecting: bool = False
        self._dblclick_timer = QElapsedTimer()

        self._snap_page: int | None = None
        self._snap_start: fitz.Point | None = None
        self._snap_rect: fitz.Rect | None = None
        self._last_snap_image: QImage | None = None

        # Çizim / Şekil / Vurgu / Karartma / Beyazlat / Kırpma sürüklemesi
        self._draw_page: int | None = None
        self._draw_points: list[fitz.Point] = []
        self._eraser_pos: tuple[int, fitz.Point] | None = None
        self._eraser_active: bool = False

        # Pan (Space + sürükle veya orta tuş)
        self._panning: bool = False
        self._pan_last_global: QPoint | None = None
        self._space_held: bool = False

        # Arama vurguları
        self._search_hits: list[SearchHit] = []
        self._active_hit_idx: int = -1

        # Yüzer araçlar
        self.image_bar = ImageActionBar(self)
        self.image_bar.hide()
        self.image_bar.delete_clicked.connect(self.delete_selected_image)
        self.image_bar.lock_toggled.connect(self._on_lock_toggled)
        self.image_bar.rotate_clicked.connect(self.rotate_selected_image)
        self.image_bar.replace_clicked.connect(self.replace_selected_image)
        self.image_bar.duplicate_clicked.connect(self.duplicate_selected_image)
        self.image_bar.export_clicked.connect(self.export_selected_image)

        self.annot_bar = AnnotActionBar(self)
        self.annot_bar.hide()
        self.annot_bar.color_changed.connect(self._on_annot_color_changed)
        self.annot_bar.width_changed.connect(self._on_annot_width_changed)
        self.annot_bar.edit_note_clicked.connect(self._on_annot_edit_note)
        self.annot_bar.delete_clicked.connect(self.delete_selected_annot)

        self.selection_bar = SelectionActionBar(self)
        self.selection_bar.hide()
        self.selection_bar.copy_clicked.connect(self.copy_selected_text)
        self.selection_bar.highlight_clicked.connect(self._highlight_selection)
        self.selection_bar.save_png_clicked.connect(self._save_last_snapshot_png)
        self.selection_bar.close_clicked.connect(self.clear_read_selection)

        self.inline_editor = OnPageTextBox(self)
        self.inline_editor.hide()
        self.text_format_bar = TextFormatBar(self)
        self.text_format_bar.hide()

        self.inline_editor.moved.connect(self._reposition_text_format_bar)
        self.inline_editor.applied.connect(self._commit_on_page_text)
        self.inline_editor.cancelled.connect(self._close_inline_editor)

        self.text_format_bar.format_changed.connect(self._sync_on_page_text_style)
        self.text_format_bar.apply_clicked.connect(self._commit_on_page_text)
        self.text_format_bar.delete_clicked.connect(self._on_inline_text_deleted)
        self.text_format_bar.cancel_clicked.connect(self._close_inline_editor)

        self._editing_target: tuple[int, TextItem, bool] | None = None  # (page_idx, orig_item, is_new)

    @property
    def hand_pan_mode(self) -> bool:
        return self.read_mode == "hand"

    @hand_pan_mode.setter
    def hand_pan_mode(self, enabled: bool) -> None:
        self.read_mode = "hand" if enabled else "text_select"

    def clear_read_selection(self) -> None:
        self._text_sel_page = None
        self._text_sel_anchor = None
        self._text_sel_end = None
        self._text_selecting = False
        self._snap_page = None
        self._snap_start = None
        self._snap_rect = None
        self.selection_bar.hide()
        self.update()

    def has_text_selection(self) -> bool:
        return (
            self._text_sel_page is not None
            and self._text_sel_anchor is not None
            and self._text_sel_end is not None
        )

    def bind_engine(self, engine: PdfEngine | None) -> None:
        self.engine = engine
        self._clear_edit_selection()
        self._text_cache.clear()
        self._image_cache.clear()
        self._annot_cache.clear()
        self._char_cache.clear()
        self._search_hits.clear()
        self._active_hit_idx = -1
        self.clear_read_selection()
        self.relayout()

    def invalidate_overlays(self) -> None:
        self._text_cache.clear()
        self._image_cache.clear()
        self._annot_cache.clear()
        self._char_cache.clear()
        self._selected_image = None
        self._image_live_rect = None
        self._selected_annot = None
        self._annot_live_rect = None
        self.image_bar.hide()
        self.annot_bar.hide()
        self.update()

    def set_edit_mode(self, enabled: bool) -> None:
        self.edit_mode = enabled
        if enabled:
            self.clear_read_selection()
        else:
            self._clear_edit_selection()
        self.update()

    def set_active_tool(self, tool: str) -> None:
        self.active_tool = tool
        self._close_inline_editor()
        if tool != "select_edit":
            self._selected_image = None
            self._image_live_rect = None
            self._selected_annot = None
            self._annot_live_rect = None
            self.image_bar.hide()
            self.annot_bar.hide()
        self._eraser_pos = None
        self.update()

    def set_search_results(self, hits: list[SearchHit], active_idx: int) -> None:
        self._search_hits = hits
        self._active_hit_idx = active_idx
        self.update()

    def _clear_edit_selection(self) -> None:
        self._hover_text = None
        self._hover_image = None
        self._hover_annot = None
        self._selected_image = None
        self._image_live_rect = None
        self._image_drag_mode = None
        self._selected_annot = None
        self._annot_live_rect = None
        self._annot_drag_mode = None
        self._eraser_pos = None
        self.image_bar.hide()
        self.annot_bar.hide()
        self._close_inline_editor()

    def _close_inline_editor(self) -> None:
        self.inline_editor.hide()
        self.text_format_bar.hide()
        self._editing_target = None
        self.setFocus()

    def _on_lock_toggled(self, checked: bool) -> None:
        self._keep_aspect = checked

    def _get_texts(self, page_idx: int) -> list[TextItem]:
        if self.engine is None:
            return []
        if page_idx not in self._text_cache:
            self._text_cache[page_idx] = self.engine.get_text_blocks(page_idx)
        return self._text_cache[page_idx]

    def _get_images(self, page_idx: int) -> list[ImageItem]:
        if self.engine is None:
            return []
        if page_idx not in self._image_cache:
            self._image_cache[page_idx] = self.engine.get_page_images(page_idx)
        return self._image_cache[page_idx]

    def _get_annots(self, page_idx: int) -> list[AnnotItem]:
        if self.engine is None:
            return []
        if page_idx not in self._annot_cache:
            self._annot_cache[page_idx] = self.engine.get_page_annots(page_idx)
        return self._annot_cache[page_idx]

    def _get_chars(self, page_idx: int) -> list[CharItem]:
        if self.engine is None:
            return []
        if page_idx not in self._char_cache:
            self._char_cache[page_idx] = self.engine.get_page_chars(page_idx)
        return self._char_cache[page_idx]

    def _char_index_at(self, page_idx: int, pdf_pt: fitz.Point, strict: bool = False) -> int | None:
        chars = self._get_chars(page_idx)
        if not chars:
            return None
        # 1. Doğrudan karakter kutusu içinde mi (veya +-2pt dikey yakınında)?
        best_idx: int | None = None
        best_dist = float("inf")
        for idx, ch in enumerate(chars):
            if fitz.Rect(ch.rect.x0 - 1.5, ch.rect.y0 - 2.5, ch.rect.x1 + 1.5, ch.rect.y1 + 2.5).contains(pdf_pt):
                cx = (ch.rect.x0 + ch.rect.x1) / 2.0
                d = abs(pdf_pt.x - cx)
                if d < best_dist:
                    best_dist = d
                    best_idx = idx
        if best_idx is not None:
            return best_idx

        # 2. En yakın satırı ve o satırdaki en yakın karakteri bul
        line_map: dict[int, tuple[float, float]] = {}
        for ch in chars:
            if ch.line_id not in line_map:
                line_map[ch.line_id] = (ch.rect.y0, ch.rect.y1)
            else:
                y0, y1 = line_map[ch.line_id]
                line_map[ch.line_id] = (min(y0, ch.rect.y0), max(y1, ch.rect.y1))

        best_line: int | None = None
        best_dy = float("inf")
        for lid, (y0, y1) in line_map.items():
            dy = 0.0 if y0 <= pdf_pt.y <= y1 else min(abs(pdf_pt.y - y0), abs(pdf_pt.y - y1))
            if dy < best_dy:
                best_dy = dy
                best_line = lid

        if best_line is None:
            return None
        if strict and best_dy > 14.0:
            return None

        best_x_dist = float("inf")
        line_best: int | None = None
        for idx, ch in enumerate(chars):
            if ch.line_id != best_line:
                continue
            dx = 0.0 if ch.rect.x0 <= pdf_pt.x <= ch.rect.x1 else min(abs(pdf_pt.x - ch.rect.x0), abs(pdf_pt.x - ch.rect.x1))
            if dx < best_x_dist:
                best_x_dist = dx
                line_best = idx

        if strict and best_x_dist > 18.0:
            return None
        return line_best

    def _selected_char_rects(self) -> list[fitz.Rect]:
        if not self.has_text_selection():
            return []
        assert self._text_sel_page is not None and self._text_sel_anchor is not None and self._text_sel_end is not None
        chars = self._get_chars(self._text_sel_page)
        if not chars:
            return []
        lo = max(0, min(self._text_sel_anchor, self._text_sel_end))
        hi = min(len(chars) - 1, max(self._text_sel_anchor, self._text_sel_end))
        if lo > hi:
            return []
        line_rects: dict[int, fitz.Rect] = {}
        order: list[int] = []
        for idx in range(lo, hi + 1):
            ch = chars[idx]
            if ch.line_id not in line_rects:
                line_rects[ch.line_id] = fitz.Rect(ch.rect)
                order.append(ch.line_id)
            else:
                line_rects[ch.line_id] |= ch.rect
        return [line_rects[lid] for lid in order]

    def _selected_char_text(self) -> str:
        if not self.has_text_selection():
            return ""
        assert self._text_sel_page is not None and self._text_sel_anchor is not None and self._text_sel_end is not None
        chars = self._get_chars(self._text_sel_page)
        if not chars:
            return ""
        lo = max(0, min(self._text_sel_anchor, self._text_sel_end))
        hi = min(len(chars) - 1, max(self._text_sel_anchor, self._text_sel_end))
        if lo > hi:
            return ""
        parts: list[str] = []
        prev_line = chars[lo].line_id
        for idx in range(lo, hi + 1):
            ch = chars[idx]
            if ch.line_id != prev_line:
                parts.append("\n")
                prev_line = ch.line_id
            parts.append(ch.char)
        return "".join(parts).strip()

    def select_all_text(self) -> bool:
        if self.engine is None or self.engine.page_count == 0:
            return False
        p_idx = self._text_sel_page if self._text_sel_page is not None else max(0, min(self.current_page, self.engine.page_count - 1))
        chars = self._get_chars(p_idx)
        if not chars:
            return False
        self._text_sel_page = p_idx
        self._text_sel_anchor = 0
        self._text_sel_end = len(chars) - 1
        self._text_selecting = False
        self.update()
        return True

    # ------------------------------------------------------------------
    # Sayfa Yerleşimi (Sürekli / Tek / Çift Sayfa)
    # ------------------------------------------------------------------
    def compute_fit_zoom(self) -> float:
        if self.engine is None or self.engine.page_count == 0:
            return self.zoom
        vp = self.scroll_area.viewport().size()
        avail_w = max(200, vp.width() - OUTER_PAD * 2 - 16)
        avail_h = max(200, vp.height() - OUTER_PAD * 2 - 16)
        p_idx = max(0, min(self.current_page, self.engine.page_count - 1))
        pw, ph = self.engine.page_size(p_idx)

        if self.fit_mode == "fit_width":
            if self.view_mode == "two_page" and self.engine.page_count > 1:
                return max(0.2, min(4.0, (avail_w - PAGE_GAP) / (pw * 2.0)))
            return max(0.2, min(4.0, avail_w / max(1.0, pw)))
        if self.fit_mode == "fit_page":
            zw = avail_w / max(1.0, pw)
            zh = avail_h / max(1.0, ph)
            return max(0.2, min(4.0, min(zw, zh)))
        return self.zoom

    def relayout(self) -> None:
        self._layouts.clear()
        if self.engine is None or self.engine.page_count == 0:
            self.resize(self.scroll_area.viewport().size())
            self.update()
            return

        if self.fit_mode in ("fit_width", "fit_page"):
            self.zoom = self.compute_fit_zoom()
            self.zoom_changed.emit(self.zoom)

        vp_w = max(300, self.scroll_area.viewport().width())
        scale = self.zoom

        if self.view_mode == "single":
            p_idx = max(0, min(self.current_page, self.engine.page_count - 1))
            pw, ph = self.engine.page_size(p_idx)
            w_px, h_px = pw * scale, ph * scale
            total_w = max(vp_w, int(w_px + OUTER_PAD * 2))
            x = (total_w - w_px) / 2.0
            y = float(OUTER_PAD)
            self._layouts.append(PageLayout(p_idx, QRectF(x, y, w_px, h_px), scale))
            total_h = max(self.scroll_area.viewport().height(), int(h_px + OUTER_PAD * 2))
            self.resize(total_w, total_h)

        elif self.view_mode == "two_page":
            y = float(OUTER_PAD)
            max_row_w = 0.0
            rows: list[list[tuple[int, float, float]]] = []
            for p_idx in range(0, self.engine.page_count, 2):
                pair: list[tuple[int, float, float]] = []
                pw1, ph1 = self.engine.page_size(p_idx)
                pair.append((p_idx, pw1 * scale, ph1 * scale))
                row_w = pw1 * scale
                if p_idx + 1 < self.engine.page_count:
                    pw2, ph2 = self.engine.page_size(p_idx + 1)
                    pair.append((p_idx + 1, pw2 * scale, ph2 * scale))
                    row_w += PAGE_GAP + pw2 * scale
                max_row_w = max(max_row_w, row_w)
                rows.append(pair)

            total_w = max(vp_w, int(max_row_w + OUTER_PAD * 2))
            for pair in rows:
                row_w = sum(item[1] for item in pair) + (PAGE_GAP if len(pair) == 2 else 0)
                x = (total_w - row_w) / 2.0
                row_h = max(item[2] for item in pair)
                for p_idx, w_px, h_px in pair:
                    self._layouts.append(PageLayout(p_idx, QRectF(x, y, w_px, h_px), scale))
                    x += w_px + PAGE_GAP
                y += row_h + PAGE_GAP
            total_h = max(self.scroll_area.viewport().height(), int(y + OUTER_PAD))
            self.resize(total_w, total_h)

        else:  # continuous
            max_w = 0.0
            sizes: list[tuple[int, float, float]] = []
            for p_idx in range(self.engine.page_count):
                pw, ph = self.engine.page_size(p_idx)
                w_px, h_px = pw * scale, ph * scale
                sizes.append((p_idx, w_px, h_px))
                max_w = max(max_w, w_px)
            total_w = max(vp_w, int(max_w + OUTER_PAD * 2))
            y = float(OUTER_PAD)
            for p_idx, w_px, h_px in sizes:
                x = (total_w - w_px) / 2.0
                self._layouts.append(PageLayout(p_idx, QRectF(x, y, w_px, h_px), scale))
                y += h_px + PAGE_GAP
            total_h = max(self.scroll_area.viewport().height(), int(y + OUTER_PAD))
            self.resize(total_w, total_h)

        self._reposition_image_bar()
        self._reposition_annot_bar()
        self.update()

    def layout_for_page(self, page_idx: int) -> PageLayout | None:
        for lay in self._layouts:
            if lay.page_idx == page_idx:
                return lay
        return None

    def scroll_to_page(self, page_idx: int, ratio_y: float | None = None) -> None:
        if self.engine is None:
            return
        page_idx = max(0, min(page_idx, self.engine.page_count - 1))
        self.current_page = page_idx
        if self.view_mode == "single":
            self.relayout()
        lay = self.layout_for_page(page_idx)
        if lay is not None:
            target_y = int(lay.rect.top() - OUTER_PAD / 2)
            if ratio_y is not None and self.view_mode == "continuous":
                max_scroll = max(1, self.scroll_area.verticalScrollBar().maximum())
                target_y = int(ratio_y * max_scroll)
            self.scroll_area.verticalScrollBar().setValue(max(0, target_y))
        self.current_page_changed.emit(page_idx)

    def scroll_to_rect(self, page_idx: int, pdf_rect: fitz.Rect) -> None:
        self.scroll_to_page(page_idx)
        lay = self.layout_for_page(page_idx)
        if lay is not None:
            y_px = lay.rect.top() + pdf_rect.y0 * lay.scale - 120
            self.scroll_area.verticalScrollBar().setValue(max(0, int(y_px)))

    def detect_visible_page(self) -> int:
        if not self._layouts:
            return 0
        vp_top = self.scroll_area.verticalScrollBar().value()
        vp_mid = vp_top + self.scroll_area.viewport().height() * 0.35
        best_page = self._layouts[0].page_idx
        best_dist = float("inf")
        for lay in self._layouts:
            if lay.rect.top() <= vp_mid <= lay.rect.bottom():
                return lay.page_idx
            dist = abs(lay.rect.center().y() - vp_mid)
            if dist < best_dist:
                best_dist = dist
                best_page = lay.page_idx
        return best_page

    # ------------------------------------------------------------------
    # Koordinat Dönüşümleri
    # ------------------------------------------------------------------
    def _hit_test_page(self, pos: QPointF) -> tuple[PageLayout, fitz.Point] | None:
        for lay in self._layouts:
            if lay.rect.contains(pos):
                px = (pos.x() - lay.rect.left()) / lay.scale
                py = (pos.y() - lay.rect.top()) / lay.scale
                return lay, fitz.Point(px, py)
        return None

    @staticmethod
    def _pdf_to_widget_rect(lay: PageLayout, r: fitz.Rect) -> QRectF:
        return QRectF(
            lay.rect.left() + r.x0 * lay.scale,
            lay.rect.top() + r.y0 * lay.scale,
            r.width * lay.scale,
            r.height * lay.scale,
        )

    def _image_handles(self, wr: QRectF) -> dict[str, QRectF]:
        hs = HANDLE_SIZE
        half = hs / 2.0
        cx, cy = wr.center().x(), wr.center().y()
        return {
            "nw": QRectF(wr.left() - half, wr.top() - half, hs, hs),
            "n": QRectF(cx - half, wr.top() - half, hs, hs),
            "ne": QRectF(wr.right() - half, wr.top() - half, hs, hs),
            "e": QRectF(wr.right() - half, cy - half, hs, hs),
            "se": QRectF(wr.right() - half, wr.bottom() - half, hs, hs),
            "s": QRectF(cx - half, wr.bottom() - half, hs, hs),
            "sw": QRectF(wr.left() - half, wr.bottom() - half, hs, hs),
            "w": QRectF(wr.left() - half, cy - half, hs, hs),
        }

    def _reposition_image_bar(self) -> None:
        if not self._selected_image or not self.edit_mode:
            self.image_bar.hide()
            return
        p_idx, img_item = self._selected_image
        rect = self._image_live_rect or img_item.rect
        lay = self.layout_for_page(p_idx)
        if lay is None:
            self.image_bar.hide()
            return
        wr = self._pdf_to_widget_rect(lay, rect)
        self.image_bar.set_dimensions(rect.width, rect.height)
        bx = max(8, min(int(wr.left()), max(8, self.width() - self.image_bar.width() - 8)))
        by = max(8, int(wr.top() - self.image_bar.height() - 8))
        self.image_bar.move(bx, by)
        self.image_bar.show()
        self.image_bar.raise_()

    def _reposition_annot_bar(self) -> None:
        if not self._selected_annot or not self.edit_mode:
            self.annot_bar.hide()
            return
        p_idx, annot_item = self._selected_annot
        rect = self._annot_live_rect or annot_item.rect
        lay = self.layout_for_page(p_idx)
        if lay is None:
            self.annot_bar.hide()
            return
        wr = self._pdf_to_widget_rect(lay, rect)
        self.annot_bar.load_annot(annot_item)
        bx = max(8, min(int(wr.left()), max(8, self.width() - self.annot_bar.width() - 8)))
        by = max(8, int(wr.top() - self.annot_bar.height() - 8))
        self.annot_bar.move(bx, by)
        self.annot_bar.show()
        self.annot_bar.raise_()

    # ------------------------------------------------------------------
    # Çizim (Paint)
    # ------------------------------------------------------------------
    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(event.rect(), self.canvas_bg)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        if self.engine is None or not self._layouts:
            return

        dpr = self.devicePixelRatioF()
        vis_top = self.scroll_area.verticalScrollBar().value() - 250
        vis_bot = vis_top + self.scroll_area.viewport().height() + 500

        for lay in self._layouts:
            if lay.rect.bottom() < vis_top or lay.rect.top() > vis_bot:
                continue

            # Yumuşak çok katmanlı sayfa gölgesi
            for i, alpha in ((3, 8), (2, 14), (1, 22)):
                painter.fillRect(
                    lay.rect.adjusted(-i, -i + 1, i, i + 2),
                    QColor(0, 0, 0, alpha),
                )
            qimg = self.engine.render_page(
                lay.page_idx,
                zoom=lay.scale,
                dpr=dpr,
                reading_filter=self.reading_filter,
            )
            painter.drawImage(lay.rect, qimg)

            # Arama vurguları
            for idx, hit in enumerate(self._search_hits):
                if hit.page_idx != lay.page_idx:
                    continue
                wr = self._pdf_to_widget_rect(lay, hit.rect)
                if idx == self._active_hit_idx:
                    painter.fillRect(wr, QColor(249, 115, 22, 110))
                    painter.setPen(QPen(QColor(234, 88, 12), 2.0))
                    painter.drawRect(wr)
                else:
                    painter.fillRect(wr, QColor(250, 204, 21, 90))

            # Okuma modunda Adobe Reader tarzı karakter bazlı metin seçimi vurgusu
            if not self.edit_mode and self._text_sel_page == lay.page_idx and self.has_text_selection():
                for s_rect in self._selected_char_rects():
                    wr = self._pdf_to_widget_rect(lay, s_rect)
                    painter.fillRect(wr, QColor(76, 141, 255, 92))

            # Okuma modunda ekran görüntüsü (snapshot) kadrajı
            if not self.edit_mode and self._snap_page == lay.page_idx and self._snap_rect:
                wr = self._pdf_to_widget_rect(lay, self._snap_rect)
                painter.fillRect(wr, QColor(16, 185, 129, 36))
                painter.setPen(QPen(QColor(16, 185, 129), 2.0, Qt.PenStyle.DashLine))
                painter.drawRect(wr)

            # Düzenle modu görsel ipuçları
            if self.edit_mode:
                if self._hover_text and self._hover_text[0] == lay.page_idx:
                    wr = self._pdf_to_widget_rect(lay, self._hover_text[1].rect)
                    pen = QPen(QColor(59, 130, 246, 200), 1.5, Qt.PenStyle.DashLine)
                    painter.setPen(pen)
                    painter.fillRect(wr, QColor(59, 130, 246, 22))
                    painter.drawRect(wr)

                if self._hover_image and self._hover_image[0] == lay.page_idx:
                    wr = self._pdf_to_widget_rect(lay, self._hover_image[1].rect)
                    pen = QPen(QColor(16, 185, 129, 220), 2.0, Qt.PenStyle.DashLine)
                    painter.setPen(pen)
                    painter.drawRect(wr)

                if self._hover_annot and self._hover_annot[0] == lay.page_idx:
                    wr = self._pdf_to_widget_rect(lay, self._hover_annot[1].rect)
                    pen = QPen(QColor(168, 85, 247, 220), 2.0, Qt.PenStyle.DashLine)
                    painter.setPen(pen)
                    painter.drawRect(wr)

                if self._selected_image and self._selected_image[0] == lay.page_idx:
                    r = self._image_live_rect or self._selected_image[1].rect
                    wr = self._pdf_to_widget_rect(lay, r)
                    painter.fillRect(wr, QColor(16, 185, 129, 32))
                    painter.setPen(QPen(QColor(16, 185, 129), 2.2))
                    painter.drawRect(wr)
                    for hrect in self._image_handles(wr).values():
                        painter.fillRect(hrect, QColor(255, 255, 255))
                        painter.setPen(QPen(QColor(16, 185, 129), 1.5))
                        painter.drawRect(hrect)

                if self._selected_annot and self._selected_annot[0] == lay.page_idx:
                    r = self._annot_live_rect or self._selected_annot[1].rect
                    wr = self._pdf_to_widget_rect(lay, r)
                    painter.fillRect(wr, QColor(168, 85, 247, 28))
                    painter.setPen(QPen(QColor(168, 85, 247), 2.0))
                    painter.drawRect(wr)
                    for hrect in self._image_handles(wr).values():
                        painter.fillRect(hrect, QColor(255, 255, 255))
                        painter.setPen(QPen(QColor(168, 85, 247), 1.5))
                        painter.drawRect(hrect)

                if self.active_tool == "eraser" and self._eraser_pos and self._eraser_pos[0] == lay.page_idx:
                    ep = self._eraser_pos[1]
                    er = 10.0 * lay.scale
                    ex = lay.rect.left() + ep.x * lay.scale
                    ey = lay.rect.top() + ep.y * lay.scale
                    painter.setPen(QPen(QColor(239, 68, 68, 220), 1.8))
                    painter.setBrush(QColor(239, 68, 68, 50))
                    painter.drawEllipse(QPointF(ex, ey), er, er)

                # Canlı çizim önizlemesi
                if self._draw_page == lay.page_idx and len(self._draw_points) >= 2:
                    r_col = QColor.fromRgbF(*self.tool_color)
                    if self.active_tool == "pen":
                        painter.setPen(QPen(r_col, self.stroke_width * lay.scale))
                        for i in range(1, len(self._draw_points)):
                            p1 = self._draw_points[i - 1]
                            p2 = self._draw_points[i]
                            painter.drawLine(
                                QPointF(lay.rect.left() + p1.x * lay.scale, lay.rect.top() + p1.y * lay.scale),
                                QPointF(lay.rect.left() + p2.x * lay.scale, lay.rect.top() + p2.y * lay.scale),
                            )
                    else:
                        p1, p2 = self._draw_points[0], self._draw_points[-1]
                        pdf_r = fitz.Rect(min(p1.x, p2.x), min(p1.y, p2.y), max(p1.x, p2.x), max(p1.y, p2.y))
                        wr = self._pdf_to_widget_rect(lay, pdf_r)
                        if self.active_tool == "highlight":
                            hc = QColor.fromRgbF(*self.highlight_color)
                            hc.setAlpha(110)
                            painter.fillRect(wr, hc)
                        elif self.active_tool == "redact":
                            painter.fillRect(wr, QColor(0, 0, 0, 170))
                        elif self.active_tool == "whiteout":
                            painter.fillRect(wr, QColor(255, 255, 255, 225))
                            painter.setPen(QPen(QColor(148, 163, 184), 1.2, Qt.PenStyle.DashLine))
                            painter.drawRect(wr)
                        elif self.active_tool == "crop":
                            painter.fillRect(wr, QColor(59, 130, 246, 40))
                            painter.setPen(QPen(QColor(59, 130, 246), 2.0, Qt.PenStyle.DashLine))
                            painter.drawRect(wr)
                        elif self.active_tool == "ellipse":
                            if self.fill_shape:
                                fc = QColor(r_col)
                                fc.setAlpha(70)
                                painter.setBrush(fc)
                            painter.setPen(QPen(r_col, self.stroke_width * lay.scale))
                            painter.drawEllipse(wr)
                        elif self.active_tool == "arrow":
                            painter.setPen(QPen(r_col, self.stroke_width * lay.scale))
                            painter.drawLine(
                                QPointF(lay.rect.left() + p1.x * lay.scale, lay.rect.top() + p1.y * lay.scale),
                                QPointF(lay.rect.left() + p2.x * lay.scale, lay.rect.top() + p2.y * lay.scale),
                            )
                        else:
                            if self.fill_shape:
                                fc = QColor(r_col)
                                fc.setAlpha(70)
                                painter.setBrush(fc)
                            painter.setPen(QPen(r_col, self.stroke_width * lay.scale))
                            painter.drawRect(wr)

    # ------------------------------------------------------------------
    # Fare & Klavye Etkileşimi
    # ------------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self.engine is None:
            return

        # Orta tuş, Space+Sol tuş veya Okuma modunda El aracı aktifken sol tuş ile kaydırma
        if (
            event.button() == Qt.MouseButton.MiddleButton
            or (event.button() == Qt.MouseButton.LeftButton and self._space_held)
            or (event.button() == Qt.MouseButton.LeftButton and not self.edit_mode and self.hand_pan_mode)
        ):
            self._panning = True
            self._pan_last_global = event.globalPosition().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return

        if event.button() == Qt.MouseButton.RightButton:
            self._handle_context_menu(event)
            return

        if event.button() != Qt.MouseButton.LeftButton:
            return

        pos = event.position()

        # Düzenle modu -> öncelikle seçili resmin veya seçili açıklamanın tutamaç/gövde kontrolü
        if self.edit_mode and self.active_tool == "select_edit":
            if self._selected_image:
                p_idx, img_item = self._selected_image
                lay = self.layout_for_page(p_idx)
                if lay is not None:
                    cur_rect = self._image_live_rect or img_item.rect
                    wr = self._pdf_to_widget_rect(lay, cur_rect)
                    for h_name, h_rect in self._image_handles(wr).items():
                        if h_rect.adjusted(-4, -4, 4, 4).contains(pos):
                            self._image_drag_mode = h_name
                            self._image_drag_start_pt = fitz.Point(
                                (pos.x() - lay.rect.left()) / lay.scale,
                                (pos.y() - lay.rect.top()) / lay.scale,
                            )
                            self._image_orig_rect = fitz.Rect(cur_rect)
                            return
                    if wr.contains(pos):
                        self._image_drag_mode = "move"
                        self._image_drag_start_pt = fitz.Point(
                            (pos.x() - lay.rect.left()) / lay.scale,
                            (pos.y() - lay.rect.top()) / lay.scale,
                        )
                        self._image_orig_rect = fitz.Rect(cur_rect)
                        return

            if self._selected_annot:
                p_idx, ann_item = self._selected_annot
                lay = self.layout_for_page(p_idx)
                if lay is not None:
                    cur_rect = self._annot_live_rect or ann_item.rect
                    wr = self._pdf_to_widget_rect(lay, cur_rect)
                    for h_name, h_rect in self._image_handles(wr).items():
                        if h_rect.adjusted(-4, -4, 4, 4).contains(pos):
                            self._annot_drag_mode = h_name
                            self._annot_drag_start_pt = fitz.Point(
                                (pos.x() - lay.rect.left()) / lay.scale,
                                (pos.y() - lay.rect.top()) / lay.scale,
                            )
                            self._annot_orig_rect = fitz.Rect(cur_rect)
                            return
                    if wr.contains(pos):
                        self._annot_drag_mode = "move"
                        self._annot_drag_start_pt = fitz.Point(
                            (pos.x() - lay.rect.left()) / lay.scale,
                            (pos.y() - lay.rect.top()) / lay.scale,
                        )
                        self._annot_orig_rect = fitz.Rect(cur_rect)
                        return

        hit = self._hit_test_page(pos)
        if hit is None:
            self._selected_image = None
            self._image_live_rect = None
            self._selected_annot = None
            self._annot_live_rect = None
            self.image_bar.hide()
            self.annot_bar.hide()
            self.clear_read_selection()
            return

        lay, pdf_pt = hit

        # Okuma modu: bağlantı tıklama, ekran görüntüsü veya metin seçme başlatma
        if not self.edit_mode:
            self.selection_bar.hide()
            if self.read_mode == "snapshot":
                self.clear_read_selection()
                self._snap_page = lay.page_idx
                self._snap_start = pdf_pt
                self._snap_rect = fitz.Rect(pdf_pt.x, pdf_pt.y, pdf_pt.x, pdf_pt.y)
                self.update()
                return

            for link in self.engine.get_links(lay.page_idx):
                lr = fitz.Rect(link.get("from", (0, 0, 0, 0)))
                if lr.contains(pdf_pt):
                    if link.get("uri"):
                        QDesktopServices.openUrl(QUrl(link["uri"]))
                        return
                    if "page" in link and link["page"] is not None:
                        self.page_jump_requested.emit(int(link["page"]))
                        return

            self._snap_rect = None
            self._snap_page = None
            # Üçlü tıklama (400ms içinde) -> tüm satırı seç
            if self._dblclick_timer.isValid() and self._dblclick_timer.elapsed() < 400:
                idx = self._char_index_at(lay.page_idx, pdf_pt, strict=True)
                if idx is not None:
                    chars = self._get_chars(lay.page_idx)
                    lid = chars[idx].line_id
                    line_indices = [i for i, c in enumerate(chars) if c.line_id == lid]
                    if line_indices:
                        self._text_sel_page = lay.page_idx
                        self._text_sel_anchor = line_indices[0]
                        self._text_sel_end = line_indices[-1]
                        self._text_selecting = False
                        self._dblclick_timer.invalidate()
                        self.update()
                        return

            idx = self._char_index_at(lay.page_idx, pdf_pt, strict=True)
            if idx is not None:
                self._text_sel_page = lay.page_idx
                self._text_sel_anchor = idx
                self._text_sel_end = idx
                self._text_selecting = True
            else:
                self._text_sel_page = None
                self._text_sel_anchor = None
                self._text_sel_end = None
                self._text_selecting = False
            self.update()
            return

        # Düzenle modu araçları
        if self.active_tool == "select_edit":
            # 1. Önce açıklamalar (şekil, vurgu, kalem, not)
            for ann in reversed(self._get_annots(lay.page_idx)):
                if fitz.Rect(ann.rect.x0 - 4.0, ann.rect.y0 - 4.0, ann.rect.x1 + 4.0, ann.rect.y1 + 4.0).contains(pdf_pt):
                    self._close_inline_editor()
                    self._selected_image = None
                    self._image_live_rect = None
                    self.image_bar.hide()
                    self._selected_annot = (lay.page_idx, ann)
                    self._annot_live_rect = fitz.Rect(ann.rect)
                    self._reposition_annot_bar()
                    self.update()
                    return

            self._selected_annot = None
            self._annot_live_rect = None
            self.annot_bar.hide()

            # 2. Gömülü resimler
            for img in reversed(self._get_images(lay.page_idx)):
                if img.rect.contains(pdf_pt):
                    self._close_inline_editor()
                    self._selected_image = (lay.page_idx, img)
                    self._image_live_rect = fitz.Rect(img.rect)
                    self._reposition_image_bar()
                    self.update()
                    return

            self._selected_image = None
            self._image_live_rect = None
            self.image_bar.hide()

            # 3. Metin bloğu kontrolü
            for tb in self._get_texts(lay.page_idx):
                if tb.rect.contains(pdf_pt):
                    if self._editing_target is not None:
                        self._commit_on_page_text()
                    self._open_inline_editor(lay, tb)
                    return

            if self._editing_target is not None:
                self._commit_on_page_text()
            else:
                self._close_inline_editor()
            self.update()
            return

        if self.active_tool == "add_text":
            new_rect = fitz.Rect(pdf_pt.x, pdf_pt.y, min(pdf_pt.x + 220, lay.rect.width() / lay.scale - 10), pdf_pt.y + 44)
            self._open_inline_editor(lay, TextItem(new_rect, "", 13.0, self.tool_color), is_new=True)
            return

        if self.active_tool == "stamp":
            if self.pending_stamp is not None:
                try:
                    png_bytes, aspect = self.pending_stamp
                    pw, ph = self.engine.page_size(lay.page_idx)
                    w_pt = min(170.0, max(70.0, pw * 0.24))
                    h_pt = max(28.0, w_pt / max(0.3, aspect))
                    x0 = max(6.0, min(pdf_pt.x - w_pt / 2.0, pw - w_pt - 6.0))
                    y0 = max(6.0, min(pdf_pt.y - h_pt / 2.0, ph - h_pt - 6.0))
                    target = fitz.Rect(x0, y0, x0 + w_pt, y0 + h_pt)
                    self.engine.insert_image_bytes(lay.page_idx, target, png_bytes, keep_proportion=True)
                    self.invalidate_overlays()
                    for im in reversed(self._get_images(lay.page_idx)):
                        if abs(im.rect.x0 - target.x0) < 12 and abs(im.rect.y0 - target.y0) < 12:
                            self._selected_image = (lay.page_idx, im)
                            self._image_live_rect = fitz.Rect(im.rect)
                            break
                    self.document_modified.emit()
                    self._reposition_image_bar()
                    self.status_message.emit("İmza/Damga yerleştirildi. Köşelerinden boyutlandırabilirsiniz.")
                except Exception as exc:
                    self.status_message.emit(f"İmza/Damga yerleştirilemedi: {exc}")
            else:
                self.status_message.emit("Önce İmza/Damga penceresinden seçim yapın.")
            return

        if self.active_tool == "eraser":
            self._eraser_active = True
            self._eraser_pos = (lay.page_idx, pdf_pt)
            er_r = fitz.Rect(pdf_pt.x - 10, pdf_pt.y - 10, pdf_pt.x + 10, pdf_pt.y + 10)
            try:
                if self.engine.erase_at(lay.page_idx, er_r) > 0:
                    self.invalidate_overlays()
                    self.document_modified.emit()
                    self.status_message.emit("Çizim/açıklama silindi.")
            except Exception as exc:
                self.status_message.emit(f"Silme hatası: {exc}")
            self.update()
            return

        if self.active_tool == "add_image":
            img_path, _ = QFileDialog.getOpenFileName(
                self, "Resim Seç", "", "Resimler (*.png *.jpg *.jpeg *.webp *.bmp)"
            )
            if img_path:
                try:
                    pw, ph = self.engine.page_size(lay.page_idx)
                    w = min(220.0, pw - pdf_pt.x - 10)
                    h = min(160.0, ph - pdf_pt.y - 10)
                    target = fitz.Rect(pdf_pt.x, pdf_pt.y, pdf_pt.x + max(40.0, w), pdf_pt.y + max(40.0, h))
                    self.engine.insert_new_image(lay.page_idx, target, img_path)
                    self.invalidate_overlays()
                    self.document_modified.emit()
                    self.status_message.emit("Resim sayfaya eklendi.")
                except Exception as exc:
                    self.status_message.emit(f"Resim eklenemedi: {exc}")
            return

        if self.active_tool == "note":
            text, ok = QInputDialog.getMultiLineText(self, "Yapışkan Not", "Not içeriği:")
            if ok and text.strip():
                try:
                    self.engine.add_sticky_note(lay.page_idx, pdf_pt, text)
                    self.invalidate_overlays()
                    self.document_modified.emit()
                    self.status_message.emit("Not eklendi.")
                except Exception as exc:
                    self.status_message.emit(f"Not eklenemedi: {exc}")
            return

        if self.active_tool in ("highlight", "pen", "rect", "ellipse", "arrow", "redact", "whiteout", "crop"):
            self._draw_page = lay.page_idx
            self._draw_points = [pdf_pt]
            self.update()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if (
            self.engine is None
            or self.edit_mode
            or self.read_mode != "text_select"
            or event.button() != Qt.MouseButton.LeftButton
        ):
            super().mouseDoubleClickEvent(event)
            return
        hit = self._hit_test_page(event.position())
        if hit is None:
            return
        lay, pdf_pt = hit
        idx = self._char_index_at(lay.page_idx, pdf_pt, strict=True)
        if idx is None:
            return
        chars = self._get_chars(lay.page_idx)
        lid = chars[idx].line_id

        def _is_word_char(ch: str) -> bool:
            return ch.isalnum() or ch in ("_", "-")

        lo = idx
        while lo > 0 and chars[lo - 1].line_id == lid and _is_word_char(chars[lo - 1].char):
            lo -= 1
        hi = idx
        while hi + 1 < len(chars) and chars[hi + 1].line_id == lid and _is_word_char(chars[hi + 1].char):
            hi += 1

        self._text_sel_page = lay.page_idx
        self._text_sel_anchor = lo
        self._text_sel_end = hi
        self._text_selecting = False
        self._dblclick_timer.restart()
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._panning and self._pan_last_global is not None:
            cur = event.globalPosition().toPoint()
            delta = cur - self._pan_last_global
            self._pan_last_global = cur
            self.scroll_area.horizontalScrollBar().setValue(
                self.scroll_area.horizontalScrollBar().value() - delta.x()
            )
            self.scroll_area.verticalScrollBar().setValue(
                self.scroll_area.verticalScrollBar().value() - delta.y()
            )
            return

        if self.engine is None:
            return

        pos = event.position()

        # Resim taşıma / boyutlandırma canlı önizlemesi
        if (
            self.edit_mode
            and self._image_drag_mode
            and self._selected_image
            and self._image_drag_start_pt is not None
            and self._image_orig_rect is not None
        ):
            p_idx, _ = self._selected_image
            lay = self.layout_for_page(p_idx)
            if lay is not None:
                cur_pt = fitz.Point(
                    (pos.x() - lay.rect.left()) / lay.scale,
                    (pos.y() - lay.rect.top()) / lay.scale,
                )
                dx = cur_pt.x - self._image_drag_start_pt.x
                dy = cur_pt.y - self._image_drag_start_pt.y
                r = fitz.Rect(self._image_orig_rect)
                min_sz = 16.0

                if self._image_drag_mode == "move":
                    r = fitz.Rect(r.x0 + dx, r.y0 + dy, r.x1 + dx, r.y1 + dy)
                else:
                    x0, y0, x1, y1 = r.x0, r.y0, r.x1, r.y1
                    m = self._image_drag_mode
                    if "w" in m:
                        x0 = min(x1 - min_sz, x0 + dx)
                    if "e" in m:
                        x1 = max(x0 + min_sz, x1 + dx)
                    if "n" in m:
                        y0 = min(y1 - min_sz, y0 + dy)
                    if "s" in m:
                        y1 = max(y0 + min_sz, y1 + dy)

                    keep = self._keep_aspect or bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                    if keep and len(m) == 2 and self._image_orig_rect.height > 0:
                        aspect = self._image_orig_rect.width / self._image_orig_rect.height
                        new_w = x1 - x0
                        new_h = max(min_sz, new_w / aspect)
                        if "n" in m:
                            y0 = y1 - new_h
                        else:
                            y1 = y0 + new_h
                    r = fitz.Rect(x0, y0, x1, y1)

                self._image_live_rect = r
                self._reposition_image_bar()
                self.update()
            return

        # Açıklama taşıma / boyutlandırma canlı önizlemesi
        if (
            self.edit_mode
            and self._annot_drag_mode
            and self._selected_annot
            and self._annot_drag_start_pt is not None
            and self._annot_orig_rect is not None
        ):
            p_idx, _ = self._selected_annot
            lay = self.layout_for_page(p_idx)
            if lay is not None:
                cur_pt = fitz.Point(
                    (pos.x() - lay.rect.left()) / lay.scale,
                    (pos.y() - lay.rect.top()) / lay.scale,
                )
                dx = cur_pt.x - self._annot_drag_start_pt.x
                dy = cur_pt.y - self._annot_drag_start_pt.y
                r = fitz.Rect(self._annot_orig_rect)
                min_sz = 10.0
                if self._annot_drag_mode == "move":
                    r = fitz.Rect(r.x0 + dx, r.y0 + dy, r.x1 + dx, r.y1 + dy)
                else:
                    x0, y0, x1, y1 = r.x0, r.y0, r.x1, r.y1
                    m = self._annot_drag_mode
                    if "w" in m:
                        x0 = min(x1 - min_sz, x0 + dx)
                    if "e" in m:
                        x1 = max(x0 + min_sz, x1 + dx)
                    if "n" in m:
                        y0 = min(y1 - min_sz, y0 + dy)
                    if "s" in m:
                        y1 = max(y0 + min_sz, y1 + dy)
                    r = fitz.Rect(x0, y0, x1, y1)
                self._annot_live_rect = r
                self._reposition_annot_bar()
                self.update()
            return

        # Silgi sürüklemesi
        if self.edit_mode and self.active_tool == "eraser":
            hit_er = self._hit_test_page(pos)
            if hit_er is not None:
                lay_er, pt_er = hit_er
                self._eraser_pos = (lay_er.page_idx, pt_er)
                if self._eraser_active:
                    er_r = fitz.Rect(pt_er.x - 10, pt_er.y - 10, pt_er.x + 10, pt_er.y + 10)
                    try:
                        if self.engine.erase_at(lay_er.page_idx, er_r) > 0:
                            self.invalidate_overlays()
                            self.document_modified.emit()
                    except Exception as exc:
                        self.status_message.emit(f"Silme hatası: {exc}")
                self.update()
            return
        # Okuma modunda ekran görüntüsü alanı seçme
        if not self.edit_mode and self.read_mode == "snapshot" and self._snap_page is not None and self._snap_start is not None:
            lay = self.layout_for_page(self._snap_page)
            if lay is not None:
                px = (pos.x() - lay.rect.left()) / lay.scale
                py = (pos.y() - lay.rect.top()) / lay.scale
                self._snap_rect = fitz.Rect(
                    min(self._snap_start.x, px),
                    min(self._snap_start.y, py),
                    max(self._snap_start.x, px),
                    max(self._snap_start.y, py),
                )
                self.update()
            return

        # Okuma modunda karakter bazlı metin seçme
        if not self.edit_mode and self._text_selecting and self._text_sel_page is not None:
            lay = self.layout_for_page(self._text_sel_page)
            if lay is not None:
                px = (pos.x() - lay.rect.left()) / lay.scale
                py = (pos.y() - lay.rect.top()) / lay.scale
                idx = self._char_index_at(self._text_sel_page, fitz.Point(px, py), strict=False)
                if idx is not None and idx != self._text_sel_end:
                    self._text_sel_end = idx
                    self.update()
            return

        # Aktif çizim sürüklemesi
        if self.edit_mode and self._draw_page is not None:
            lay = self.layout_for_page(self._draw_page)
            if lay is not None:
                px = (pos.x() - lay.rect.left()) / lay.scale
                py = (pos.y() - lay.rect.top()) / lay.scale
                pt = fitz.Point(px, py)
                if self.active_tool == "pen":
                    self._draw_points.append(pt)
                else:
                    if len(self._draw_points) == 1:
                        self._draw_points.append(pt)
                    else:
                        self._draw_points[-1] = pt
                self.update()
            return

        # Hover ipuçları
        hit = self._hit_test_page(pos)
        if hit is None:
            self.setCursor(Qt.CursorShape.ArrowCursor)
            return

        lay, pdf_pt = hit
        if not self.edit_mode:
            if self.hand_pan_mode:
                self.setCursor(Qt.CursorShape.OpenHandCursor)
                return
            if self.read_mode == "snapshot":
                self.setCursor(Qt.CursorShape.CrossCursor)
                return
            for link in self.engine.get_links(lay.page_idx):
                if fitz.Rect(link.get("from", (0, 0, 0, 0))).contains(pdf_pt):
                    self.setCursor(Qt.CursorShape.PointingHandCursor)
                    return
            if self._char_index_at(lay.page_idx, pdf_pt, strict=True) is not None:
                self.setCursor(Qt.CursorShape.IBeamCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
            return

        if self.active_tool == "select_edit":
            new_hover_ann = None
            for ann in reversed(self._get_annots(lay.page_idx)):
                if fitz.Rect(ann.rect.x0 - 4.0, ann.rect.y0 - 4.0, ann.rect.x1 + 4.0, ann.rect.y1 + 4.0).contains(pdf_pt):
                    new_hover_ann = (lay.page_idx, ann)
                    break

            new_hover_img = None
            if new_hover_ann is None:
                for img in reversed(self._get_images(lay.page_idx)):
                    if img.rect.contains(pdf_pt):
                        new_hover_img = (lay.page_idx, img)
                        break

            new_hover_txt = None
            if new_hover_img is None and new_hover_ann is None:
                for tb in self._get_texts(lay.page_idx):
                    if tb.rect.contains(pdf_pt):
                        new_hover_txt = (lay.page_idx, tb)
                        break

            if (
                new_hover_ann != self._hover_annot
                or new_hover_img != self._hover_image
                or new_hover_txt != self._hover_text
            ):
                self._hover_annot = new_hover_ann
                self._hover_image = new_hover_img
                self._hover_text = new_hover_txt
                self.update()

            if new_hover_img is not None or new_hover_ann is not None:
                self.setCursor(Qt.CursorShape.SizeAllCursor)
            elif new_hover_txt is not None:
                self.setCursor(Qt.CursorShape.IBeamCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)
        else:
            self.setCursor(Qt.CursorShape.CrossCursor)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._eraser_active = False
        if self._panning:
            self._panning = False
            self._pan_last_global = None
            self.setCursor(Qt.CursorShape.ArrowCursor)
            return

        if self.engine is None or event.button() != Qt.MouseButton.LeftButton:
            return

        # Açıklama boyutlandırma/taşıma bitişi -> PDF'e işle
        if self.edit_mode and self._annot_drag_mode and self._selected_annot and self._annot_live_rect:
            p_idx, ann_item = self._selected_annot
            new_rect = fitz.Rect(self._annot_live_rect)
            orig = self._annot_orig_rect
            self._annot_drag_mode = None
            self._annot_drag_start_pt = None
            self._annot_orig_rect = None
            if orig is None or (
                abs(new_rect.x0 - orig.x0) > 1.0
                or abs(new_rect.y0 - orig.y0) > 1.0
                or abs(new_rect.width - orig.width) > 1.0
                or abs(new_rect.height - orig.height) > 1.0
            ):
                try:
                    self.engine.update_annot(p_idx, ann_item.xref, new_rect=new_rect)
                    self.invalidate_overlays()
                    for updated in self._get_annots(p_idx):
                        if (
                            abs(updated.rect.x0 - new_rect.x0) < 6
                            and abs(updated.rect.y0 - new_rect.y0) < 6
                        ):
                            self._selected_annot = (p_idx, updated)
                            self._annot_live_rect = fitz.Rect(updated.rect)
                            break
                    self._reposition_annot_bar()
                    self.document_modified.emit()
                    self.status_message.emit("Nesne güncellendi.")
                except Exception as exc:
                    self.status_message.emit(f"Nesne güncellenemedi: {exc}")
            return

        # Resim boyutlandırma/taşıma bitişi -> PDF'e işle
        if self.edit_mode and self._image_drag_mode and self._selected_image and self._image_live_rect:
            p_idx, img_item = self._selected_image
            new_rect = fitz.Rect(self._image_live_rect)
            orig = self._image_orig_rect
            self._image_drag_mode = None
            self._image_drag_start_pt = None
            self._image_orig_rect = None
            if orig is None or (
                abs(new_rect.x0 - orig.x0) > 1.0
                or abs(new_rect.y0 - orig.y0) > 1.0
                or abs(new_rect.width - orig.width) > 1.0
                or abs(new_rect.height - orig.height) > 1.0
            ):
                try:
                    self.engine.transform_image(
                        p_idx,
                        img_item.xref,
                        new_rect,
                        smask=img_item.smask,
                        old_rect=orig,
                    )
                    self.invalidate_overlays()
                    for updated in self._get_images(p_idx):
                        if (
                            abs(updated.rect.x0 - new_rect.x0) < 8
                            and abs(updated.rect.y0 - new_rect.y0) < 8
                            and abs(updated.rect.width - new_rect.width) < 8
                        ):
                            self._selected_image = (p_idx, updated)
                            self._image_live_rect = fitz.Rect(updated.rect)
                            break
                    self._reposition_image_bar()
                    self.document_modified.emit()
                    self.status_message.emit("Resim konumu/boyutu güncellendi.")
                except Exception as exc:
                    self.status_message.emit(f"Resim güncellenemedi: {exc}")
            return

        # Okuma modunda ekran görüntüsü bitişi -> panoya kopyala
        if not self.edit_mode and self.read_mode == "snapshot" and self._snap_page is not None:
            self._snap_start = None
            if self._snap_rect and self._snap_rect.width > 4 and self._snap_rect.height > 4:
                qimg = self.engine.render_region(
                    self._snap_page,
                    self._snap_rect,
                    dpi=240,
                    reading_filter=self.reading_filter,
                )
                if not qimg.isNull():
                    self._last_snap_image = qimg
                    QApplication.clipboard().setImage(qimg)
                    self.selection_bar.show_snapshot_mode()
                    self._position_selection_bar(self._snap_page, self._snap_rect)
                    self.status_message.emit("Ekran görüntüsü panoya kopyalandı (Ctrl+V ile yapıştırabilirsiniz).")
            else:
                self._snap_rect = None
                self._snap_page = None
                self.selection_bar.hide()
            self.update()
            return

        # Okuma modunda metin seçimi bitişi (yüzer çubuk çıkarılmaz; sağ tık / Ctrl+C kullanılır)
        if not self.edit_mode and self._text_selecting:
            self._text_selecting = False
            if self._text_sel_anchor is not None and self._text_sel_anchor == self._text_sel_end:
                # Tek tıklamayla oluşan tek karakter seçimini temizle
                self._text_sel_page = None
                self._text_sel_anchor = None
                self._text_sel_end = None
            self.update()
            return

        # Çizim bitişi
        if self.edit_mode and self._draw_page is not None:
            p_idx = self._draw_page
            pts = list(self._draw_points)
            self._draw_page = None
            self._draw_points.clear()

            if len(pts) >= 2:
                p1, p2 = pts[0], pts[-1]
                r = fitz.Rect(min(p1.x, p2.x), min(p1.y, p2.y), max(p1.x, p2.x), max(p1.y, p2.y))
                try:
                    if self.active_tool == "pen":
                        self.engine.add_ink_stroke(p_idx, [(p.x, p.y) for p in pts], self.tool_color, self.stroke_width)
                    elif self.active_tool == "highlight" and r.width > 4 and r.height > 4:
                        self.engine.add_highlight(p_idx, r, self.highlight_color)
                    elif self.active_tool == "redact" and r.width > 4 and r.height > 4:
                        self.engine.apply_redaction(p_idx, r)
                    elif self.active_tool == "whiteout" and r.width > 4 and r.height > 4:
                        self.engine.apply_whiteout(p_idx, r)
                        self.status_message.emit("Alan beyazlatılarak temizlendi.")
                    elif self.active_tool == "crop" and r.width > 24 and r.height > 24:
                        menu = QMenu(self)
                        act_one = QAction("Yalnızca Bu Sayfayı Kırp", self)
                        act_all = QAction("Tüm Sayfaları Bu Alana Kırp", self)
                        act_cancel = QAction("İptal", self)
                        menu.addAction(act_one)
                        menu.addAction(act_all)
                        menu.addSeparator()
                        menu.addAction(act_cancel)
                        chosen = menu.exec(event.globalPosition().toPoint())
                        if chosen is act_one or chosen is act_all:
                            self.engine.crop_page(p_idx, r, all_pages=(chosen is act_all))
                            self.invalidate_overlays()
                            self.relayout()
                            self.document_modified.emit()
                            self.status_message.emit("Sayfa kırpıldı.")
                        self.update()
                        return
                    elif self.active_tool in ("rect", "ellipse", "arrow") and (r.width > 4 or r.height > 4):
                        fill_rgb = self.tool_color if (self.fill_shape and self.active_tool in ("rect", "ellipse")) else None
                        fill_op = 0.25 if fill_rgb is not None else 1.0
                        self.engine.add_shape(
                            p_idx,
                            self.active_tool,
                            p1,
                            p2,
                            self.tool_color,
                            self.stroke_width,
                            fill_rgb=fill_rgb,
                            fill_opacity=fill_op,
                        )

                    self.invalidate_overlays()
                    self.document_modified.emit()
                except Exception as exc:
                    self.status_message.emit(f"İşlem hatası: {exc}")
            self.update()

    def _reposition_text_format_bar(self) -> None:
        if not self.inline_editor.isVisible():
            self.text_format_bar.hide()
            return
        self.text_format_bar.adjustSize()
        bx = max(6, min(self.inline_editor.x(), max(6, self.width() - self.text_format_bar.width() - 6)))
        by = self.inline_editor.y() - self.text_format_bar.height() - 6
        if by < 6:
            by = self.inline_editor.y() + self.inline_editor.height() + 6
        self.text_format_bar.move(bx, by)
        self.text_format_bar.show()
        self.text_format_bar.raise_()

    def _sync_on_page_text_style(self) -> None:
        if not self.inline_editor.isVisible():
            return
        self.inline_editor.apply_visual_style(
            float(self.text_format_bar.size_spin.value()),
            self.text_format_bar._color_rgb,
            self.text_format_bar.bold_btn.isChecked(),
            self.text_format_bar.italic_btn.isChecked(),
            underline=self.text_format_bar.underline_btn.isChecked(),
            font_family=str(self.text_format_bar.family_combo.currentData() or "sans"),
        )

    def _open_inline_editor(self, lay: PageLayout, tb: TextItem, is_new: bool = False) -> None:
        if self.engine is None:
            return
        tb_copy = TextItem(
            rect=fitz.Rect(tb.rect),
            text=tb.text,
            font_size=tb.font_size,
            color_rgb=tb.color_rgb,
            bold=tb.bold,
            italic=tb.italic,
            underline=tb.underline,
            font_family=tb.font_family,
            align=tb.align,
            origin_y=tb.origin_y,
            line_count=tb.line_count,
        )
        self._editing_target = (lay.page_idx, tb_copy, is_new)
        bg_rgb = self.engine.sample_background_rgb(lay.page_idx, tb.rect)
        wr = self._pdf_to_widget_rect(lay, tb.rect)

        self.text_format_bar.load_style(
            tb.font_size,
            tb.color_rgb,
            tb.bold,
            tb.italic,
            is_new=is_new,
            underline=tb.underline,
            font_family=tb.font_family,
            align=tb.align,
            bg_rgb=bg_rgb,
        )
        self.inline_editor.load(
            tb.text,
            wr,
            lay.scale,
            tb.font_size,
            tb.color_rgb,
            bg_rgb,
            tb.bold,
            tb.italic,
            underline=tb.underline,
            font_family=tb.font_family,
        )
        self._reposition_text_format_bar()

    def _commit_on_page_text(self) -> None:
        if self.engine is None or self._editing_target is None:
            return
        p_idx, orig_item, is_new = self._editing_target
        orig_rect = orig_item.rect
        new_text = self.inline_editor.editor.toPlainText()
        font_size = float(self.text_format_bar.size_spin.value())
        color_rgb = self.text_format_bar._color_rgb
        bold = self.text_format_bar.bold_btn.isChecked()
        italic = self.text_format_bar.italic_btn.isChecked()
        underline = self.text_format_bar.underline_btn.isChecked()
        font_family = str(self.text_format_bar.family_combo.currentData() or "sans")
        align = int(self.text_format_bar.align_combo.currentData() or fitz.TEXT_ALIGN_LEFT)
        fill_bg = self.text_format_bar.fill_btn.isChecked()

        lay = self.layout_for_page(p_idx)
        target_rect = fitz.Rect(orig_rect)
        if lay is not None:
            cw = self.inline_editor.content_widget_rect()
            tx0 = (cw.left() - lay.rect.left()) / lay.scale
            ty0 = (cw.top() - lay.rect.top()) / lay.scale
            tx1 = (cw.right() - lay.rect.left()) / lay.scale
            ty1 = (cw.bottom() - lay.rect.top()) / lay.scale
            target_rect = fitz.Rect(tx0, ty0, max(tx0 + 40.0, tx1), max(ty0 + 20.0, ty1))

        try:
            if is_new:
                self.engine.add_text_box(
                    p_idx,
                    target_rect,
                    new_text,
                    font_size,
                    color_rgb,
                    bold,
                    italic,
                    align,
                    underline=underline,
                    font_family=font_family,
                    fill_bg=fill_bg,
                )
                self.status_message.emit("Yeni metin eklendi.")
            else:
                self.engine.edit_text_block(
                    p_idx,
                    orig_rect,
                    new_text,
                    font_size,
                    color_rgb,
                    bold,
                    italic,
                    align,
                    fill_bg=fill_bg,
                    target_rect=target_rect,
                    underline=underline,
                    font_family=font_family,
                    origin_y=orig_item.origin_y if orig_item.line_count <= 1 else None,
                )
                self.status_message.emit("Metin güncellendi.")
            self._close_inline_editor()
            self.invalidate_overlays()
            self.document_modified.emit()
        except Exception as exc:
            self.status_message.emit(f"Metin kaydedilemedi: {exc}")

    def _on_inline_text_deleted(self) -> None:
        if self.engine is None or self._editing_target is None:
            return
        p_idx, item, is_new = self._editing_target
        if not is_new:
            self.engine.edit_text_block(p_idx, item.rect, "")
            self.invalidate_overlays()
            self.document_modified.emit()
            self.status_message.emit("Metin bloğu silindi.")
        self._close_inline_editor()

    def delete_selected_image(self) -> None:
        if self.engine is None or self._selected_image is None:
            return
        p_idx, img_item = self._selected_image
        self.engine.delete_image(p_idx, img_item.xref, old_rect=img_item.rect)
        self._selected_image = None
        self._image_live_rect = None
        self.image_bar.hide()
        self.invalidate_overlays()
        self.document_modified.emit()
        self.status_message.emit("Resim silindi (Geri almak için Ctrl+Z).")

    def rotate_selected_image(self) -> None:
        if self.engine is None or self._selected_image is None:
            return
        p_idx, img_item = self._selected_image
        cur_r = self._image_live_rect or img_item.rect
        new_r = self.engine.rotate_image(p_idx, img_item.xref, cur_r, delta=90, smask=img_item.smask)
        self.invalidate_overlays()
        for updated in self._get_images(p_idx):
            if abs(updated.rect.x0 - new_r.x0) < 10 and abs(updated.rect.y0 - new_r.y0) < 10:
                self._selected_image = (p_idx, updated)
                self._image_live_rect = fitz.Rect(updated.rect)
                break
        self._reposition_image_bar()
        self.document_modified.emit()
        self.status_message.emit("Resim 90° döndürüldü.")

    def replace_selected_image(self) -> None:
        if self.engine is None or self._selected_image is None:
            return
        img_path, _ = QFileDialog.getOpenFileName(
            self, "Yeni Resim Seç", "", "Resimler (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if not img_path:
            return
        p_idx, img_item = self._selected_image
        cur_r = self._image_live_rect or img_item.rect
        self.engine.replace_image(p_idx, img_item.xref, cur_r, img_path)
        self.invalidate_overlays()
        self.document_modified.emit()
        self.status_message.emit("Resim değiştirildi.")

    def duplicate_selected_image(self) -> bool:
        if self.engine is None or self._selected_image is None:
            return False
        p_idx, img_item = self._selected_image
        cur_r = self._image_live_rect or img_item.rect
        pix = self.engine._extract_image_pixmap(img_item.xref, smask=img_item.smask)
        pw, ph = self.engine.page_size(p_idx)
        nx0 = min(cur_r.x0 + 16.0, max(4.0, pw - cur_r.width - 4.0))
        ny0 = min(cur_r.y0 + 16.0, max(4.0, ph - cur_r.height - 4.0))
        new_r = fitz.Rect(nx0, ny0, nx0 + cur_r.width, ny0 + cur_r.height)
        self.engine.insert_image_bytes(p_idx, new_r, pix.tobytes("png"), keep_proportion=False)
        self.invalidate_overlays()
        for updated in reversed(self._get_images(p_idx)):
            if abs(updated.rect.x0 - new_r.x0) < 8 and abs(updated.rect.y0 - new_r.y0) < 8:
                self._selected_image = (p_idx, updated)
                self._image_live_rect = fitz.Rect(updated.rect)
                break
        self._reposition_image_bar()
        self.document_modified.emit()
        self.status_message.emit("Resim çoğaltıldı.")
        return True

    def export_image_item(self, img_item: ImageItem) -> None:
        if self.engine is None:
            return
        out_path, _ = QFileDialog.getSaveFileName(self, "Resmi Kaydet", "resim.png", "PNG Resmi (*.png)")
        if not out_path:
            return
        if not out_path.lower().endswith(".png"):
            out_path += ".png"
        self.engine.export_single_image(img_item.xref, out_path, smask=img_item.smask)
        self.status_message.emit("Resim PNG olarak kaydedildi.")

    def copy_image_item(self, img_item: ImageItem) -> bool:
        if self.engine is None:
            return False
        try:
            pix = self.engine._extract_image_pixmap(img_item.xref, smask=img_item.smask)
            qimg = QImage.fromData(pix.tobytes("png"), "PNG")
            if qimg.isNull():
                return False
            QApplication.clipboard().setImage(qimg)
            self.status_message.emit("Resim panoya kopyalandı.")
            return True
        except Exception as exc:
            self.status_message.emit(f"Resim kopyalanamadı: {exc}")
            return False

    def export_selected_image(self) -> None:
        if self.engine is None or self._selected_image is None:
            return
        _, img_item = self._selected_image
        self.export_image_item(img_item)

    def paste_clipboard_image(self) -> bool:
        if self.engine is None:
            return False
        cb = QApplication.clipboard()
        qimg = cb.image()
        if qimg.isNull():
            return False
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        qimg.save(buf, "PNG")
        png_bytes = bytes(buf.data())
        p_idx = max(0, min(self.current_page, self.engine.page_count - 1))
        pw, ph = self.engine.page_size(p_idx)
        aspect = qimg.width() / max(1.0, float(qimg.height()))
        w_pt = min(260.0, pw * 0.45)
        h_pt = max(30.0, w_pt / max(0.2, aspect))
        if h_pt > ph * 0.5:
            h_pt = ph * 0.5
            w_pt = h_pt * aspect
        x0 = (pw - w_pt) / 2.0
        y0 = (ph - h_pt) / 2.0
        target = fitz.Rect(x0, y0, x0 + w_pt, y0 + h_pt)
        self.engine.insert_image_bytes(p_idx, target, png_bytes, keep_proportion=True)
        self.invalidate_overlays()
        for updated in reversed(self._get_images(p_idx)):
            if abs(updated.rect.x0 - target.x0) < 12 and abs(updated.rect.y0 - target.y0) < 12:
                self._selected_image = (p_idx, updated)
                self._image_live_rect = fitz.Rect(updated.rect)
                break
        if self.edit_mode:
            self._reposition_image_bar()
        self.document_modified.emit()
        self.status_message.emit("Panodaki resim sayfaya yapıştırıldı.")
        return True

    def delete_selected_annot(self) -> None:
        if self.engine is None or self._selected_annot is None:
            return
        p_idx, ann = self._selected_annot
        self.engine.delete_annot(p_idx, ann.xref)
        self._selected_annot = None
        self._annot_live_rect = None
        self.annot_bar.hide()
        self.invalidate_overlays()
        self.document_modified.emit()
        self.status_message.emit("Çizim/açıklama silindi.")

    def _on_annot_color_changed(self, rgb: tuple[float, float, float]) -> None:
        if self.engine is None or self._selected_annot is None:
            return
        p_idx, ann = self._selected_annot
        self.engine.update_annot(p_idx, ann.xref, stroke_rgb=rgb)
        self.invalidate_overlays()
        for updated in self._get_annots(p_idx):
            if updated.xref == ann.xref:
                self._selected_annot = (p_idx, updated)
                self._annot_live_rect = fitz.Rect(updated.rect)
                break
        self._reposition_annot_bar()
        self.document_modified.emit()

    def _on_annot_width_changed(self, val: float) -> None:
        if self.engine is None or self._selected_annot is None:
            return
        p_idx, ann = self._selected_annot
        self.engine.update_annot(p_idx, ann.xref, border_width=val)
        self.invalidate_overlays()
        for updated in self._get_annots(p_idx):
            if updated.xref == ann.xref:
                self._selected_annot = (p_idx, updated)
                self._annot_live_rect = fitz.Rect(updated.rect)
                break
        self.document_modified.emit()

    def _on_annot_edit_note(self) -> None:
        if self.engine is None or self._selected_annot is None:
            return
        p_idx, ann = self._selected_annot
        new_txt, ok = QInputDialog.getMultiLineText(self, "Notu Düzenle", "Not içeriği:", text=ann.content)
        if ok:
            self.engine.update_annot(p_idx, ann.xref, content=new_txt)
            self.invalidate_overlays()
            self.document_modified.emit()
            self.status_message.emit("Not güncellendi.")

    def _position_selection_bar(self, page_idx: int, pdf_rect: fitz.Rect) -> None:
        lay = self.layout_for_page(page_idx)
        if lay is None:
            self.selection_bar.hide()
            return
        wr = self._pdf_to_widget_rect(lay, pdf_rect)
        self.selection_bar.adjustSize()
        bx = max(8, min(int(wr.left()), max(8, self.width() - self.selection_bar.width() - 8)))
        by = int(wr.top() - self.selection_bar.height() - 8)
        if by < 8:
            by = min(max(8, self.height() - self.selection_bar.height() - 8), int(wr.bottom() + 8))
        self.selection_bar.move(bx, by)
        self.selection_bar.show()
        self.selection_bar.raise_()

    def _save_last_snapshot_png(self) -> None:
        if self._last_snap_image is None or self._last_snap_image.isNull():
            return
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Ekran Görüntüsünü Kaydet", "ekran_goruntusu.png", "PNG Resmi (*.png)"
        )
        if not out_path:
            return
        if not out_path.lower().endswith(".png"):
            out_path += ".png"
        if self._last_snap_image.save(out_path, "PNG"):
            self.status_message.emit(f"Ekran görüntüsü kaydedildi: {out_path}")

    def copy_selected_text(self) -> bool:
        if self.engine is None or not self.has_text_selection():
            return False
        text = self._selected_char_text()
        if text:
            QApplication.clipboard().setText(text)
            self.status_message.emit("Seçili metin panoya kopyalandı.")
            return True
        return False

    def copy_selection_or_page(self) -> bool:
        if self.copy_selected_text():
            return True
        if self.engine is None or self.engine.page_count == 0:
            return False
        p_idx = max(0, min(self.current_page, self.engine.page_count - 1))
        txt = self.engine.get_page_text(p_idx)
        if txt:
            QApplication.clipboard().setText(txt)
            self.status_message.emit(f"Sayfa {p_idx + 1} metni panoya kopyalandı.")
            return True
        self.status_message.emit("Bu sayfada kopyalanacak metin bulunamadı.")
        return False

    def _image_at_pos(self, pos: QPointF) -> tuple[PageLayout, ImageItem] | None:
        if self.engine is None:
            return None
        if self._selected_image is not None:
            p_idx, img_item = self._selected_image
            lay = self.layout_for_page(p_idx)
            if lay is not None:
                cur_rect = self._image_live_rect or img_item.rect
                if self._pdf_to_widget_rect(lay, cur_rect).contains(pos):
                    return lay, img_item
        hit = self._hit_test_page(pos)
        if hit is None:
            return None
        lay, pdf_pt = hit
        for img in reversed(self._get_images(lay.page_idx)):
            if img.rect.contains(pdf_pt):
                return lay, img
        return None

    def _annot_at_pos(self, pos: QPointF) -> tuple[PageLayout, AnnotItem] | None:
        if self.engine is None:
            return None
        if self._selected_annot is not None:
            p_idx, ann_item = self._selected_annot
            lay = self.layout_for_page(p_idx)
            if lay is not None:
                cur_rect = self._annot_live_rect or ann_item.rect
                if self._pdf_to_widget_rect(lay, cur_rect).adjusted(-4, -4, 4, 4).contains(pos):
                    return lay, ann_item
        hit = self._hit_test_page(pos)
        if hit is None:
            return None
        lay, pdf_pt = hit
        for ann in reversed(self._get_annots(lay.page_idx)):
            if fitz.Rect(ann.rect.x0 - 4.0, ann.rect.y0 - 4.0, ann.rect.x1 + 4.0, ann.rect.y1 + 4.0).contains(pdf_pt):
                return lay, ann
        return None

    def _insert_text_at(self, lay: PageLayout, pdf_pt: fitz.Point) -> None:
        if self.engine is None:
            return
        pw = lay.rect.width() / max(0.01, lay.scale)
        x0 = max(6.0, min(pdf_pt.x, max(6.0, pw - 90.0)))
        new_rect = fitz.Rect(x0, pdf_pt.y, min(x0 + 220.0, pw - 10.0), pdf_pt.y + 44.0)
        self._open_inline_editor(lay, TextItem(new_rect, "", 13.0, self.tool_color), is_new=True)

    def _insert_image_at(self, lay: PageLayout, pdf_pt: fitz.Point) -> None:
        if self.engine is None:
            return
        img_path, _ = QFileDialog.getOpenFileName(
            self, "Resim Seç", "", "Resimler (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if not img_path:
            return
        try:
            pw, ph = self.engine.page_size(lay.page_idx)
            w = min(220.0, max(40.0, pw - pdf_pt.x - 10.0))
            h = min(160.0, max(40.0, ph - pdf_pt.y - 10.0))
            target = fitz.Rect(pdf_pt.x, pdf_pt.y, pdf_pt.x + w, pdf_pt.y + h)
            self.engine.insert_new_image(lay.page_idx, target, img_path)
            self.invalidate_overlays()
            self.document_modified.emit()
            self.status_message.emit("Resim sayfaya eklendi.")
        except Exception as exc:
            self.status_message.emit(f"Resim eklenemedi: {exc}")

    def _build_context_menu(self, pos: QPointF) -> QMenu | None:
        if self.engine is None or self.engine.page_count <= 0:
            return None

        menu = QMenu(self)
        ic = self._icon_color
        img_hit = self._image_at_pos(pos)

        # ---- OKUMA MODU ----
        if not self.edit_mode:
            if img_hit is not None:
                _, img_item = img_hit
                act_save_img = QAction(get_icon("save", ic, 16), "Resmi Kaydet (PNG)...", self)
                act_save_img.triggered.connect(lambda _c=False, it=img_item: self.export_image_item(it))
                menu.addAction(act_save_img)

                act_copy_img = QAction(get_icon("copy", ic, 16), "Resmi Kopyala", self)
                act_copy_img.triggered.connect(lambda _c=False, it=img_item: self.copy_image_item(it))
                menu.addAction(act_copy_img)

                if self.has_text_selection():
                    menu.addSeparator()

            if self.has_text_selection():
                act_copy = QAction(get_icon("copy", ic, 16), "Kopyala\tCtrl+C", self)
                act_copy.triggered.connect(self.copy_selected_text)
                menu.addAction(act_copy)

                act_hl = QAction(get_icon("highlight", ic, 16), "Seçili Alanı Vurgula", self)
                act_hl.triggered.connect(self._highlight_selection)
                menu.addAction(act_hl)

                menu.addSeparator()

                act_all = QAction("Tümünü Seç\tCtrl+A", self)
                act_all.triggered.connect(self.select_all_text)
                menu.addAction(act_all)

                act_desel = QAction("Seçimi Temizle\tCtrl+Shift+A", self)
                act_desel.triggered.connect(self.clear_read_selection)
                menu.addAction(act_desel)
            elif img_hit is None:
                act_all = QAction("Tümünü Seç\tCtrl+A", self)
                act_all.triggered.connect(self.select_all_text)
                menu.addAction(act_all)
            return menu

        # ---- DÜZENLEME MODU ----
        # 1. Resim üzerine sağ tık (seçili olmasa bile doğrudan seç ve menüyü göster)
        if img_hit is not None:
            lay, img_item = img_hit
            self._close_inline_editor()
            self._selected_annot = None
            self._annot_live_rect = None
            self.annot_bar.hide()
            self._selected_image = (lay.page_idx, img_item)
            self._image_live_rect = fitz.Rect(img_item.rect)
            self._reposition_image_bar()
            self.update()

            act_save_img = QAction(get_icon("save", ic, 16), "Resmi Kaydet (PNG)...", self)
            act_save_img.triggered.connect(self.export_selected_image)
            menu.addAction(act_save_img)

            act_copy_img = QAction(get_icon("copy", ic, 16), "Resmi Kopyala", self)
            act_copy_img.triggered.connect(lambda _c=False, it=img_item: self.copy_image_item(it))
            menu.addAction(act_copy_img)

            menu.addSeparator()

            act_rot = QAction(get_icon("rotate", ic, 16), "Resmi 90° Döndür", self)
            act_rot.triggered.connect(self.rotate_selected_image)
            menu.addAction(act_rot)

            act_rep = QAction(get_icon("replace", ic, 16), "Resmi Değiştir...", self)
            act_rep.triggered.connect(self.replace_selected_image)
            menu.addAction(act_rep)

            act_dup = QAction(get_icon("duplicate", ic, 16), "Resmi Çoğalt (Ctrl+D)", self)
            act_dup.triggered.connect(self.duplicate_selected_image)
            menu.addAction(act_dup)

            menu.addSeparator()

            act_del = QAction(get_icon("trash", "#f05252", 16), "Resmi Sil (Del)", self)
            act_del.triggered.connect(self.delete_selected_image)
            menu.addAction(act_del)
            return menu

        # 2. Açıklama / şekil üzerine sağ tık
        ann_hit = self._annot_at_pos(pos)
        if ann_hit is not None:
            lay, ann_item = ann_hit
            self._close_inline_editor()
            self._selected_image = None
            self._image_live_rect = None
            self.image_bar.hide()
            self._selected_annot = (lay.page_idx, ann_item)
            self._annot_live_rect = fitz.Rect(ann_item.rect)
            self._reposition_annot_bar()
            self.update()

            act_del_a = QAction(get_icon("trash", "#f05252", 16), "Seçili Nesneyi Sil (Del)", self)
            act_del_a.triggered.connect(self.delete_selected_annot)
            menu.addAction(act_del_a)
            return menu

        # 3. Boş alan / sayfa üzeri: Kompakt Sayfa + Hızlı Ekleme menüsü
        hit = self._hit_test_page(pos)
        target_page = hit[0].page_idx if hit is not None else max(0, min(self.current_page, self.engine.page_count - 1))

        if hit is not None:
            lay, pdf_pt = hit
            act_add_txt = QAction(get_icon("add_text", ic, 16), "Metin Ekle", self)
            act_add_txt.triggered.connect(lambda _c=False, l=lay, p=pdf_pt: self._insert_text_at(l, p))
            menu.addAction(act_add_txt)

            act_add_img = QAction(get_icon("add_image", ic, 16), "Resim Ekle...", self)
            act_add_img.triggered.connect(lambda _c=False, l=lay, p=pdf_pt: self._insert_image_at(l, p))
            menu.addAction(act_add_img)

            menu.addSeparator()

        act_rot_r = QAction(get_icon("rotate", ic, 16), "Sayfayı 90° Sağa Döndür", self)
        act_rot_r.triggered.connect(lambda _c=False, p=target_page: self.rotate_page_requested.emit(p, 90))
        menu.addAction(act_rot_r)

        act_rot_l = QAction(get_icon("rotate", ic, 16), "Sayfayı 90° Sola Döndür", self)
        act_rot_l.triggered.connect(lambda _c=False, p=target_page: self.rotate_page_requested.emit(p, -90))
        menu.addAction(act_rot_l)

        menu.addSeparator()

        act_blank = QAction(get_icon("plus", ic, 16), "Boş Sayfa Ekle", self)
        act_blank.triggered.connect(lambda _c=False, p=target_page: self.insert_blank_requested.emit(p))
        menu.addAction(act_blank)

        act_dup_p = QAction(get_icon("duplicate", ic, 16), "Sayfayı Çoğalt", self)
        act_dup_p.triggered.connect(lambda _c=False, p=target_page: self.duplicate_page_requested.emit(p))
        menu.addAction(act_dup_p)

        act_del_p = QAction(get_icon("trash", "#f05252", 16), "Sayfayı Sil", self)
        act_del_p.setEnabled(self.engine.page_count > 1)
        act_del_p.triggered.connect(lambda _c=False, p=target_page: self.delete_page_requested.emit(p))
        menu.addAction(act_del_p)

        return menu

    def _handle_context_menu(self, event: QMouseEvent) -> None:
        menu = self._build_context_menu(event.position())
        if menu is not None and not menu.isEmpty():
            menu.exec(event.globalPosition().toPoint())

    def _highlight_selection(self) -> None:
        if self.engine is None or self._text_sel_page is None or not self.has_text_selection():
            return
        try:
            for s_rect in self._selected_char_rects():
                self.engine.add_highlight(self._text_sel_page, s_rect, self.highlight_color)
            self.clear_read_selection()
            self.invalidate_overlays()
            self.document_modified.emit()
        except Exception as exc:
            self.status_message.emit(f"Vurgulama hatası: {exc}")

    def keyPressEvent(self, event: Any) -> None:
        if event.key() == Qt.Key.Key_Space:
            self._space_held = True
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            return
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            if self.edit_mode and self._selected_image is not None:
                self.delete_selected_image()
                return
            if self.edit_mode and self._selected_annot is not None:
                self.delete_selected_annot()
                return
        if event.key() == Qt.Key.Key_C and (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            if self.copy_selected_text():
                return
        if not self.edit_mode and event.key() == Qt.Key.Key_A and (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.clear_read_selection()
            else:
                self.select_all_text()
            return

        # Seçili resim veya açıklamayı ok tuşlarıyla hassas kaydırma
        if self.edit_mode and self.engine is not None and event.key() in (
            Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down
        ):
            step = 10.0 if (event.modifiers() & Qt.KeyboardModifier.ShiftModifier) else 1.0
            dx = -step if event.key() == Qt.Key.Key_Left else (step if event.key() == Qt.Key.Key_Right else 0.0)
            dy = -step if event.key() == Qt.Key.Key_Up else (step if event.key() == Qt.Key.Key_Down else 0.0)
            if self._selected_image is not None:
                p_idx, img_item = self._selected_image
                cur = self._image_live_rect or img_item.rect
                new_r = fitz.Rect(cur.x0 + dx, cur.y0 + dy, cur.x1 + dx, cur.y1 + dy)
                self.engine.transform_image(p_idx, img_item.xref, new_r, smask=img_item.smask, old_rect=cur)
                self.invalidate_overlays()
                for updated in self._get_images(p_idx):
                    if abs(updated.rect.x0 - new_r.x0) < 6 and abs(updated.rect.y0 - new_r.y0) < 6:
                        self._selected_image = (p_idx, updated)
                        self._image_live_rect = fitz.Rect(updated.rect)
                        break
                self._reposition_image_bar()
                self.document_modified.emit()
                return
            if self._selected_annot is not None:
                p_idx, ann = self._selected_annot
                cur = self._annot_live_rect or ann.rect
                new_r = fitz.Rect(cur.x0 + dx, cur.y0 + dy, cur.x1 + dx, cur.y1 + dy)
                self.engine.update_annot(p_idx, ann.xref, new_rect=new_r)
                self.invalidate_overlays()
                for updated in self._get_annots(p_idx):
                    if abs(updated.rect.x0 - new_r.x0) < 6 and abs(updated.rect.y0 - new_r.y0) < 6:
                        self._selected_annot = (p_idx, updated)
                        self._annot_live_rect = fitz.Rect(updated.rect)
                        break
                self._reposition_annot_bar()
                self.document_modified.emit()
                return

        if self.engine is not None and not event.modifiers():
            count = self.engine.page_count
            key = event.key()
            if key == Qt.Key.Key_Home:
                self.page_jump_requested.emit(0)
                return
            if key == Qt.Key.Key_End:
                self.page_jump_requested.emit(max(0, count - 1))
                return
            if self.view_mode == "single":
                vbar = self.scroll_area.verticalScrollBar()
                if key in (Qt.Key.Key_Right, Qt.Key.Key_PageDown) or (
                    key == Qt.Key.Key_Down and vbar.value() >= vbar.maximum()
                ):
                    self.page_jump_requested.emit(min(count - 1, self.current_page + 1))
                    return
                if key in (Qt.Key.Key_Left, Qt.Key.Key_PageUp) or (
                    key == Qt.Key.Key_Up and vbar.value() <= vbar.minimum()
                ):
                    self.page_jump_requested.emit(max(0, self.current_page - 1))
                    return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event: Any) -> None:
        if event.key() == Qt.Key.Key_Space:
            self._space_held = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
        super().keyReleaseEvent(event)


class PdfScrollArea(QScrollArea):
    """İmleç odaklı Ctrl+Tekerlek yakınlaştırması sağlayan kaydırma alanı."""

    zoom_step_requested = pyqtSignal(float, QPointF)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("pdfScrollArea")
        self.setWidgetResizable(False)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.canvas = PdfCanvasWidget(self)
        self.setWidget(self.canvas)
        self._page_wheel_timer = QElapsedTimer()
        self._page_wheel_timer.start()

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta != 0:
                factor = 1.12 if delta > 0 else (1.0 / 1.12)
                self.zoom_step_requested.emit(factor, event.position())
                event.accept()
                return
        if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - event.angleDelta().y()
            )
            event.accept()
            return
        if (
            not event.modifiers()
            and self.canvas.view_mode == "single"
            and self.canvas.engine is not None
        ):
            dy = event.angleDelta().y()
            vbar = self.verticalScrollBar()
            count = self.canvas.engine.page_count
            if dy < 0 and vbar.value() >= vbar.maximum():
                if self._page_wheel_timer.elapsed() >= 350 and self.canvas.current_page < count - 1:
                    self._page_wheel_timer.restart()
                    self.canvas.page_jump_requested.emit(self.canvas.current_page + 1)
                event.accept()
                return
            if dy > 0 and vbar.value() <= vbar.minimum():
                if self._page_wheel_timer.elapsed() >= 350 and self.canvas.current_page > 0:
                    self._page_wheel_timer.restart()
                    self.canvas.page_jump_requested.emit(self.canvas.current_page - 1)
                event.accept()
                return
        super().wheelEvent(event)
