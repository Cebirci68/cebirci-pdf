"""Linux ve Windows için Adobe Reader tarzı, canlı önizlemeli özel yazdırma penceresi."""

from __future__ import annotations

import os
from collections import OrderedDict
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QEventLoop, QMarginsF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QImage,
    QKeyEvent,
    QPageLayout,
    QPageSize,
    QPainter,
    QPen,
)
from PyQt6.QtPrintSupport import QPrintDialog, QPrinter, QPrinterInfo
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QProgressDialog,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .icons import get_icon
from .theme import get_print_dialog_stylesheet, print_dialog_colors

if TYPE_CHECKING:
    from .pdf_engine import PdfEngine
    from .state import StateManager

PDF_VIRTUAL_PRINTER = "__CEBIRCI_PDF_EXPORT__"

PAPER_SIZES: dict[str, tuple[str, QPageSize.PageSizeId, float, float]] = {
    "A4": ("A4 (210 × 297 mm)", QPageSize.PageSizeId.A4, 210.0, 297.0),
    "A3": ("A3 (297 × 420 mm)", QPageSize.PageSizeId.A3, 297.0, 420.0),
    "A5": ("A5 (148 × 210 mm)", QPageSize.PageSizeId.A5, 148.0, 210.0),
    "Letter": ("Letter (216 × 279 mm)", QPageSize.PageSizeId.Letter, 215.9, 279.4),
    "Legal": ("Legal (216 × 356 mm)", QPageSize.PageSizeId.Legal, 215.9, 355.6),
    "B5": ("B5 (176 × 250 mm)", QPageSize.PageSizeId.B5, 176.0, 250.0),
}

MARGIN_PRESETS: dict[str, tuple[str, float]] = {
    "default": ("Varsayılan (6 mm)", 6.0),
    "normal": ("Normal (10 mm)", 10.0),
    "narrow": ("Dar (5 mm)", 5.0),
    "none": ("Kenarlıksız (0 mm)", 0.0),
}


@dataclass
class PrintSettings:
    """Yazdırma penceresinin tüm ayarlarını tutan veri modeli."""

    printer_name: str = ""
    copies: int = 1
    collate: bool = True
    grayscale: bool = False
    range_mode: str = "all"  # all | current | custom
    custom_range: str = ""
    subset: str = "all"  # all | odd | even
    reverse: bool = False
    layout_mode: str = "size"  # size | multiple | booklet
    size_mode: str = "fit"  # fit | actual | shrink | custom
    custom_scale: int = 100
    nup_preset: str = "4"  # 2 | 4 | 6 | 9 | 16 | custom
    nup_cols: int = 2
    nup_rows: int = 2
    nup_order: str = "h"  # h | hr | v | vr
    draw_border: bool = False
    booklet_subset: str = "both"  # both | front | back
    booklet_binding: str = "left"  # left | right
    orientation: str = "auto"  # auto | portrait | landscape
    paper_key: str = "A4"
    margin_key: str = "default"
    duplex: str = "none"  # none | long | short
    dpi: int = 300
    include_annots: bool = True
    page_delay_enabled: bool = False
    page_delay_seconds: int = 5

    def to_persisted_dict(self) -> dict[str, Any]:
        """Oturumlar arasında saklanacak genel yazdırma tercihlerini döner."""
        d = asdict(self)
        # Belgeye özel alanları saklama
        d.pop("range_mode", None)
        d.pop("custom_range", None)
        d.pop("copies", None)
        return d

    @classmethod
    def from_persisted_dict(cls, raw: dict[str, Any]) -> PrintSettings:
        obj = cls()
        if not isinstance(raw, dict):
            return obj
        valid_fields = set(cls.__dataclass_fields__.keys()) - {"range_mode", "custom_range", "copies"}
        for k, v in raw.items():
            if k in valid_fields:
                try:
                    setattr(obj, k, v)
                except Exception:
                    pass
        if obj.paper_key not in PAPER_SIZES:
            obj.paper_key = "A4"
        if obj.margin_key not in MARGIN_PRESETS:
            obj.margin_key = "default"
        if obj.dpi not in (150, 300, 600):
            obj.dpi = 300
        obj.custom_scale = max(10, min(400, int(obj.custom_scale)))
        obj.nup_cols = max(1, min(8, int(obj.nup_cols)))
        obj.nup_rows = max(1, min(8, int(obj.nup_rows)))
        obj.page_delay_enabled = bool(obj.page_delay_enabled)
        obj.page_delay_seconds = max(2, min(60, int(obj.page_delay_seconds)))
        return obj


@dataclass
class SheetPlan:
    """Yazıcıya veya önizlemeye gidecek tek bir fiziksel kağıt yüzü planı."""

    sheet_index: int
    landscape: bool
    width_mm: float
    height_mm: float
    cols: int
    rows: int
    cells: list[int | None]  # Satır-öncelikli (row-major) 0-tabanlı sayfa indeksleri
    scale_mode: str  # fit | actual | shrink | custom
    custom_scale: float
    draw_border: bool
    margin_mm: float
    gutter_mm: float
    label: str


def parse_page_range(expr: str, total_pages: int) -> list[int]:
    """'1-3, 5, 8-10' biçimindeki sayfa aralığını 0-tabanlı sayfa listesine çevirir."""
    raw = expr.strip()
    if not raw:
        raise ValueError("Sayfa aralığı boş olamaz.")
    indices: list[int] = []
    for part in raw.split(","):
        p = part.strip()
        if not p:
            continue
        if "-" in p:
            a_s, b_s = p.split("-", 1)
            a, b = int(a_s.strip()), int(b_s.strip())
            if a < 1 or b > total_pages or a > b:
                raise ValueError(f"Geçersiz aralık: {p} (1–{total_pages})")
            indices.extend(range(a - 1, b))
        else:
            n = int(p)
            if n < 1 or n > total_pages:
                raise ValueError(f"Geçersiz sayfa: {n} (1–{total_pages})")
            indices.append(n - 1)
    if not indices:
        raise ValueError("En az bir sayfa belirtmelisiniz.")
    return indices


def resolve_page_list(
    settings: PrintSettings,
    total_pages: int,
    current_page: int,
) -> tuple[list[int], str | None]:
    """Ayarlara göre yazdırılacak 0-tabanlı sayfa listesini ve olası doğrulama hatasını döner."""
    if total_pages <= 0:
        return [], "Belgede yazdırılacak sayfa yok."

    if settings.range_mode == "current":
        cur = max(0, min(current_page, total_pages - 1))
        pages = [cur]
    elif settings.range_mode == "custom":
        try:
            pages = parse_page_range(settings.custom_range, total_pages)
        except ValueError as exc:
            return [], str(exc)
    else:
        pages = list(range(total_pages))

    if settings.subset == "odd":
        pages = [p for p in pages if (p + 1) % 2 == 1]
    elif settings.subset == "even":
        pages = [p for p in pages if (p + 1) % 2 == 0]

    if not pages:
        return [], "Seçilen sayfa filtresine uyan sayfa yok."

    if settings.reverse:
        pages = list(reversed(pages))

    return pages, None


def _paper_dims_mm(paper_key: str, landscape: bool) -> tuple[float, float]:
    _, _, w, h = PAPER_SIZES.get(paper_key, PAPER_SIZES["A4"])
    return (h, w) if landscape else (w, h)


def _nup_grid_for_orientation(
    preset: str,
    custom_cols: int,
    custom_rows: int,
    landscape: bool,
) -> tuple[int, int]:
    if preset == "2":
        return (2, 1) if landscape else (1, 2)
    if preset == "4":
        return (2, 2)
    if preset == "6":
        return (3, 2) if landscape else (2, 3)
    if preset == "9":
        return (3, 3)
    if preset == "16":
        return (4, 4)
    return max(1, min(8, custom_cols)), max(1, min(8, custom_rows))


def _place_nup_chunk(chunk: list[int], cols: int, rows: int, order: str) -> list[int | None]:
    """Bir yapraktaki sayfaları seçilen sıraya göre satır-öncelikli hücrelere yerleştirir."""
    grid: list[int | None] = [None] * (cols * rows)
    coords: list[tuple[int, int]] = []
    if order == "h":
        coords = [(r, c) for r in range(rows) for c in range(cols)]
    elif order == "hr":
        coords = [(r, c) for r in range(rows) for c in range(cols - 1, -1, -1)]
    elif order == "v":
        coords = [(r, c) for c in range(cols) for r in range(rows)]
    else:  # vr
        coords = [(r, c) for c in range(cols - 1, -1, -1) for r in range(rows)]

    for idx, page_idx in enumerate(chunk):
        if idx >= len(coords):
            break
        r, c = coords[idx]
        grid[r * cols + c] = page_idx
    return grid


def _best_nup_landscape(
    settings: PrintSettings,
    sample_page_w: float,
    sample_page_h: float,
    margin_mm: float,
) -> bool:
    """Otomatik yönlendirmede N-up için en büyük sayfa ölçeğini veren kağıt yönünü seçer."""
    best_land = False
    best_scale = -1.0
    pw_mm = max(1.0, sample_page_w * 25.4 / 72.0)
    ph_mm = max(1.0, sample_page_h * 25.4 / 72.0)
    for land in (False, True):
        sw, sh = _paper_dims_mm(settings.paper_key, land)
        cols, rows = _nup_grid_for_orientation(
            settings.nup_preset, settings.nup_cols, settings.nup_rows, land
        )
        usable_w = max(10.0, sw - 2.0 * margin_mm - max(0, cols - 1) * 3.0)
        usable_h = max(10.0, sh - 2.0 * margin_mm - max(0, rows - 1) * 3.0)
        cw = usable_w / cols
        ch = usable_h / rows
        sc = min(cw / pw_mm, ch / ph_mm)
        if sc > best_scale:
            best_scale = sc
            best_land = land
    return best_land


def build_sheet_plans(
    settings: PrintSettings,
    engine: PdfEngine,
    current_page: int,
) -> tuple[list[SheetPlan], list[int], str | None]:
    """Yazdırma ayarlarına göre tüm fiziksel yaprak (sheet) planlarını oluşturur."""
    pages, err = resolve_page_list(settings, engine.page_count, current_page)
    if err or not pages:
        return [], [], err

    margin_mm = MARGIN_PRESETS.get(settings.margin_key, MARGIN_PRESETS["default"])[1]
    sheets: list[SheetPlan] = []

    if settings.layout_mode == "size":
        scale_val = max(0.1, min(4.0, settings.custom_scale / 100.0))
        for idx, pno in enumerate(pages):
            pw, ph = engine.page_size(pno)
            if settings.orientation == "portrait":
                land = False
            elif settings.orientation == "landscape":
                land = True
            else:
                land = pw > ph
            sw, sh = _paper_dims_mm(settings.paper_key, land)
            sheets.append(
                SheetPlan(
                    sheet_index=idx,
                    landscape=land,
                    width_mm=sw,
                    height_mm=sh,
                    cols=1,
                    rows=1,
                    cells=[pno],
                    scale_mode=settings.size_mode,
                    custom_scale=scale_val,
                    draw_border=False,
                    margin_mm=margin_mm,
                    gutter_mm=0.0,
                    label=f"Sayfa {pno + 1}",
                )
            )
        return sheets, pages, None

    if settings.layout_mode == "multiple":
        pw0, ph0 = engine.page_size(pages[0])
        if settings.orientation == "portrait":
            land = False
        elif settings.orientation == "landscape":
            land = True
        else:
            land = _best_nup_landscape(settings, pw0, ph0, margin_mm)

        sw, sh = _paper_dims_mm(settings.paper_key, land)
        cols, rows = _nup_grid_for_orientation(
            settings.nup_preset, settings.nup_cols, settings.nup_rows, land
        )
        per_sheet = cols * rows
        for s_idx, start in enumerate(range(0, len(pages), per_sheet)):
            chunk = pages[start : start + per_sheet]
            cells = _place_nup_chunk(chunk, cols, rows, settings.nup_order)
            shown = [str(p + 1) for p in chunk]
            lbl = f"Sayfalar: {', '.join(shown)}" if len(shown) <= 6 else f"Sayfalar: {shown[0]}–{shown[-1]} ({len(shown)})"
            sheets.append(
                SheetPlan(
                    sheet_index=s_idx,
                    landscape=land,
                    width_mm=sw,
                    height_mm=sh,
                    cols=cols,
                    rows=rows,
                    cells=cells,
                    scale_mode="fit",
                    custom_scale=1.0,
                    draw_border=settings.draw_border,
                    margin_mm=margin_mm,
                    gutter_mm=3.0,
                    label=lbl,
                )
            )
        return sheets, pages, None

    # Kitapçık (Booklet) modu — 2 sayfa yan yana, 4'ün katına tamamlanır
    land = settings.orientation != "portrait"
    sw, sh = _paper_dims_mm(settings.paper_key, land)
    padded: list[int | None] = list(pages)
    while len(padded) % 4 != 0:
        padded.append(None)
    n = len(padded)
    right_bind = settings.booklet_binding == "right"

    sides: list[tuple[str, int | None, int | None]] = []
    for k in range(n // 4):
        front_l = padded[n - 1 - 2 * k]
        front_r = padded[2 * k]
        back_l = padded[2 * k + 1]
        back_r = padded[n - 2 - 2 * k]
        if right_bind:
            front_l, front_r = front_r, front_l
            back_l, back_r = back_r, back_l
        if settings.booklet_subset in ("both", "front"):
            sides.append((f"Ön {k + 1}", front_l, front_r))
        if settings.booklet_subset in ("both", "back"):
            sides.append((f"Arka {k + 1}", back_l, back_r))

    for s_idx, (side_tag, left_p, right_p) in enumerate(sides):
        l_txt = f"S.{left_p + 1}" if left_p is not None else "Boş"
        r_txt = f"S.{right_p + 1}" if right_p is not None else "Boş"
        sheets.append(
            SheetPlan(
                sheet_index=s_idx,
                landscape=land,
                width_mm=sw,
                height_mm=sh,
                cols=2,
                rows=1,
                cells=[left_p, right_p],
                scale_mode="fit",
                custom_scale=1.0,
                draw_border=settings.draw_border,
                margin_mm=margin_mm,
                gutter_mm=0.0,
                label=f"Kitapçık ({side_tag}): {l_txt} | {r_txt}",
            )
        )
    return sheets, pages, None


def draw_sheet_to_painter(
    painter: QPainter,
    sheet: SheetPlan,
    paper_rect: QRectF,
    engine: PdfEngine,
    render_dpi: float,
    grayscale: bool,
    include_annots: bool,
    image_cache: OrderedDict[tuple[int, int, bool, bool, int], QImage] | None = None,
    show_margin_guide: bool = False,
) -> float:
    """
    Tek bir yaprağı hem canlı önizleme hem gerçek yazıcı için birebir aynı geometriyle çizer.
    Dönüş değeri: yapraktaki ilk sayfanın uygulanan fiziksel ölçek oranı (1.0 = %100).
    """
    px_per_mm_x = paper_rect.width() / max(1.0, sheet.width_mm)
    px_per_mm_y = paper_rect.height() / max(1.0, sheet.height_mm)

    mx = sheet.margin_mm * px_per_mm_x
    my = sheet.margin_mm * px_per_mm_y
    printable = QRectF(
        paper_rect.left() + mx,
        paper_rect.top() + my,
        max(1.0, paper_rect.width() - 2.0 * mx),
        max(1.0, paper_rect.height() - 2.0 * my),
    )

    if show_margin_guide and sheet.margin_mm > 0.0:
        painter.save()
        guide_pen = QPen(QColor(148, 163, 184, 95), 1.0, Qt.PenStyle.DashLine)
        painter.setPen(guide_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(printable)
        painter.restore()

    gx = sheet.gutter_mm * px_per_mm_x
    gy = sheet.gutter_mm * px_per_mm_y
    cell_w = max(1.0, (printable.width() - max(0, sheet.cols - 1) * gx) / max(1, sheet.cols))
    cell_h = max(1.0, (printable.height() - max(0, sheet.rows - 1) * gy) / max(1, sheet.rows))

    first_scale = 1.0
    got_scale = False

    for idx, pno in enumerate(sheet.cells):
        if pno is None or pno < 0 or pno >= engine.page_count:
            continue
        r = idx // sheet.cols
        c = idx % sheet.cols
        cell_rect = QRectF(
            printable.left() + c * (cell_w + gx),
            printable.top() + r * (cell_h + gy),
            cell_w,
            cell_h,
        )

        pw_pt, ph_pt = engine.page_size(pno)
        natural_w = (pw_pt * 25.4 / 72.0) * px_per_mm_x
        natural_h = (ph_pt * 25.4 / 72.0) * px_per_mm_y
        if natural_w <= 0.1 or natural_h <= 0.1:
            continue

        fit_scale = min(cell_rect.width() / natural_w, cell_rect.height() / natural_h)
        if sheet.scale_mode == "fit":
            scale = fit_scale
        elif sheet.scale_mode == "actual":
            scale = 1.0
        elif sheet.scale_mode == "shrink":
            scale = min(1.0, fit_scale)
        else:
            scale = max(0.1, sheet.custom_scale)

        if not got_scale:
            first_scale = scale
            got_scale = True

        draw_w = natural_w * scale
        draw_h = natural_h * scale
        dest = QRectF(
            cell_rect.left() + (cell_rect.width() - draw_w) * 0.5,
            cell_rect.top() + (cell_rect.height() - draw_h) * 0.5,
            draw_w,
            draw_h,
        )

        # Önbellekli veya doğrudan render
        dpi_bucket = int(max(48, min(600, round(render_dpi))))
        img: QImage | None = None
        if image_cache is not None:
            key = (pno, dpi_bucket, grayscale, include_annots, engine.revision)
            if key in image_cache:
                image_cache.move_to_end(key)
                img = image_cache[key]
            else:
                img = engine.render_page_for_print(
                    pno, dpi=float(dpi_bucket), grayscale=grayscale, include_annots=include_annots
                )
                image_cache[key] = img
                while len(image_cache) > 24:
                    image_cache.popitem(last=False)
        else:
            img = engine.render_page_for_print(
                pno, dpi=float(dpi_bucket), grayscale=grayscale, include_annots=include_annots
            )

        painter.save()
        clip_rect = cell_rect if (sheet.cols > 1 or sheet.rows > 1) else printable
        painter.setClipRect(clip_rect)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.drawImage(dest, img)
        painter.restore()

        if sheet.draw_border:
            painter.save()
            border_w = max(0.75, px_per_mm_x * 0.25)
            painter.setPen(QPen(QColor(120, 128, 140), border_w))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(dest.intersected(clip_rect))
            painter.restore()

    return first_scale


class PrintPreviewCanvas(QWidget):
    """Canlı kağıt önizlemesi çizen, yakınlaştırma ve gölgeli sayfa destekli widget."""

    scale_updated = pyqtSignal(float)

    def __init__(self, engine: PdfEngine, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.engine = engine
        self._sheet: SheetPlan | None = None
        self._grayscale = False
        self._include_annots = True
        self._error_text: str | None = None
        self._zoom = 1.0  # 1.0 = panele sığdır
        self._bg_color = QColor("#0b0d11")
        self._text_color = QColor("#8b94a5")
        self._image_cache: OrderedDict[tuple[int, int, bool, bool, int], QImage] = OrderedDict()
        self.last_effective_scale: float = 1.0
        self.setMinimumSize(300, 340)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def apply_theme(self, c: dict[str, str]) -> None:
        self._bg_color = QColor(c["canvas_bg"])
        self._text_color = QColor(c["text_muted"])
        self.update()

    def set_preview_state(
        self,
        sheet: SheetPlan | None,
        grayscale: bool,
        include_annots: bool,
        error_text: str | None = None,
    ) -> None:
        self._sheet = sheet
        self._grayscale = grayscale
        self._include_annots = include_annots
        self._error_text = error_text
        self.update()

    def set_zoom(self, zoom: float) -> None:
        self._zoom = max(0.5, min(2.5, zoom))
        self.update()

    @property
    def zoom(self) -> float:
        return self._zoom

    def paintEvent(self, _event: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), self._bg_color)

        if self._error_text or self._sheet is None:
            painter.setPen(self._text_color)
            msg = self._error_text or "Önizlenecek sayfa yok."
            painter.drawText(self.rect().adjusted(24, 24, -24, -24), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, msg)
            painter.end()
            return

        sheet = self._sheet
        pad = 22.0
        avail_w = max(40.0, self.width() - 2.0 * pad)
        avail_h = max(40.0, self.height() - 2.0 * pad)
        aspect = sheet.width_mm / max(1.0, sheet.height_mm)

        if avail_w / avail_h > aspect:
            base_h = avail_h
            base_w = base_h * aspect
        else:
            base_w = avail_w
            base_h = base_w / aspect

        paper_w = base_w * self._zoom
        paper_h = base_h * self._zoom
        paper_x = (self.width() - paper_w) * 0.5
        paper_y = (self.height() - paper_h) * 0.5
        paper_rect = QRectF(paper_x, paper_y, paper_w, paper_h)

        # Yumuşak gölge
        shadow_rect = paper_rect.translated(0.0, 4.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 65))
        painter.drawRoundedRect(shadow_rect, 2.0, 2.0)

        # Beyaz kağıt zemini
        painter.setBrush(QColor("#ffffff"))
        painter.setPen(QPen(QColor(100, 116, 139, 110), 1.0))
        painter.drawRect(paper_rect)

        # Önizleme çözünürlüğü (ekran DPR uyumlu, hızlı)
        dpr = max(1.0, float(self.devicePixelRatioF()))
        screen_dpi = (paper_w * dpr) / max(1.0, sheet.width_mm / 25.4)
        preview_dpi = max(72.0, min(220.0, screen_dpi * 1.15))

        painter.save()
        painter.setClipRect(paper_rect)
        new_scale = draw_sheet_to_painter(
            painter=painter,
            sheet=sheet,
            paper_rect=paper_rect,
            engine=self.engine,
            render_dpi=preview_dpi,
            grayscale=self._grayscale,
            include_annots=self._include_annots,
            image_cache=self._image_cache,
            show_margin_guide=True,
        )
        painter.restore()
        painter.end()
        if abs(new_scale - self.last_effective_scale) > 0.002:
            self.last_effective_scale = new_scale
            self.scale_updated.emit(new_scale)


def _configure_printer_layout(printer: QPrinter, paper_key: str, landscape: bool) -> None:
    _, page_size_id, _, _ = PAPER_SIZES.get(paper_key, PAPER_SIZES["A4"])
    orient = (
        QPageLayout.Orientation.Landscape if landscape else QPageLayout.Orientation.Portrait
    )
    layout = QPageLayout(
        QPageSize(page_size_id),
        orient,
        QMarginsF(0.0, 0.0, 0.0, 0.0),
        QPageLayout.Unit.Millimeter,
    )
    layout.setMode(QPageLayout.Mode.FullPageMode)
    printer.setPageLayout(layout)
    printer.setFullPage(True)


class DelayedPrintProgressDialog(QDialog):
    """Aralıklı (gecikmeli) yazdırmada sayfalar arası geri sayım, duraklatma ve iptal penceresi."""

    def __init__(self, total_sheets: int, delay_seconds: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Aralıklı Yazdırılıyor")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setFixedWidth(430)
        self.total_sheets = max(1, total_sheets)
        self.delay_seconds = max(1, delay_seconds)
        self.canceled = False
        self.paused = False
        self._skip_requested = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        self.title_lbl = QLabel(f"Yazdırma hazırlanıyor (0 / {self.total_sheets})...")
        self.title_lbl.setStyleSheet("font-size: 14px; font-weight: 700;")
        lay.addWidget(self.title_lbl)

        self.detail_lbl = QLabel("")
        self.detail_lbl.setWordWrap(True)
        lay.addWidget(self.detail_lbl)

        self.progress = QProgressBar()
        self.progress.setRange(0, self.total_sheets)
        self.progress.setValue(0)
        lay.addWidget(self.progress)

        self.countdown_lbl = QLabel("")
        self.countdown_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.countdown_lbl.setStyleSheet("font-size: 15px; font-weight: 700; padding: 4px 0;")
        lay.addWidget(self.countdown_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.pause_btn = QPushButton("Duraklat")
        self.pause_btn.clicked.connect(self._toggle_pause)
        btn_row.addWidget(self.pause_btn)

        self.now_btn = QPushButton("Şimdi Gönder")
        self.now_btn.setEnabled(False)
        self.now_btn.clicked.connect(self._request_skip)
        btn_row.addWidget(self.now_btn)

        btn_row.addStretch()

        self.cancel_btn = QPushButton("İptal")
        self.cancel_btn.clicked.connect(self._request_cancel)
        btn_row.addWidget(self.cancel_btn)

        lay.addLayout(btn_row)

    def _toggle_pause(self) -> None:
        self.paused = not self.paused
        self.pause_btn.setText("Devam Et" if self.paused else "Duraklat")
        if self.paused:
            self.countdown_lbl.setText("Duraklatıldı — hazır olduğunuzda Devam Et veya Şimdi Gönder'e basın.")

    def _request_skip(self) -> None:
        self._skip_requested = True
        self.paused = False
        self.pause_btn.setText("Duraklat")

    def _request_cancel(self) -> None:
        self.canceled = True

    def closeEvent(self, event: Any) -> None:
        self.canceled = True
        super().closeEvent(event)

    def set_sending(self, idx: int, sheet_label: str) -> None:
        self.title_lbl.setText(f"Yazıcıya gönderiliyor ({idx + 1} / {self.total_sheets})")
        self.detail_lbl.setText(f"İşlenen: {sheet_label}")
        self.progress.setValue(idx)
        self.countdown_lbl.setText("Sayfa yazıcıya aktarılıyor...")
        self.now_btn.setEnabled(False)
        QApplication.processEvents()

    def wait_between_sheets(self, completed_idx: int, next_label: str, wait_ms: int) -> bool:
        """Sonraki sayfaya geçmeden önce geri sayım yapar. İptal edilirse False döner."""
        self.progress.setValue(completed_idx + 1)
        self.title_lbl.setText(f"Bekleniyor ({completed_idx + 1} / {self.total_sheets} gönderildi)")
        self.detail_lbl.setText(
            f"Sonraki: {next_label} — kağıdı çevirmek veya kontrol etmek için bekleyebilirsiniz."
        )
        self._skip_requested = False
        self.now_btn.setEnabled(True)

        remaining_ms = max(0, int(wait_ms))
        step_ms = 100
        loop = QEventLoop(self)
        timer = QTimer(self)
        timer.setInterval(step_ms)

        def _tick() -> None:
            nonlocal remaining_ms
            if self.canceled or self._skip_requested:
                timer.stop()
                loop.quit()
                return
            if not self.paused:
                remaining_ms = max(0, remaining_ms - step_ms)
                sec_left = max(1, (remaining_ms + 999) // 1000) if remaining_ms > 0 else 0
                if remaining_ms <= 0:
                    timer.stop()
                    loop.quit()
                    return
                self.countdown_lbl.setText(f"Sonraki sayfa {sec_left} sn içinde gönderilecek...")

        timer.timeout.connect(_tick)
        sec_init = max(1, (remaining_ms + 999) // 1000) if remaining_ms > 0 else 0
        self.countdown_lbl.setText(f"Sonraki sayfa {sec_init} sn içinde gönderilecek...")
        if remaining_ms > 0:
            timer.start()
            loop.exec()
            timer.stop()

        self.now_btn.setEnabled(False)
        return not self.canceled


def _create_configured_printer(
    engine: PdfEngine,
    settings: PrintSettings,
    is_pdf_export: bool,
    target_pdf: str | None,
    copies: int,
    doc_suffix: str = "",
) -> QPrinter:
    if is_pdf_export:
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(target_pdf))
    else:
        info = QPrinterInfo.printerInfo(settings.printer_name)
        if not info.isNull():
            printer = QPrinter(info, QPrinter.PrinterMode.HighResolution)
        else:
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            if settings.printer_name:
                printer.setPrinterName(settings.printer_name)

    base_name = os.path.basename(engine.path)
    printer.setDocName(f"{base_name}{doc_suffix}")
    printer.setResolution(settings.dpi)
    printer.setCopyCount(max(1, copies))
    printer.setCollateCopies(settings.collate)
    printer.setColorMode(
        QPrinter.ColorMode.GrayScale if settings.grayscale else QPrinter.ColorMode.Color
    )

    if not is_pdf_export:
        if settings.duplex == "long":
            printer.setDuplex(QPrinter.DuplexMode.DuplexLongSide)
        elif settings.duplex == "short":
            printer.setDuplex(QPrinter.DuplexMode.DuplexShortSide)
        else:
            printer.setDuplex(QPrinter.DuplexMode.DuplexNone)
    return printer


def execute_print_job(
    engine: PdfEngine,
    settings: PrintSettings,
    sheets: list[SheetPlan],
    parent: QWidget | None = None,
    output_pdf_path: str | None = None,
    delay_override_ms: int | None = None,
) -> tuple[bool, str]:
    """
    Planlanan yaprakları fiziksel yazıcıya (Linux CUPS / Windows Spooler) veya PDF dosyasına basar.
    Aralıklı yazdırma etkinse her yaprağı ayrı iş olarak gönderip arada bekler.
    Dönüş: (başarılı_mı, kullanıcı_mesajı)
    """
    if not sheets:
        return False, "Yazdırılacak geçerli sayfa bulunamadı."

    is_pdf_export = settings.printer_name == PDF_VIRTUAL_PRINTER
    target_pdf = output_pdf_path

    if is_pdf_export and not target_pdf:
        stem = os.path.splitext(engine.path)[0]
        default_out = f"{stem}_yazdir.pdf"
        chosen, _ = QFileDialog.getSaveFileName(
            parent,
            "PDF Olarak Yazdır / Kaydet",
            default_out,
            "PDF Dosyaları (*.pdf)",
        )
        if not chosen:
            return False, ""
        if not chosen.lower().endswith(".pdf"):
            chosen += ".pdf"
        target_pdf = chosen

    copies = max(1, settings.copies)

    # Aralıklı (gecikmeli) yazdırma: her yaprağı ayrı yazdırma işi olarak gönder ve arada bekle
    if (not is_pdf_export) and settings.page_delay_enabled:
        if copies > 1:
            if settings.collate:
                delayed_sheets = [s for _ in range(copies) for s in sheets]
            else:
                delayed_sheets = [s for s in sheets for _ in range(copies)]
        else:
            delayed_sheets = list(sheets)

        if len(delayed_sheets) > 1:
            delay_sec = max(2, min(60, int(settings.page_delay_seconds)))
            wait_ms = (
                int(delay_override_ms)
                if delay_override_ms is not None
                else (50 if os.environ.get("QT_QPA_PLATFORM") == "offscreen" else delay_sec * 1000)
            )
            dlg: DelayedPrintProgressDialog | None = None
            if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
                dlg = DelayedPrintProgressDialog(len(delayed_sheets), delay_sec, parent=parent)
                dlg.show()

            sent_count = 0
            try:
                for idx, sheet in enumerate(delayed_sheets):
                    if dlg is not None:
                        if dlg.canceled:
                            return False, f"Yazdırma iptal edildi ({sent_count} / {len(delayed_sheets)} yaprak gönderildi)."
                        dlg.set_sending(idx, sheet.label)

                    printer = _create_configured_printer(
                        engine,
                        settings,
                        is_pdf_export=False,
                        target_pdf=None,
                        copies=1,
                        doc_suffix=f" [{idx + 1}/{len(delayed_sheets)}]",
                    )
                    _configure_printer_layout(printer, settings.paper_key, sheet.landscape)

                    painter = QPainter()
                    if not painter.begin(printer):
                        return False, f"Yazıcı başlatılamadı (yaprak {idx + 1}). Yazıcı bağlantısını kontrol edin."
                    try:
                        vp = painter.viewport()
                        paper_rect = QRectF(0.0, 0.0, float(vp.width()), float(vp.height()))
                        draw_sheet_to_painter(
                            painter=painter,
                            sheet=sheet,
                            paper_rect=paper_rect,
                            engine=engine,
                            render_dpi=float(settings.dpi),
                            grayscale=settings.grayscale,
                            include_annots=settings.include_annots,
                            image_cache=None,
                            show_margin_guide=False,
                        )
                    finally:
                        if painter.isActive():
                            painter.end()

                    sent_count += 1

                    if idx < len(delayed_sheets) - 1:
                        next_label = delayed_sheets[idx + 1].label
                        if dlg is not None:
                            if not dlg.wait_between_sheets(idx, next_label, wait_ms):
                                return False, f"Yazdırma iptal edildi ({sent_count} / {len(delayed_sheets)} yaprak gönderildi)."
                        elif wait_ms > 0:
                            loop = QEventLoop()
                            QTimer.singleShot(wait_ms, loop.quit)
                            loop.exec()

                if dlg is not None:
                    dlg.progress.setValue(len(delayed_sheets))
                return True, (
                    f"{sent_count} yaprak {delay_sec} sn arayla yazıcıya gönderildi ({settings.printer_name})."
                )
            except Exception as exc:
                return False, f"Aralıklı yazdırma sırasında hata oluştu:\n{exc}"
            finally:
                if dlg is not None:
                    dlg.close()

    printer = _create_configured_printer(
        engine,
        settings,
        is_pdf_export=is_pdf_export,
        target_pdf=target_pdf,
        copies=copies,
    )

    # Sürücü çoklu kopyayı donanımsal desteklemiyorsa yazılımsal olarak çoğalt
    render_sheets: list[SheetPlan] = list(sheets)
    if (not is_pdf_export) and copies > 1 and not printer.supportsMultipleCopies():
        printer.setCopyCount(1)
        if settings.collate:
            render_sheets = [s for _ in range(copies) for s in sheets]
        else:
            render_sheets = [s for s in sheets for _ in range(copies)]

    _configure_printer_layout(printer, settings.paper_key, render_sheets[0].landscape)

    progress: QProgressDialog | None = None
    if len(render_sheets) > 1 and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
        progress = QProgressDialog(
            f"Sayfalar hazırlanıyor (0 / {len(render_sheets)})...",
            "İptal",
            0,
            len(render_sheets),
            parent,
        )
        progress.setWindowTitle("Yazdırılıyor")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(250)

    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    painter = QPainter()
    try:
        if not painter.begin(printer):
            return False, "Yazıcı başlatılamadı. Yazıcı bağlantısını kontrol edin."

        for idx, sheet in enumerate(render_sheets):
            if progress is not None:
                if progress.wasCanceled():
                    painter.end()
                    printer.abort()
                    return False, "Yazdırma kullanıcı tarafından iptal edildi."
                progress.setLabelText(f"Yazdırılıyor ({idx + 1} / {len(render_sheets)}) — {sheet.label}")
                progress.setValue(idx)
                QApplication.processEvents()

            if idx > 0:
                if sheet.landscape != render_sheets[idx - 1].landscape:
                    _configure_printer_layout(printer, settings.paper_key, sheet.landscape)
                if not printer.newPage():
                    painter.end()
                    return False, "Yazıcıda yeni sayfaya geçilemedi."

            vp = painter.viewport()
            paper_rect = QRectF(0.0, 0.0, float(vp.width()), float(vp.height()))
            draw_sheet_to_painter(
                painter=painter,
                sheet=sheet,
                paper_rect=paper_rect,
                engine=engine,
                render_dpi=float(settings.dpi),
                grayscale=settings.grayscale,
                include_annots=settings.include_annots,
                image_cache=None,
                show_margin_guide=False,
            )

        if progress is not None:
            progress.setValue(len(render_sheets))

        painter.end()
        if is_pdf_export:
            return True, f"PDF olarak kaydedildi ({len(sheets)} yaprak): {target_pdf}"
        return True, f"{len(sheets)} yaprak yazıcıya gönderildi ({settings.printer_name})."
    except Exception as exc:
        if painter.isActive():
            painter.end()
        return False, f"Yazdırma sırasında hata oluştu:\n{exc}"
    finally:
        if progress is not None:
            progress.close()
        QApplication.restoreOverrideCursor()


class CustomPrintDialog(QDialog):
    """Adobe Reader'dan esinlenen, kaydırmasız, kompakt ve canlı önizlemeli yazdırma penceresi."""

    def __init__(
        self,
        engine: PdfEngine,
        current_page: int,
        state_mgr: StateManager | None = None,
        theme_name: str = "dark",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.engine = engine
        self.current_page = max(0, min(current_page, max(0, engine.page_count - 1)))
        self.state_mgr = state_mgr
        self._theme_name = theme_name
        self._colors = print_dialog_colors(theme_name)

        self.setObjectName("customPrintDialog")
        self.setStyleSheet(get_print_dialog_stylesheet(theme_name))
        self.setWindowTitle(f"Yazdır — {os.path.basename(engine.path)}")
        self._compact_height = 575
        self.resize(920, self._compact_height)
        self.setMinimumSize(800, 520)

        self._sheets: list[SheetPlan] = []
        self._selected_pages: list[int] = []
        self._current_sheet_idx: int = 0
        self._printers_by_name: dict[str, QPrinterInfo] = {}
        self._building = True
        self.status_result: str = ""
        self.printed_ok: bool = False

        self._preview_timer = QTimer(self)
        self._preview_timer.setInterval(45)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._rebuild_plan_and_preview)

        self._build_ui()
        self._populate_printers()
        self._restore_saved_settings()
        self._building = False
        self._update_toggle_summaries()
        self._rebuild_plan_and_preview()

    # ------------------------------------------------------------------
    # Arayüz Kurulumu (Kaydırmasız, Kompakt, Katmanlı)
    # ------------------------------------------------------------------
    def _make_card(self, title: str | None = None) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("printCard")
        card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(5)
        if title:
            lbl = QLabel(title)
            lbl.setObjectName("printSectionTitle")
            lay.addWidget(lbl)
        return card, lay

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(8)

        body = QHBoxLayout()
        body.setSpacing(10)
        root.addLayout(body, 1)

        # ---- SOL PANEL: Kaydırmasız Kompakt Ayarlar ----
        left_panel = QWidget()
        left_panel.setFixedWidth(430)
        left_lay = QVBoxLayout(left_panel)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(6)

        # 1. Yazıcı ve Temel Seçenekler Kartı
        c_pr, l_pr = self._make_card("Yazıcı")
        pr_row = QHBoxLayout()
        pr_row.setSpacing(6)
        self.printer_combo = QComboBox()
        self.printer_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.printer_combo.currentIndexChanged.connect(self._on_printer_changed)
        pr_row.addWidget(self.printer_combo, 1)

        self.props_btn = QPushButton("Özellikler")
        self.props_btn.setObjectName("printCompactBtn")
        self.props_btn.setToolTip("Yazıcı sürücüsüne özel gelişmiş ayarları aç")
        self.props_btn.clicked.connect(self._open_system_print_dialog)
        pr_row.addWidget(self.props_btn)
        l_pr.addLayout(pr_row)

        self.printer_info_lbl = QLabel("")
        self.printer_info_lbl.setObjectName("printHintLabel")
        self.printer_info_lbl.hide()
        l_pr.addWidget(self.printer_info_lbl)

        copies_row = QHBoxLayout()
        copies_row.setSpacing(10)
        copies_row.addWidget(QLabel("Kopya:"))
        self.copies_spin = QSpinBox()
        self.copies_spin.setRange(1, 999)
        self.copies_spin.setValue(1)
        self.copies_spin.setFixedWidth(64)
        self.copies_spin.valueChanged.connect(self._on_copies_changed)
        copies_row.addWidget(self.copies_spin)

        self.gray_cb = QCheckBox("Siyah-Beyaz")
        self.gray_cb.toggled.connect(self._schedule_refresh)
        copies_row.addWidget(self.gray_cb)

        self.collate_cb = QCheckBox("Harmanla")
        self.collate_cb.setChecked(True)
        self.collate_cb.setToolTip("Çok kopyalı baskıda sayfaları 1-2-3, 1-2-3 sırasıyla bas")
        copies_row.addWidget(self.collate_cb)
        copies_row.addStretch()
        l_pr.addLayout(copies_row)
        left_lay.addWidget(c_pr)

        # 2. Yazdırılacak Sayfalar Kartı
        c_pg, l_pg = self._make_card(f"Yazdırılacak Sayfalar (Toplam {self.engine.page_count})")
        self.range_group = QButtonGroup(self)

        pg_row = QHBoxLayout()
        pg_row.setSpacing(10)
        self.rb_all = QRadioButton("Tümü")
        self.rb_all.setChecked(True)
        self.rb_current = QRadioButton(f"Geçerli ({self.current_page + 1})")
        self.rb_custom = QRadioButton("Sayfalar:")
        for rb in (self.rb_all, self.rb_current, self.rb_custom):
            self.range_group.addButton(rb)
            rb.toggled.connect(self._on_range_mode_changed)
        pg_row.addWidget(self.rb_all)
        pg_row.addWidget(self.rb_current)
        pg_row.addWidget(self.rb_custom)

        self.range_edit = QLineEdit()
        self.range_edit.setPlaceholderText(f"1-{self.engine.page_count}")
        self.range_edit.setEnabled(False)
        self.range_edit.setMinimumWidth(88)
        self.range_edit.textChanged.connect(self._schedule_refresh)
        pg_row.addWidget(self.range_edit, 1)
        l_pg.addLayout(pg_row)

        self.range_err_lbl = QLabel("")
        self.range_err_lbl.setObjectName("printErrorLabel")
        self.range_err_lbl.hide()
        l_pg.addWidget(self.range_err_lbl)

        # Açılır-kapanır alt küme ve ters sıra bölümü
        self.btn_page_more = QPushButton("▸ Alt küme ve sıralama (Tek/Çift, Ters sıra)")
        self.btn_page_more.setObjectName("printSubToggleBtn")
        self.btn_page_more.setCheckable(True)
        self.btn_page_more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_page_more.toggled.connect(self._on_page_more_toggled)
        l_pg.addWidget(self.btn_page_more)

        self.page_more_box = QWidget()
        pm_lay = QHBoxLayout(self.page_more_box)
        pm_lay.setContentsMargins(2, 2, 0, 0)
        pm_lay.setSpacing(10)
        self.subset_combo = QComboBox()
        self.subset_combo.addItem("Tüm sayfalar", "all")
        self.subset_combo.addItem("Tek sayfalar (1, 3, 5...)", "odd")
        self.subset_combo.addItem("Çift sayfalar (2, 4, 6...)", "even")
        self.subset_combo.currentIndexChanged.connect(self._on_subset_or_reverse_changed)
        pm_lay.addWidget(self.subset_combo, 1)

        self.reverse_cb = QCheckBox("Ters sırada")
        self.reverse_cb.setToolTip("Sayfaları sondan başa doğru yazdır")
        self.reverse_cb.toggled.connect(self._on_subset_or_reverse_changed)
        pm_lay.addWidget(self.reverse_cb)
        self.page_more_box.hide()
        l_pg.addWidget(self.page_more_box)
        left_lay.addWidget(c_pg)

        # 3. Sayfa Boyutlandırma ve Yerleşim Kartı (Boyut / Çoklu / Kitapçık)
        c_sz, l_sz = self._make_card("Sayfa Boyutu ve Yerleşim")
        mode_row = QHBoxLayout()
        mode_row.setSpacing(6)
        self.layout_mode_group = QButtonGroup(self)
        self.layout_mode_group.setExclusive(True)

        self.btn_mode_size = QPushButton("Boyut")
        self.btn_mode_multi = QPushButton("Çoklu")
        self.btn_mode_booklet = QPushButton("Kitapçık")
        for idx, (btn, mkey) in enumerate(
            (
                (self.btn_mode_size, "size"),
                (self.btn_mode_multi, "multiple"),
                (self.btn_mode_booklet, "booklet"),
            )
        ):
            btn.setObjectName("printModeBtn")
            btn.setCheckable(True)
            btn.setProperty("mode_key", mkey)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.layout_mode_group.addButton(btn, idx)
            mode_row.addWidget(btn, 1)
        self.btn_mode_size.setChecked(True)
        self.layout_mode_group.idClicked.connect(self._on_layout_mode_changed)
        l_sz.addLayout(mode_row)

        self.layout_stack = QStackedWidget()
        self.layout_stack.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

        # -- Sekme 0: Boyut (Kompakt 2x2 Grid) --
        w_size = QWidget()
        ws_grid = QGridLayout(w_size)
        ws_grid.setContentsMargins(0, 3, 0, 0)
        ws_grid.setHorizontalSpacing(10)
        ws_grid.setVerticalSpacing(5)
        self.size_group = QButtonGroup(self)
        self.rb_fit = QRadioButton("Sığdır")
        self.rb_fit.setToolTip("Sayfayı yazdırılabilir alana orantılı sığdır")
        self.rb_fit.setChecked(True)
        self.rb_actual = QRadioButton("Gerçek boyut (%100)")
        self.rb_shrink = QRadioButton("Büyük sayfaları küçült")
        self.rb_scale = QRadioButton("Özel:")
        for rb in (self.rb_fit, self.rb_actual, self.rb_shrink, self.rb_scale):
            self.size_group.addButton(rb)
            rb.toggled.connect(self._on_size_mode_changed)

        ws_grid.addWidget(self.rb_fit, 0, 0)
        ws_grid.addWidget(self.rb_actual, 0, 1)
        ws_grid.addWidget(self.rb_shrink, 1, 0)

        sc_row = QHBoxLayout()
        sc_row.setContentsMargins(0, 0, 0, 0)
        sc_row.setSpacing(6)
        sc_row.addWidget(self.rb_scale)
        self.scale_spin = QSpinBox()
        self.scale_spin.setRange(10, 400)
        self.scale_spin.setValue(100)
        self.scale_spin.setSuffix(" %")
        self.scale_spin.setEnabled(False)
        self.scale_spin.setFixedWidth(82)
        self.scale_spin.valueChanged.connect(self._schedule_refresh)
        sc_row.addWidget(self.scale_spin)
        sc_row.addStretch()
        ws_grid.addLayout(sc_row, 1, 1)
        self.layout_stack.addWidget(w_size)

        # -- Sekme 1: Çoklu (Kompakt 2 satırlı Grid) --
        w_multi = QWidget()
        wm_grid = QGridLayout(w_multi)
        wm_grid.setContentsMargins(0, 3, 0, 0)
        wm_grid.setHorizontalSpacing(8)
        wm_grid.setVerticalSpacing(6)

        wm_grid.addWidget(QLabel("Yaprak başına:"), 0, 0)
        nup_top = QHBoxLayout()
        nup_top.setContentsMargins(0, 0, 0, 0)
        nup_top.setSpacing(6)
        self.nup_combo = QComboBox()
        for label, key in (
            ("2 sayfa", "2"),
            ("4 sayfa", "4"),
            ("6 sayfa", "6"),
            ("9 sayfa", "9"),
            ("16 sayfa", "16"),
            ("Özel", "custom"),
        ):
            self.nup_combo.addItem(label, key)
        self.nup_combo.setCurrentIndex(1)
        self.nup_combo.currentIndexChanged.connect(self._on_nup_preset_changed)
        nup_top.addWidget(self.nup_combo, 1)

        self.nup_custom_box = QWidget()
        nc_lay = QHBoxLayout(self.nup_custom_box)
        nc_lay.setContentsMargins(0, 0, 0, 0)
        nc_lay.setSpacing(4)
        self.nup_cols_spin = QSpinBox()
        self.nup_cols_spin.setRange(1, 8)
        self.nup_cols_spin.setValue(2)
        self.nup_cols_spin.setFixedWidth(52)
        self.nup_cols_spin.valueChanged.connect(self._schedule_refresh)
        self.nup_rows_spin = QSpinBox()
        self.nup_rows_spin.setRange(1, 8)
        self.nup_rows_spin.setValue(2)
        self.nup_rows_spin.setFixedWidth(52)
        self.nup_rows_spin.valueChanged.connect(self._schedule_refresh)
        nc_lay.addWidget(self.nup_cols_spin)
        nc_lay.addWidget(QLabel("×"))
        nc_lay.addWidget(self.nup_rows_spin)
        self.nup_custom_box.hide()
        nup_top.addWidget(self.nup_custom_box)
        wm_grid.addLayout(nup_top, 0, 1)

        wm_grid.addWidget(QLabel("Sayfa sırası:"), 1, 0)
        nup_bot = QHBoxLayout()
        nup_bot.setContentsMargins(0, 0, 0, 0)
        nup_bot.setSpacing(8)
        self.nup_order_combo = QComboBox()
        self.nup_order_combo.addItem("Yatay (Soldan Sağa)", "h")
        self.nup_order_combo.addItem("Yatay Ters", "hr")
        self.nup_order_combo.addItem("Dikey (Yukarıdan Aşağı)", "v")
        self.nup_order_combo.addItem("Dikey Ters", "vr")
        self.nup_order_combo.currentIndexChanged.connect(self._schedule_refresh)
        nup_bot.addWidget(self.nup_order_combo, 1)

        self.nup_border_cb = QCheckBox("Kenarlık")
        self.nup_border_cb.setToolTip("Her sayfa çevresine ince kenarlık çiz")
        self.nup_border_cb.toggled.connect(self._schedule_refresh)
        nup_bot.addWidget(self.nup_border_cb)
        wm_grid.addLayout(nup_bot, 1, 1)
        wm_grid.setColumnStretch(1, 1)
        self.layout_stack.addWidget(w_multi)

        # -- Sekme 2: Kitapçık (Kompakt 2 satırlı Grid) --
        w_book = QWidget()
        wb_grid = QGridLayout(w_book)
        wb_grid.setContentsMargins(0, 3, 0, 0)
        wb_grid.setHorizontalSpacing(8)
        wb_grid.setVerticalSpacing(6)

        wb_grid.addWidget(QLabel("Alt küme:"), 0, 0)
        self.book_subset_combo = QComboBox()
        self.book_subset_combo.addItem("İki yüz (Arkalı önlü)", "both")
        self.book_subset_combo.addItem("Yalnızca ön yüzler", "front")
        self.book_subset_combo.addItem("Yalnızca arka yüzler", "back")
        self.book_subset_combo.currentIndexChanged.connect(self._schedule_refresh)
        wb_grid.addWidget(self.book_subset_combo, 0, 1)

        wb_grid.addWidget(QLabel("Ciltleme:"), 1, 0)
        bk_bot = QHBoxLayout()
        bk_bot.setContentsMargins(0, 0, 0, 0)
        bk_bot.setSpacing(8)
        self.book_bind_combo = QComboBox()
        self.book_bind_combo.addItem("Sol ciltleme", "left")
        self.book_bind_combo.addItem("Sağ ciltleme", "right")
        self.book_bind_combo.currentIndexChanged.connect(self._schedule_refresh)
        bk_bot.addWidget(self.book_bind_combo, 1)

        self.book_border_cb = QCheckBox("Kenarlık")
        self.book_border_cb.setToolTip("Sayfa kenarlığını çiz")
        self.book_border_cb.toggled.connect(self._schedule_refresh)
        bk_bot.addWidget(self.book_border_cb)
        wb_grid.addLayout(bk_bot, 1, 1)
        wb_grid.setColumnStretch(1, 1)
        self.layout_stack.addWidget(w_book)

        l_sz.addWidget(self.layout_stack)
        left_lay.addWidget(c_sz)

        # 4. Yönlendirme, Arkalı-Önlü ve Zamanlama Kartı
        c_or, l_or = self._make_card("Yönlendirme, Arkalı-Önlü ve Zamanlama")
        or_row = QHBoxLayout()
        or_row.setSpacing(12)
        self.orient_group = QButtonGroup(self)
        self.rb_or_auto = QRadioButton("Otomatik")
        self.rb_or_auto.setChecked(True)
        self.rb_or_port = QRadioButton("Dikey")
        self.rb_or_land = QRadioButton("Yatay")
        for rb in (self.rb_or_auto, self.rb_or_port, self.rb_or_land):
            self.orient_group.addButton(rb)
            rb.toggled.connect(self._schedule_refresh)
            or_row.addWidget(rb)
        or_row.addStretch()
        l_or.addLayout(or_row)

        dup_row = QHBoxLayout()
        dup_row.setSpacing(8)
        dup_row.addWidget(QLabel("İki yüzlü baskı:"))
        self.duplex_combo = QComboBox()
        self.duplex_combo.addItem("Tek yüze yazdır", "none")
        self.duplex_combo.addItem("İki yüze yazdır (Uzun kenardan çevir)", "long")
        self.duplex_combo.addItem("İki yüze yazdır (Kısa kenardan çevir)", "short")
        self.duplex_combo.currentIndexChanged.connect(self._on_advanced_option_changed)
        dup_row.addWidget(self.duplex_combo, 1)
        l_or.addLayout(dup_row)

        delay_row = QHBoxLayout()
        delay_row.setSpacing(6)
        self.delay_cb = QCheckBox("Sayfalar arası bekleme:")
        self.delay_cb.setToolTip(
            "Her sayfa yazıcıya gönderildikten sonra belirtilen süre bekler (eski yazıcılarda kağıdın arkasını çevirmek için)"
        )
        self.delay_cb.toggled.connect(self._on_delay_toggled)
        delay_row.addWidget(self.delay_cb)

        self.delay_spin = QSpinBox()
        self.delay_spin.setRange(2, 60)
        self.delay_spin.setValue(5)
        self.delay_spin.setSuffix(" sn")
        self.delay_spin.setFixedWidth(68)
        self.delay_spin.setEnabled(False)
        self.delay_spin.setToolTip("Sayfalar arası bekleme süresi (saniye)")
        self.delay_spin.valueChanged.connect(lambda _v: self._update_summary())
        delay_row.addWidget(self.delay_spin)

        delay_note = QLabel("(elle çevirme)")
        delay_note.setObjectName("printHintLabel")
        delay_row.addWidget(delay_note)
        delay_row.addStretch()
        l_or.addLayout(delay_row)
        left_lay.addWidget(c_or)

        # 5. Açılır-Kapanır "Diğer Yazdırma Seçenekleri" (Accordion)
        adv_frame = QFrame()
        adv_frame.setObjectName("printAdvancedBox")
        adv_frame.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        adv_lay = QVBoxLayout(adv_frame)
        adv_lay.setContentsMargins(10, 5, 10, 5)
        adv_lay.setSpacing(5)

        self.btn_advanced_toggle = QPushButton("▸ Diğer Yazdırma Seçenekleri")
        self.btn_advanced_toggle.setObjectName("printAccordionBtn")
        self.btn_advanced_toggle.setCheckable(True)
        self.btn_advanced_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_advanced_toggle.toggled.connect(self._on_advanced_toggled)
        adv_lay.addWidget(self.btn_advanced_toggle)

        self.advanced_content = QWidget()
        ag = QGridLayout(self.advanced_content)
        ag.setContentsMargins(2, 3, 2, 2)
        ag.setHorizontalSpacing(8)
        ag.setVerticalSpacing(5)

        ag.addWidget(QLabel("Kağıt:"), 0, 0)
        self.paper_combo = QComboBox()
        for key, (lbl, _, w_mm, h_mm) in PAPER_SIZES.items():
            short_lbl = f"{key} ({int(round(w_mm))}×{int(round(h_mm))})"
            self.paper_combo.addItem(short_lbl, key)
            self.paper_combo.setItemData(self.paper_combo.count() - 1, lbl, Qt.ItemDataRole.ToolTipRole)
        self.paper_combo.currentIndexChanged.connect(self._on_advanced_option_changed)
        ag.addWidget(self.paper_combo, 0, 1)

        ag.addWidget(QLabel("Kenar:"), 0, 2)
        self.margin_combo = QComboBox()
        for key, (lbl, mm) in MARGIN_PRESETS.items():
            short_m = "Kenarlıksız" if mm <= 0 else f"{lbl.split(' ')[0]} ({int(mm)} mm)"
            self.margin_combo.addItem(short_m, key)
            self.margin_combo.setItemData(self.margin_combo.count() - 1, lbl, Qt.ItemDataRole.ToolTipRole)
        self.margin_combo.currentIndexChanged.connect(self._on_advanced_option_changed)
        ag.addWidget(self.margin_combo, 0, 3)

        ag.addWidget(QLabel("Kalite:"), 1, 0)
        self.dpi_combo = QComboBox()
        self.dpi_combo.addItem("150 DPI", 150)
        self.dpi_combo.addItem("300 DPI", 300)
        self.dpi_combo.addItem("600 DPI", 600)
        self.dpi_combo.setCurrentIndex(1)
        self.dpi_combo.currentIndexChanged.connect(self._on_advanced_option_changed)
        ag.addWidget(self.dpi_combo, 1, 1)

        ag.addWidget(QLabel("İçerik:"), 1, 2)
        self.annots_combo = QComboBox()
        self.annots_combo.addItem("Belge + Notlar", True)
        self.annots_combo.addItem("Yalnızca Belge", False)
        self.annots_combo.currentIndexChanged.connect(self._on_advanced_option_changed)
        ag.addWidget(self.annots_combo, 1, 3)

        ag.setColumnStretch(1, 1)
        ag.setColumnStretch(3, 1)
        self.advanced_content.hide()
        adv_lay.addWidget(self.advanced_content)
        left_lay.addWidget(adv_frame)

        left_lay.addStretch()
        body.addWidget(left_panel)

        # ---- SAĞ PANEL: Canlı Baskı Önizleme ----
        preview_panel = QFrame()
        preview_panel.setObjectName("printPreviewPanel")
        pv_lay = QVBoxLayout(preview_panel)
        pv_lay.setContentsMargins(0, 0, 0, 0)
        pv_lay.setSpacing(0)

        # Üst bilgi şeridi
        pv_header = QFrame()
        pv_header.setObjectName("printPreviewHeader")
        pvh_lay = QHBoxLayout(pv_header)
        pvh_lay.setContentsMargins(12, 8, 12, 8)
        pvh_lay.setSpacing(10)

        self.pv_dim_lbl = QLabel("A4 • 210 × 297 mm • Dikey")
        self.pv_dim_lbl.setStyleSheet("font-weight: 600; font-size: 12px;")
        pvh_lay.addWidget(self.pv_dim_lbl)
        pvh_lay.addStretch()

        self.pv_scale_lbl = QLabel("Ölçek: %100")
        self.pv_scale_lbl.setObjectName("mutedLabel")
        pvh_lay.addWidget(self.pv_scale_lbl)

        self.pv_sheet_lbl = QLabel("")
        self.pv_sheet_lbl.setObjectName("mutedLabel")
        pvh_lay.addWidget(self.pv_sheet_lbl)
        pv_lay.addWidget(pv_header)

        # Önizleme tuvali
        self.preview_canvas = PrintPreviewCanvas(self.engine)
        self.preview_canvas.apply_theme(self._colors)
        self.preview_canvas.scale_updated.connect(lambda _s: self._refresh_scale_label())
        pv_lay.addWidget(self.preview_canvas, 1)

        # Alt gezinme + kaydırıcı + zoom çubuğu
        pv_footer = QFrame()
        pv_footer.setObjectName("printPreviewFooter")
        pvf_lay = QHBoxLayout(pv_footer)
        pvf_lay.setContentsMargins(10, 6, 10, 6)
        pvf_lay.setSpacing(6)

        ic = self._colors["icon"]
        self.btn_first = self._make_icon_btn("first_page", "İlk Yaprak", lambda: self._go_sheet(0), ic)
        self.btn_prev = self._make_icon_btn("chevron_left", "Önceki Yaprak", lambda: self._step_sheet(-1), ic)
        self.sheet_pos_lbl = QLabel("1 / 1")
        self.sheet_pos_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sheet_pos_lbl.setMinimumWidth(58)
        self.sheet_pos_lbl.setStyleSheet("font-weight: 600; font-size: 12px;")
        self.btn_next = self._make_icon_btn("chevron_right", "Sonraki Yaprak", lambda: self._step_sheet(1), ic)
        self.btn_last = self._make_icon_btn("last_page", "Son Yaprak", lambda: self._go_sheet(len(self._sheets) - 1), ic)

        self.sheet_slider = QSlider(Qt.Orientation.Horizontal)
        self.sheet_slider.setObjectName("printPageSlider")
        self.sheet_slider.setRange(0, 0)
        self.sheet_slider.setMinimumWidth(80)
        self.sheet_slider.valueChanged.connect(self._on_slider_moved)

        pvf_lay.addWidget(self.btn_first)
        pvf_lay.addWidget(self.btn_prev)
        pvf_lay.addWidget(self.sheet_pos_lbl)
        pvf_lay.addWidget(self.btn_next)
        pvf_lay.addWidget(self.btn_last)
        pvf_lay.addWidget(self.sheet_slider, 1)

        self.sheet_detail_lbl = QLabel("")
        self.sheet_detail_lbl.setObjectName("mutedLabel")
        self.sheet_detail_lbl.setContentsMargins(4, 0, 4, 0)
        pvf_lay.addWidget(self.sheet_detail_lbl)

        self.btn_pv_out = self._make_icon_btn("zoom_out", "Önizlemeyi Uzaklaştır", lambda: self._zoom_preview(-0.15), ic)
        self.btn_pv_fit = QToolButton()
        self.btn_pv_fit.setText("Sığdır")
        self.btn_pv_fit.setAutoRaise(True)
        self.btn_pv_fit.setFixedHeight(28)
        self.btn_pv_fit.clicked.connect(lambda: self._set_preview_zoom(1.0))
        self.btn_pv_in = self._make_icon_btn("zoom_in", "Önizlemeyi Yakınlaştır", lambda: self._zoom_preview(0.15), ic)

        pvf_lay.addWidget(self.btn_pv_out)
        pvf_lay.addWidget(self.btn_pv_fit)
        pvf_lay.addWidget(self.btn_pv_in)
        pv_lay.addWidget(pv_footer)

        body.addWidget(preview_panel, 1)

        # ---- ALT DÜĞME ÇUBUĞU ----
        bottom = QHBoxLayout()
        bottom.setSpacing(10)

        self.sys_print_btn = QPushButton("Sistem Penceresi...")
        self.sys_print_btn.setIcon(get_icon("settings", ic, 15))
        self.sys_print_btn.setToolTip(
            "Yazıcı sürücüsüne özel gelişmiş ayarlar (kağıt tepsisi, toner tasarrufu vb.) için işletim sistemi yazdırma penceresini açar"
        )
        self.sys_print_btn.clicked.connect(self._open_system_print_dialog)
        bottom.addWidget(self.sys_print_btn)

        self.summary_lbl = QLabel("")
        self.summary_lbl.setObjectName("mutedLabel")
        bottom.addWidget(self.summary_lbl, 1)

        self.cancel_btn = QPushButton("İptal")
        self.cancel_btn.clicked.connect(self.reject)
        bottom.addWidget(self.cancel_btn)

        self.print_btn = QPushButton("Yazdır")
        self.print_btn.setObjectName("primaryBtn")
        self.print_btn.setDefault(True)
        self.print_btn.setIcon(get_icon("print", "#ffffff", 16))
        self.print_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.print_btn.clicked.connect(self._on_print_clicked)
        bottom.addWidget(self.print_btn)

        root.addLayout(bottom)

    def _make_icon_btn(self, icon_name: str, tip: str, slot: Any, color: str) -> QToolButton:
        btn = QToolButton()
        btn.setIcon(get_icon(icon_name, color, 16))
        btn.setIconSize(QSize(16, 16))
        btn.setFixedSize(28, 28)
        btn.setAutoRaise(True)
        btn.setToolTip(tip)
        btn.clicked.connect(slot)
        return btn

    # ------------------------------------------------------------------
    # Yazıcı Listeleme ve Ayar Yükleme / Okuma
    # ------------------------------------------------------------------
    def _populate_printers(self) -> None:
        self.printer_combo.blockSignals(True)
        self.printer_combo.clear()
        self._printers_by_name.clear()

        default_name = ""
        try:
            default_name = QPrinterInfo.defaultPrinterName() or ""
            avail = QPrinterInfo.availablePrinters()
        except Exception:
            avail = []

        default_idx = -1
        for info in avail:
            name = info.printerName()
            if not name:
                continue
            self._printers_by_name[name] = info
            label = f"{name} (Varsayılan)" if name == default_name else name
            self.printer_combo.addItem(label, name)
            if name == default_name:
                default_idx = self.printer_combo.count() - 1

        # Her zaman kullanılabilir sanal PDF çıktısı
        self.printer_combo.addItem("PDF Olarak Kaydet (Cebirci PDF)", PDF_VIRTUAL_PRINTER)

        if default_idx >= 0:
            self.printer_combo.setCurrentIndex(default_idx)
        else:
            self.printer_combo.setCurrentIndex(0)
        self.printer_combo.blockSignals(False)
        self._update_printer_capabilities()

    def _update_printer_capabilities(self) -> None:
        pname = str(self.printer_combo.currentData() or PDF_VIRTUAL_PRINTER)
        is_pdf = pname == PDF_VIRTUAL_PRINTER
        self.duplex_combo.setEnabled(not is_pdf)
        self.copies_spin.setEnabled(not is_pdf)
        self.collate_cb.setEnabled((not is_pdf) and self.copies_spin.value() > 1)
        self.delay_cb.setEnabled(not is_pdf)
        self.delay_spin.setEnabled((not is_pdf) and self.delay_cb.isChecked())
        self.props_btn.setEnabled(not is_pdf)
        self.print_btn.setText("PDF Kaydet..." if is_pdf else "Yazdır")

        if is_pdf:
            if not self._printers_by_name:
                self.printer_info_lbl.setText(
                    "Sistemde kayıtlı fiziksel yazıcı bulunamadı • PDF olarak kaydedilebilir."
                )
            else:
                self.printer_info_lbl.setText("Seçilen yerleşim ve ayarlarla yeni PDF dosyası oluşturur.")
            return

        info = self._printers_by_name.get(pname)
        parts: list[str] = []
        if info is not None and not info.isNull():
            try:
                loc = info.location().strip()
                desc = info.description().strip()
                if info.isDefault():
                    parts.append("Varsayılan yazıcı")
                if loc:
                    parts.append(loc)
                elif desc and desc != pname:
                    parts.append(desc)
                duplex_modes = info.supportedDuplexModes()
                has_duplex = any(
                    m in duplex_modes
                    for m in (QPrinter.DuplexMode.DuplexLongSide, QPrinter.DuplexMode.DuplexShortSide)
                )
                if not has_duplex and len(duplex_modes) > 0:
                    self.duplex_combo.setCurrentIndex(0)
                    self.duplex_combo.setEnabled(False)
                    parts.append("Tek yüz")
            except Exception:
                pass
        self.printer_info_lbl.setText(" • ".join(parts) if parts else "Yazdırmaya hazır")
        self.printer_combo.setToolTip(self.printer_info_lbl.text())

    def _restore_saved_settings(self) -> None:
        if self.state_mgr is None:
            return
        saved = PrintSettings.from_persisted_dict(self.state_mgr.get_print_settings())

        # Yazıcı (kayıtlı yazıcı hâlâ sistemdeyse seç)
        if saved.printer_name:
            idx = self.printer_combo.findData(saved.printer_name)
            if idx >= 0:
                self.printer_combo.setCurrentIndex(idx)

        self.collate_cb.setChecked(bool(saved.collate))
        self.gray_cb.setChecked(bool(saved.grayscale))
        self.reverse_cb.setChecked(bool(saved.reverse))

        sub_idx = self.subset_combo.findData(saved.subset)
        if sub_idx >= 0:
            self.subset_combo.setCurrentIndex(sub_idx)

        if saved.layout_mode == "multiple":
            self.btn_mode_multi.setChecked(True)
            self.layout_stack.setCurrentIndex(1)
        elif saved.layout_mode == "booklet":
            self.btn_mode_booklet.setChecked(True)
            self.layout_stack.setCurrentIndex(2)
        else:
            self.btn_mode_size.setChecked(True)
            self.layout_stack.setCurrentIndex(0)

        if saved.size_mode == "actual":
            self.rb_actual.setChecked(True)
        elif saved.size_mode == "shrink":
            self.rb_shrink.setChecked(True)
        elif saved.size_mode == "custom":
            self.rb_scale.setChecked(True)
            self.scale_spin.setEnabled(True)
        else:
            self.rb_fit.setChecked(True)
        self.scale_spin.setValue(int(saved.custom_scale))

        nup_idx = self.nup_combo.findData(saved.nup_preset)
        if nup_idx >= 0:
            self.nup_combo.setCurrentIndex(nup_idx)
        self.nup_cols_spin.setValue(int(saved.nup_cols))
        self.nup_rows_spin.setValue(int(saved.nup_rows))
        self.nup_custom_box.setVisible(saved.nup_preset == "custom")

        ord_idx = self.nup_order_combo.findData(saved.nup_order)
        if ord_idx >= 0:
            self.nup_order_combo.setCurrentIndex(ord_idx)
        self.nup_border_cb.setChecked(bool(saved.draw_border))
        self.book_border_cb.setChecked(bool(saved.draw_border))

        bs_idx = self.book_subset_combo.findData(saved.booklet_subset)
        if bs_idx >= 0:
            self.book_subset_combo.setCurrentIndex(bs_idx)
        bb_idx = self.book_bind_combo.findData(saved.booklet_binding)
        if bb_idx >= 0:
            self.book_bind_combo.setCurrentIndex(bb_idx)

        if saved.orientation == "portrait":
            self.rb_or_port.setChecked(True)
        elif saved.orientation == "landscape":
            self.rb_or_land.setChecked(True)
        else:
            self.rb_or_auto.setChecked(True)

        p_idx = self.paper_combo.findData(saved.paper_key)
        if p_idx >= 0:
            self.paper_combo.setCurrentIndex(p_idx)
        m_idx = self.margin_combo.findData(saved.margin_key)
        if m_idx >= 0:
            self.margin_combo.setCurrentIndex(m_idx)
        d_idx = self.duplex_combo.findData(saved.duplex)
        if d_idx >= 0 and self.duplex_combo.isEnabled():
            self.duplex_combo.setCurrentIndex(d_idx)
        dpi_idx = self.dpi_combo.findData(saved.dpi)
        if dpi_idx >= 0:
            self.dpi_combo.setCurrentIndex(dpi_idx)
        a_idx = self.annots_combo.findData(bool(saved.include_annots))
        if a_idx >= 0:
            self.annots_combo.setCurrentIndex(a_idx)
        self.delay_cb.setChecked(bool(saved.page_delay_enabled))
        self.delay_spin.setValue(int(saved.page_delay_seconds))
        self._update_printer_capabilities()

    def current_settings(self) -> PrintSettings:
        """Arayüzdeki güncel tüm kontrolleri PrintSettings nesnesi olarak döner."""
        if self.rb_current.isChecked():
            range_mode = "current"
        elif self.rb_custom.isChecked():
            range_mode = "custom"
        else:
            range_mode = "all"

        if self.btn_mode_multi.isChecked():
            layout_mode = "multiple"
        elif self.btn_mode_booklet.isChecked():
            layout_mode = "booklet"
        else:
            layout_mode = "size"

        if self.rb_actual.isChecked():
            size_mode = "actual"
        elif self.rb_shrink.isChecked():
            size_mode = "shrink"
        elif self.rb_scale.isChecked():
            size_mode = "custom"
        else:
            size_mode = "fit"

        if self.rb_or_port.isChecked():
            orientation = "portrait"
        elif self.rb_or_land.isChecked():
            orientation = "landscape"
        else:
            orientation = "auto"

        draw_border = (
            self.nup_border_cb.isChecked()
            if layout_mode == "multiple"
            else self.book_border_cb.isChecked()
        )

        return PrintSettings(
            printer_name=str(self.printer_combo.currentData() or PDF_VIRTUAL_PRINTER),
            copies=int(self.copies_spin.value()),
            collate=self.collate_cb.isChecked(),
            grayscale=self.gray_cb.isChecked(),
            range_mode=range_mode,
            custom_range=self.range_edit.text().strip(),
            subset=str(self.subset_combo.currentData() or "all"),
            reverse=self.reverse_cb.isChecked(),
            layout_mode=layout_mode,
            size_mode=size_mode,
            custom_scale=int(self.scale_spin.value()),
            nup_preset=str(self.nup_combo.currentData() or "4"),
            nup_cols=int(self.nup_cols_spin.value()),
            nup_rows=int(self.nup_rows_spin.value()),
            nup_order=str(self.nup_order_combo.currentData() or "h"),
            draw_border=draw_border,
            booklet_subset=str(self.book_subset_combo.currentData() or "both"),
            booklet_binding=str(self.book_bind_combo.currentData() or "left"),
            orientation=orientation,
            paper_key=str(self.paper_combo.currentData() or "A4"),
            margin_key=str(self.margin_combo.currentData() or "default"),
            duplex=str(self.duplex_combo.currentData() or "none") if self.duplex_combo.isEnabled() else "none",
            dpi=int(self.dpi_combo.currentData() or 300),
            include_annots=bool(self.annots_combo.currentData()),
            page_delay_enabled=bool(self.delay_cb.isChecked()) and self.delay_cb.isEnabled(),
            page_delay_seconds=int(self.delay_spin.value()),
        )

    # ------------------------------------------------------------------
    # Etkileşim & Canlı Önizleme Güncelleme
    # ------------------------------------------------------------------
    def _adjust_height_for_expandables(self) -> None:
        if self._building:
            return
        self.layout().activate()
        needed_h = self.sizeHint().height()
        screen = self.screen() or QApplication.primaryScreen()
        max_h = int(screen.availableGeometry().height() * 0.92) if screen is not None else 760
        if needed_h > self.height():
            self.resize(self.width(), min(needed_h, max_h))
        elif (
            not self.btn_advanced_toggle.isChecked()
            and not self.btn_page_more.isChecked()
            and self.height() > self._compact_height
        ):
            self.resize(self.width(), max(self._compact_height, needed_h))

    def _on_page_more_toggled(self, expanded: bool) -> None:
        self.page_more_box.setVisible(expanded)
        self._update_toggle_summaries()
        self._adjust_height_for_expandables()

    def _on_subset_or_reverse_changed(self) -> None:
        self._update_toggle_summaries()
        self._schedule_refresh()

    def _on_advanced_toggled(self, expanded: bool) -> None:
        self.advanced_content.setVisible(expanded)
        self._update_toggle_summaries()
        self._adjust_height_for_expandables()

    def _on_advanced_option_changed(self) -> None:
        self._update_toggle_summaries()
        self._schedule_refresh()

    def _on_delay_toggled(self, checked: bool) -> None:
        self.delay_spin.setEnabled(checked and self.delay_cb.isEnabled())
        self._update_summary()

    def _update_toggle_summaries(self) -> None:
        # Alt küme & ters sıra özet başlığı
        arrow_pg = "▾" if self.btn_page_more.isChecked() else "▸"
        sub = str(self.subset_combo.currentData() or "all")
        rev = self.reverse_cb.isChecked()
        extras: list[str] = []
        if sub == "odd":
            extras.append("Tek sayfalar")
        elif sub == "even":
            extras.append("Çift sayfalar")
        if rev:
            extras.append("Ters sıra")
        if extras:
            self.btn_page_more.setText(f"{arrow_pg} Alt küme ve sıralama ({', '.join(extras)})")
        else:
            self.btn_page_more.setText(f"{arrow_pg} Alt küme ve sıralama (Tek/Çift, Ters sıra)")

        # Diğer yazdırma seçenekleri özet başlığı
        arrow_adv = "▾" if self.btn_advanced_toggle.isChecked() else "▸"
        paper_key = str(self.paper_combo.currentData() or "A4")
        margin_mm = MARGIN_PRESETS.get(str(self.margin_combo.currentData() or "default"), MARGIN_PRESETS["default"])[1]
        dpi = int(self.dpi_combo.currentData() or 300)
        ann_txt = " • Notlar hariç" if not bool(self.annots_combo.currentData()) else ""
        self.btn_advanced_toggle.setText(
            f"{arrow_adv} Diğer Yazdırma Seçenekleri ({paper_key} • {int(margin_mm)} mm • {dpi} DPI{ann_txt})"
        )

    def _on_slider_moved(self, idx: int) -> None:
        self._go_sheet(idx)
    def _schedule_refresh(self) -> None:
        if self._building:
            return
        self._preview_timer.start()

    def _on_printer_changed(self) -> None:
        self._update_printer_capabilities()
        self._update_toggle_summaries()
        self._schedule_refresh()

    def _on_copies_changed(self, val: int) -> None:
        is_pdf = str(self.printer_combo.currentData() or PDF_VIRTUAL_PRINTER) == PDF_VIRTUAL_PRINTER
        self.collate_cb.setEnabled((not is_pdf) and val > 1)
        self._update_summary()

    def _on_range_mode_changed(self) -> None:
        is_custom = self.rb_custom.isChecked()
        self.range_edit.setEnabled(is_custom)
        if is_custom and not self.range_edit.text().strip():
            self.range_edit.setText(f"{self.current_page + 1}")
            self.range_edit.selectAll()
            self.range_edit.setFocus()
        self._schedule_refresh()

    def _on_layout_mode_changed(self, idx: int) -> None:
        self.layout_stack.setCurrentIndex(idx)
        self._schedule_refresh()

    def _on_size_mode_changed(self) -> None:
        self.scale_spin.setEnabled(self.rb_scale.isChecked())
        self._schedule_refresh()

    def _on_nup_preset_changed(self) -> None:
        is_custom = str(self.nup_combo.currentData()) == "custom"
        self.nup_custom_box.setVisible(is_custom)
        self._schedule_refresh()

    def _rebuild_plan_and_preview(self) -> None:
        if getattr(self.engine.doc, "is_closed", False):
            return
        settings = self.current_settings()
        sheets, pages, err = build_sheet_plans(settings, self.engine, self.current_page)
        self._sheets = sheets
        self._selected_pages = pages

        if err:
            self.range_err_lbl.setText(err)
            self.range_err_lbl.show()
            self.print_btn.setEnabled(False)
            self._current_sheet_idx = 0
            self.preview_canvas.set_preview_state(
                None, settings.grayscale, settings.include_annots, error_text=err
            )
            self._sync_preview_chrome()
            self._update_summary()
            return

        self.range_err_lbl.hide()
        self.print_btn.setEnabled(bool(sheets))
        self._current_sheet_idx = max(0, min(self._current_sheet_idx, len(sheets) - 1))
        self._show_current_sheet(settings)
        self._update_summary()

    def _show_current_sheet(self, settings: PrintSettings | None = None) -> None:
        if settings is None:
            settings = self.current_settings()
        if not self._sheets:
            self.preview_canvas.set_preview_state(None, settings.grayscale, settings.include_annots)
            self._sync_preview_chrome()
            return
        sheet = self._sheets[self._current_sheet_idx]
        self.preview_canvas.set_preview_state(sheet, settings.grayscale, settings.include_annots)
        self._sync_preview_chrome()
        # Boyamadan sonra ölçek yüzdesini tazele
        QTimer.singleShot(0, self._refresh_scale_label)

    def _refresh_scale_label(self) -> None:
        if not self._sheets:
            self.pv_scale_lbl.setText("")
            return
        pct = int(round(self.preview_canvas.last_effective_scale * 100))
        self.pv_scale_lbl.setText(f"Ölçek: %{pct}")

    def _sync_preview_chrome(self) -> None:
        total = len(self._sheets)
        if total == 0:
            self.pv_dim_lbl.setText("Önizleme yok")
            self.pv_sheet_lbl.setText("")
            self.pv_scale_lbl.setText("")
            self.sheet_pos_lbl.setText("0 / 0")
            self.sheet_detail_lbl.setText("")
            self.sheet_slider.blockSignals(True)
            self.sheet_slider.setRange(0, 0)
            self.sheet_slider.setValue(0)
            self.sheet_slider.setEnabled(False)
            self.sheet_slider.blockSignals(False)
            for btn in (self.btn_first, self.btn_prev, self.btn_next, self.btn_last):
                btn.setEnabled(False)
            return

        sheet = self._sheets[self._current_sheet_idx]
        orient_txt = "Yatay" if sheet.landscape else "Dikey"
        paper_key = str(self.paper_combo.currentData() or "A4")
        self.pv_dim_lbl.setText(
            f"{paper_key} • {sheet.width_mm:.0f} × {sheet.height_mm:.0f} mm • {orient_txt}"
        )
        self.pv_sheet_lbl.setText(f"{total} yaprak ({len(self._selected_pages)} sayfa)")
        self.sheet_pos_lbl.setText(f"{self._current_sheet_idx + 1} / {total}")
        self.sheet_detail_lbl.setText(sheet.label)

        self.sheet_slider.blockSignals(True)
        self.sheet_slider.setRange(0, max(0, total - 1))
        self.sheet_slider.setValue(self._current_sheet_idx)
        self.sheet_slider.setEnabled(total > 1)
        self.sheet_slider.blockSignals(False)

        self.btn_first.setEnabled(self._current_sheet_idx > 0)
        self.btn_prev.setEnabled(self._current_sheet_idx > 0)
        self.btn_next.setEnabled(self._current_sheet_idx < total - 1)
        self.btn_last.setEnabled(self._current_sheet_idx < total - 1)

    def _update_summary(self) -> None:
        if not self._sheets:
            self.summary_lbl.setText("")
            return
        settings = self.current_settings()
        total_sheets = len(self._sheets)
        if settings.printer_name == PDF_VIRTUAL_PRINTER:
            self.summary_lbl.setText(
                f"Çıktı: {total_sheets} yaprak • {len(self._selected_pages)} sayfa • {settings.dpi} DPI"
            )
            return
        paper_sheets = total_sheets
        if settings.duplex in ("long", "short"):
            paper_sheets = (total_sheets + 1) // 2
        total_paper = paper_sheets * max(1, settings.copies)
        delay_note = f" • {settings.page_delay_seconds} sn arayla" if settings.page_delay_enabled else ""
        self.summary_lbl.setText(
            f"Tahmini kağıt: {total_paper} yaprak ({len(self._selected_pages)} sayfa × {settings.copies} kopya){delay_note}"
        )

    def _go_sheet(self, idx: int) -> None:
        if not self._sheets:
            return
        clamped = max(0, min(idx, len(self._sheets) - 1))
        if clamped != self._current_sheet_idx:
            self._current_sheet_idx = clamped
            self._show_current_sheet()

    def _step_sheet(self, delta: int) -> None:
        self._go_sheet(self._current_sheet_idx + delta)

    def _zoom_preview(self, delta: float) -> None:
        self._set_preview_zoom(self.preview_canvas.zoom + delta)

    def _set_preview_zoom(self, zoom: float) -> None:
        self.preview_canvas.set_zoom(zoom)
        self.btn_pv_fit.setText("Sığdır" if abs(self.preview_canvas.zoom - 1.0) < 0.02 else f"%{int(round(self.preview_canvas.zoom * 100))}")

    def closeEvent(self, event: Any) -> None:
        self._preview_timer.stop()
        super().closeEvent(event)

    def done(self, result: int) -> None:
        self._preview_timer.stop()
        super().done(result)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        # Metin/sayı alanlarında değilken ok tuşlarıyla yaprak gez
        fw = QApplication.focusWidget()
        in_editor = isinstance(fw, (QLineEdit, QSpinBox))
        if not in_editor:
            if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_PageUp):
                self._step_sheet(-1)
                event.accept()
                return
            if event.key() in (Qt.Key.Key_Right, Qt.Key.Key_PageDown):
                self._step_sheet(1)
                event.accept()
                return
            if event.key() == Qt.Key.Key_Home:
                self._go_sheet(0)
                event.accept()
                return
            if event.key() == Qt.Key.Key_End:
                self._go_sheet(len(self._sheets) - 1)
                event.accept()
                return
        super().keyPressEvent(event)

    # ------------------------------------------------------------------
    # Yazdırma Yürütme ve Sistem Penceresi Yedeği
    # ------------------------------------------------------------------
    def _on_print_clicked(self) -> None:
        settings = self.current_settings()
        sheets, _, err = build_sheet_plans(settings, self.engine, self.current_page)
        if err or not sheets:
            QMessageBox.warning(self, "Yazdırma Hatası", err or "Yazdırılacak sayfa yok.")
            return

        if self.state_mgr is not None:
            self.state_mgr.set_print_settings(settings.to_persisted_dict())

        ok, msg = execute_print_job(self.engine, settings, sheets, parent=self)
        if ok:
            self.printed_ok = True
            self.status_result = msg
            self.accept()
        elif msg:
            QMessageBox.critical(self, "Yazdırma Hatası", msg)

    def _open_system_print_dialog(self) -> None:
        """Yazıcı sürücüsüne özel tepsi/zımba vb. ayarlar için işletim sistemi penceresini açar."""
        settings = self.current_settings()
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        if settings.printer_name and settings.printer_name != PDF_VIRTUAL_PRINTER:
            printer.setPrinterName(settings.printer_name)
        dlg = QPrintDialog(printer, self)
        dlg.setMinMax(1, self.engine.page_count)
        dlg.setOption(QPrintDialog.PrintDialogOption.PrintCurrentPage, True)
        if dlg.exec() != QPrintDialog.DialogCode.Accepted:
            return

        pr_range = printer.printRange()
        if pr_range == QPrinter.PrintRange.PageRange:
            from_p = max(1, printer.fromPage()) - 1
            to_p = min(self.engine.page_count, printer.toPage())
            pages = list(range(from_p, to_p))
        elif pr_range == QPrinter.PrintRange.CurrentPage:
            pages = [self.current_page]
        else:
            pages = list(range(self.engine.page_count))
        if not pages:
            return

        render_dpi = max(150.0, min(600.0, float(printer.resolution() or 300)))
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        painter = QPainter()
        try:
            if not painter.begin(printer):
                raise RuntimeError("Yazıcı başlatılamadı.")
            for i, pno in enumerate(pages):
                if i > 0:
                    printer.newPage()
                qimg = self.engine.render_page_for_print(
                    pno,
                    dpi=render_dpi,
                    grayscale=(printer.colorMode() == QPrinter.ColorMode.GrayScale),
                    include_annots=settings.include_annots,
                )
                rect = painter.viewport()
                scaled = qimg.scaled(
                    rect.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                x = (rect.width() - scaled.width()) // 2
                y = (rect.height() - scaled.height()) // 2
                painter.drawImage(x, y, scaled)
            painter.end()
            self.printed_ok = True
            self.status_result = f"{len(pages)} sayfa sistem yazıcısına gönderildi."
            self.accept()
        except Exception as exc:
            if painter.isActive():
                painter.end()
            QMessageBox.critical(self, "Yazdırma Hatası", f"Belge yazdırılamadı:\n{exc}")
        finally:
            QApplication.restoreOverrideCursor()
