"""PyMuPDF (MuPDF) tabanlı hızlı PDF görüntüleme ve düzenleme motoru."""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pymupdf as fitz
from PyQt6.QtGui import QImage

_BUNDLED_FONTS_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"

# Sistemdeki Türkçe destekli TTF font adayları (Linux + Windows) - Sans / Serif / Mono
_FONT_CANDIDATES: dict[tuple[str, bool, bool], list[str]] = {
    ("sans", False, False): [
        "/usr/share/fonts/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/google-noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/TTF/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf",
        "/usr/share/fonts/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibri.ttf",
        str(_BUNDLED_FONTS_DIR / "NotoSans-Regular.ttf"),
    ],
    ("sans", True, False): [
        "/usr/share/fonts/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/google-noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/calibrib.ttf",
        str(_BUNDLED_FONTS_DIR / "NotoSans-Bold.ttf"),
    ],
    ("sans", False, True): [
        "/usr/share/fonts/noto/NotoSans-Italic.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Italic.ttf",
        "/usr/share/fonts/google-noto/NotoSans-Italic.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-Oblique.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
        "/usr/share/fonts/liberation/LiberationSans-Italic.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf",
        "C:/Windows/Fonts/segoeuii.ttf",
        "C:/Windows/Fonts/ariali.ttf",
        "C:/Windows/Fonts/calibrii.ttf",
        str(_BUNDLED_FONTS_DIR / "NotoSans-Regular.ttf"),
    ],
    ("sans", True, True): [
        "/usr/share/fonts/noto/NotoSans-BoldItalic.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-BoldItalic.ttf",
        "/usr/share/fonts/google-noto/NotoSans-BoldItalic.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-BoldOblique.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf",
        "/usr/share/fonts/liberation/LiberationSans-BoldItalic.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-BoldItalic.ttf",
        "C:/Windows/Fonts/segoeuiz.ttf",
        "C:/Windows/Fonts/arialbi.ttf",
        "C:/Windows/Fonts/calibriz.ttf",
        str(_BUNDLED_FONTS_DIR / "NotoSans-Bold.ttf"),
    ],
    ("serif", False, False): [
        "/usr/share/fonts/noto/NotoSerif-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSerif-Regular.ttf",
        "/usr/share/fonts/google-noto/NotoSerif-Regular.ttf",
        "/usr/share/fonts/liberation/LiberationSerif-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
        "/usr/share/fonts/TTF/DejaVuSerif.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
        "C:/Windows/Fonts/times.ttf",
        "C:/Windows/Fonts/georgia.ttf",
        "C:/Windows/Fonts/cambria.ttc",
    ],
    ("serif", True, False): [
        "/usr/share/fonts/noto/NotoSerif-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf",
        "/usr/share/fonts/google-noto/NotoSerif-Bold.ttf",
        "/usr/share/fonts/liberation/LiberationSerif-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSerif-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "C:/Windows/Fonts/timesbd.ttf",
        "C:/Windows/Fonts/georgiab.ttf",
    ],
    ("serif", False, True): [
        "/usr/share/fonts/noto/NotoSerif-Italic.ttf",
        "/usr/share/fonts/truetype/noto/NotoSerif-Italic.ttf",
        "/usr/share/fonts/liberation/LiberationSerif-Italic.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf",
        "/usr/share/fonts/TTF/DejaVuSerif-Italic.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
        "C:/Windows/Fonts/timesi.ttf",
        "C:/Windows/Fonts/georgiai.ttf",
    ],
    ("serif", True, True): [
        "/usr/share/fonts/noto/NotoSerif-BoldItalic.ttf",
        "/usr/share/fonts/truetype/noto/NotoSerif-BoldItalic.ttf",
        "/usr/share/fonts/liberation/LiberationSerif-BoldItalic.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-BoldItalic.ttf",
        "/usr/share/fonts/TTF/DejaVuSerif-BoldItalic.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-BoldItalic.ttf",
        "C:/Windows/Fonts/timesbi.ttf",
        "C:/Windows/Fonts/georgiaz.ttf",
    ],
    ("mono", False, False): [
        "/usr/share/fonts/noto/NotoSansMono-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansMono-Regular.ttf",
        "/usr/share/fonts/liberation/LiberationMono-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "C:/Windows/Fonts/consola.ttf",
        "C:/Windows/Fonts/cour.ttf",
    ],
    ("mono", True, False): [
        "/usr/share/fonts/noto/NotoSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansMono-Bold.ttf",
        "/usr/share/fonts/liberation/LiberationMono-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "C:/Windows/Fonts/consolab.ttf",
        "C:/Windows/Fonts/courbd.ttf",
    ],
    ("mono", False, True): [
        "/usr/share/fonts/liberation/LiberationMono-Italic.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Italic.ttf",
        "/usr/share/fonts/TTF/DejaVuSansMono-Oblique.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Oblique.ttf",
        "/usr/share/fonts/noto/NotoSansMono-Regular.ttf",
        "C:/Windows/Fonts/consolai.ttf",
        "C:/Windows/Fonts/couri.ttf",
    ],
    ("mono", True, True): [
        "/usr/share/fonts/liberation/LiberationMono-BoldItalic.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-BoldItalic.ttf",
        "/usr/share/fonts/TTF/DejaVuSansMono-BoldOblique.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-BoldOblique.ttf",
        "/usr/share/fonts/noto/NotoSansMono-Bold.ttf",
        "C:/Windows/Fonts/consolaz.ttf",
        "C:/Windows/Fonts/courbi.ttf",
    ],
}

_FONT_CACHE: dict[tuple[str, bool, bool], str | None] = {}


def detect_font_family(pdf_font_name: str) -> str:
    """PDF font adından uygun yazı tipi ailesini (sans / serif / mono) tahmin eder."""
    low = (pdf_font_name or "").lower()
    if any(k in low for k in ("mono", "courier", "consolas", "typewriter")):
        return "mono"
    if any(k in low for k in ("serif", "times", "georgia", "cambria", "garamond", "palatino", "cmr")):
        return "serif"
    return "sans"


def resolve_turkish_font(
    bold: bool = False,
    italic: bool = False,
    family: str = "sans",
) -> tuple[str, str | None]:
    """Türkçe karakterleri eksiksiz destekleyen sistem TTF fontunu bulur."""
    fam = family if family in ("sans", "serif", "mono") else "sans"
    key = (fam, bold, italic)
    if key not in _FONT_CACHE:
        found: str | None = None
        for path in _FONT_CANDIDATES.get(key, []):
            if os.path.isfile(path):
                found = path
                break
        if found is None and (bold or italic):
            for path in _FONT_CANDIDATES.get((fam, False, False), []):
                if os.path.isfile(path):
                    found = path
                    break
        if found is None and fam != "sans":
            for path in _FONT_CANDIDATES.get(("sans", bold, italic), []):
                if os.path.isfile(path):
                    found = path
                    break
        if found is None:
            for path in _FONT_CANDIDATES[("sans", False, False)]:
                if os.path.isfile(path):
                    found = path
                    break
        if found is None:
            bundled = _BUNDLED_FONTS_DIR / ("NotoSans-Bold.ttf" if bold else "NotoSans-Regular.ttf")
            if bundled.is_file():
                found = str(bundled)
        _FONT_CACHE[key] = found

    font_path = _FONT_CACHE[key]
    if font_path:
        tag = f"cebirci_{fam}_{'b' if bold else 'r'}{'i' if italic else ''}"
        return tag, font_path
    return "helv", None


@dataclass
class CharItem:
    char: str
    rect: fitz.Rect
    line_id: int
    block_id: int


@dataclass
class TextItem:
    rect: fitz.Rect
    text: str
    font_size: float
    color_rgb: tuple[float, float, float]
    bold: bool = False
    italic: bool = False
    underline: bool = False
    font_family: str = "sans"
    align: int = fitz.TEXT_ALIGN_LEFT
    origin_y: float = 0.0
    line_count: int = 1


@dataclass
class ImageItem:
    xref: int
    rect: fitz.Rect
    width: int
    height: int
    smask: int = 0


@dataclass
class AnnotItem:
    xref: int
    type_code: int
    type_name: str
    rect: fitz.Rect
    stroke_rgb: tuple[float, float, float] | None
    fill_rgb: tuple[float, float, float] | None
    border_width: float
    opacity: float
    content: str = ""


@dataclass
class SearchHit:
    page_idx: int
    rect: fitz.Rect
    snippet: str = ""


def _tr_lower(s: str) -> str:
    """Türkçe büyük/küçük harf (İ/i, I/ı) uyumlu küçük harfe çevirme."""
    return s.replace("İ", "i").replace("I", "ı").lower()


def _int_color_to_rgb(color_int: int) -> tuple[float, float, float]:
    r = ((color_int >> 16) & 0xFF) / 255.0
    g = ((color_int >> 8) & 0xFF) / 255.0
    b = (color_int & 0xFF) / 255.0
    return (r, g, b)


class PdfEngine:
    """Tek bir PDF belgesinin tüm okuma, önbellek ve düzenleme işlemlerini yönetir."""

    MAX_UNDO = 20
    MAX_UNDO_BYTES = 150 * 1024 * 1024
    LARGE_FILE_THRESHOLD = 60 * 1024 * 1024
    MAX_CACHE = 16

    def __init__(self, path: str, password: str | None = None) -> None:
        self.path = os.path.realpath(path)
        self.doc: fitz.Document = fitz.open(self.path)
        self._password: str | None = None
        if self.doc.needs_pass:
            if not password or not self.doc.authenticate(password):
                self.doc.close()
                raise PermissionError("PDF parolası gerekli veya hatalı.")
            self._password = password

        self.dirty = False
        self.revision = 0
        self._undo_dir: str | None = None
        self._undo_seq = 0
        self._undo_stack: list[str] = []
        self._redo_stack: list[str] = []
        self._render_cache: OrderedDict[tuple[int, float, str, int], QImage] = OrderedDict()
        self._thumb_cache: OrderedDict[tuple[int, int, int], QImage] = OrderedDict()

    def _ensure_undo_dir(self) -> str:
        if self._undo_dir is None:
            self._undo_dir = tempfile.mkdtemp(prefix="cebirci_undo_")
        return self._undo_dir

    def close(self) -> None:
        self._render_cache.clear()
        self._thumb_cache.clear()
        self._undo_stack.clear()
        self._redo_stack.clear()
        try:
            self.doc.close()
        except Exception:
            pass
        if self._undo_dir is not None:
            shutil.rmtree(self._undo_dir, ignore_errors=True)
            self._undo_dir = None

    @property
    def page_count(self) -> int:
        return len(self.doc)

    def page_size(self, page_idx: int) -> tuple[float, float]:
        rect = self.doc[page_idx].rect
        return float(rect.width), float(rect.height)

    def _invalidate_cache(self) -> None:
        self.revision += 1
        self._render_cache.clear()
        self._thumb_cache.clear()

    def _save_snapshot_file(self) -> str:
        self._undo_seq += 1
        snap_path = os.path.join(self._ensure_undo_dir(), f"snap_{self._undo_seq}.pdf")
        self.doc.save(snap_path, garbage=0, deflate=True)
        return snap_path

    def _trim_undo_budget(self) -> None:
        def _size(p: str) -> int:
            try:
                return os.path.getsize(p)
            except OSError:
                return 0

        total = sum(_size(p) for p in self._undo_stack) + sum(_size(p) for p in self._redo_stack)
        while total > self.MAX_UNDO_BYTES and len(self._undo_stack) > 1:
            old = self._undo_stack.pop(0)
            total -= _size(old)
            try:
                os.unlink(old)
            except OSError:
                pass
        while total > self.MAX_UNDO_BYTES and len(self._redo_stack) > 1:
            old = self._redo_stack.pop(0)
            total -= _size(old)
            try:
                os.unlink(old)
            except OSError:
                pass

    def _push_undo(self) -> None:
        try:
            snap_path = self._save_snapshot_file()
            self._undo_stack.append(snap_path)
            try:
                cur_size = os.path.getsize(snap_path)
            except OSError:
                cur_size = 0
            max_keep = 3 if cur_size > self.LARGE_FILE_THRESHOLD else self.MAX_UNDO
            while len(self._undo_stack) > max_keep:
                old = self._undo_stack.pop(0)
                try:
                    os.unlink(old)
                except OSError:
                    pass
            while self._redo_stack:
                old_r = self._redo_stack.pop()
                try:
                    os.unlink(old_r)
                except OSError:
                    pass
            self._trim_undo_budget()
        except Exception:
            pass

    @property
    def can_undo(self) -> bool:
        return len(self._undo_stack) > 0

    @property
    def can_redo(self) -> bool:
        return len(self._redo_stack) > 0

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        cur_snap = self._save_snapshot_file()
        self._redo_stack.append(cur_snap)
        prev_path = self._undo_stack.pop()
        self.doc.close()
        self.doc = fitz.open(prev_path)
        self.dirty = True
        self._invalidate_cache()
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            return False
        cur_snap = self._save_snapshot_file()
        self._undo_stack.append(cur_snap)
        next_path = self._redo_stack.pop()
        self.doc.close()
        self.doc = fitz.open(next_path)
        self.dirty = True
        self._invalidate_cache()
        return True

    def render_page(
        self,
        page_idx: int,
        zoom: float = 1.0,
        dpr: float = 1.0,
        reading_filter: str = "normal",
    ) -> QImage:
        scale = min(6.0, max(0.1, round(zoom * dpr, 2)))
        key = (page_idx, scale, reading_filter, self.revision)
        if key in self._render_cache:
            self._render_cache.move_to_end(key)
            return self._render_cache[key]

        page = self.doc[page_idx]
        mat = fitz.Matrix(scale, scale)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        if reading_filter == "dark":
            pix.invert_irect(pix.irect)
            pix.tint_with(0x16191F, 0xDDE1E8)
        elif reading_filter == "sepia":
            pix.tint_with(0x3B2A1A, 0xF4ECD8)

        final_img = QImage(
            pix.samples,
            pix.width,
            pix.height,
            pix.stride,
            QImage.Format.Format_RGB888,
        ).copy()

        self._render_cache[key] = final_img
        while len(self._render_cache) > self.MAX_CACHE:
            self._render_cache.popitem(last=False)
        return final_img

    def render_page_for_print(
        self,
        page_idx: int,
        dpi: float = 150.0,
        grayscale: bool = False,
        include_annots: bool = True,
    ) -> QImage:
        """Sayfayı yazdırma veya baskı önizlemesi için (açıklama/gri tonlama seçenekli) render eder."""
        page = self.doc[page_idx]
        scale = max(0.25, min(8.5, float(dpi) / 72.0))
        max_dim = max(float(page.rect.width), float(page.rect.height), 1.0)
        if max_dim * scale > 8000.0:
            scale = 8000.0 / max_dim
        mat = fitz.Matrix(scale, scale)
        cs = fitz.csGRAY if grayscale else fitz.csRGB
        pix = page.get_pixmap(matrix=mat, colorspace=cs, alpha=False, annots=include_annots)
        fmt = QImage.Format.Format_Grayscale8 if grayscale else QImage.Format.Format_RGB888
        return QImage(pix.samples, pix.width, pix.height, pix.stride, fmt).copy()

    def render_region(
        self,
        page_idx: int,
        rect: fitz.Rect,
        dpi: int = 240,
        reading_filter: str = "normal",
    ) -> QImage:
        """Belirtilen sayfa bölgesini yüksek çözünürlüklü QImage olarak render eder."""
        page = self.doc[page_idx]
        clip = fitz.Rect(rect) & page.rect
        if clip.is_empty or clip.width < 1.0 or clip.height < 1.0:
            return QImage()
        scale = max(1.0, min(5.0, dpi / 72.0))
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=clip, alpha=False)
        if reading_filter == "dark":
            pix.invert_irect(pix.irect)
            pix.tint_with(0x16191F, 0xDDE1E8)
        elif reading_filter == "sepia":
            pix.tint_with(0x3B2A1A, 0xF4ECD8)
        return QImage(
            pix.samples,
            pix.width,
            pix.height,
            pix.stride,
            QImage.Format.Format_RGB888,
        ).copy()

    def get_page_text(self, page_idx: int) -> str:
        """Sayfadaki tüm metni düz metin olarak döner."""
        return self.doc[page_idx].get_text("text").strip()

    def get_page_chars(self, page_idx: int) -> list[CharItem]:
        """Sayfadaki tüm karakterleri okuma sırasıyla, satır/blok kimlikleri ve kutularıyla döner."""
        page = self.doc[page_idx]
        rot_mat = page.rotation_matrix if page.rotation else fitz.Identity
        info = page.get_text("rawdict", flags=fitz.TEXTFLAGS_RAWDICT)
        chars: list[CharItem] = []
        line_id = 0
        for b_idx, block in enumerate(info.get("blocks", [])):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                has_char = False
                for span in line.get("spans", []):
                    for ch in span.get("chars", []):
                        c = ch.get("c", "")
                        bbox = ch.get("bbox")
                        if not c or not bbox:
                            continue
                        r = fitz.Rect(bbox) * rot_mat
                        if r.is_empty:
                            continue
                        chars.append(CharItem(char=c, rect=r, line_id=line_id, block_id=b_idx))
                        has_char = True
                if has_char:
                    line_id += 1
        return chars

    def render_thumbnail(self, page_idx: int, target_width: int = 136) -> QImage:
        key = (page_idx, target_width, self.revision)
        if key in self._thumb_cache:
            self._thumb_cache.move_to_end(key)
            return self._thumb_cache[key]

        page = self.doc[page_idx]
        w = max(1.0, float(page.rect.width))
        scale = target_width / w
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        img = QImage(
            pix.samples,
            pix.width,
            pix.height,
            pix.stride,
            QImage.Format.Format_RGB888,
        ).copy()

        self._thumb_cache[key] = img
        while len(self._thumb_cache) > 120:
            self._thumb_cache.popitem(last=False)
        return img

    # ------------------------------------------------------------------
    # Metin Okuma, Seçme & Cerrahi Yerinde Düzenleme
    # ------------------------------------------------------------------
    def get_text_in_rect(self, page_idx: int, rect: fitz.Rect) -> str:
        page = self.doc[page_idx]
        raw_rect = rect * page.derotation_matrix if page.rotation else rect
        return page.get_textbox(raw_rect).strip()

    @staticmethod
    def _build_text_item_from_lines(lines_data: list[dict[str, Any]], page_w: float) -> TextItem | None:
        if not lines_data:
            return None
        text_lines = [ld["text"] for ld in lines_data if ld["text"]]
        full_text = "\n".join(text_lines).strip()
        if not full_text:
            return None

        rect = fitz.Rect(lines_data[0]["rect"])
        for ld in lines_data[1:]:
            rect |= ld["rect"]

        sizes = [ld["size"] for ld in lines_data]
        colors = [ld["color"] for ld in lines_data]
        fams = [ld["family"] for ld in lines_data]
        bold_n = sum(1 for ld in lines_data if ld["bold"])
        italic_n = sum(1 for ld in lines_data if ld["italic"])
        avg_size = sum(sizes) / len(sizes)
        dom_color = max(set(colors), key=colors.count)
        dom_fam = max(set(fams), key=fams.count)
        is_bold = bold_n * 2 >= len(lines_data)
        is_italic = italic_n * 2 >= len(lines_data)

        cx = (rect.x0 + rect.x1) / 2.0
        align = fitz.TEXT_ALIGN_LEFT
        if abs(cx - page_w / 2.0) < page_w * 0.10 and rect.x0 > page_w * 0.18:
            align = fitz.TEXT_ALIGN_CENTER
        elif rect.x0 > page_w * 0.60:
            align = fitz.TEXT_ALIGN_RIGHT

        return TextItem(
            rect=rect,
            text=full_text,
            font_size=round(avg_size, 1),
            color_rgb=_int_color_to_rgb(dom_color),
            bold=is_bold,
            italic=is_italic,
            underline=False,
            font_family=dom_fam,
            align=align,
            origin_y=float(lines_data[0]["origin_y"]),
            line_count=len(text_lines),
        )

    def get_text_blocks(self, page_idx: int) -> list[TextItem]:
        page = self.doc[page_idx]
        rot_mat = page.rotation_matrix if page.rotation else fitz.Identity
        page_w = max(1.0, float(page.rect.width))
        info = page.get_text("dict", flags=fitz.TEXTFLAGS_DICT)

        raw_lines: list[dict[str, Any]] = []
        for block in info.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                spans = [s for s in line.get("spans", []) if s.get("text", "")]
                if not spans:
                    continue
                # Satır içi büyük yatay boşluklarda ayrı düzenlenebilir parçalara böl
                spans_sorted = sorted(spans, key=lambda s: (fitz.Rect(s["bbox"]) * rot_mat).x0)
                groups: list[list[dict[str, Any]]] = [[spans_sorted[0]]]
                for sp in spans_sorted[1:]:
                    prev_r = fitz.Rect(groups[-1][-1]["bbox"]) * rot_mat
                    cur_r = fitz.Rect(sp["bbox"]) * rot_mat
                    fs_cur = float(sp.get("size", 11.0))
                    if (cur_r.x0 - prev_r.x1) > max(26.0, fs_cur * 2.4) and groups[-1][-1].get("text", "").strip() and sp.get("text", "").strip():
                        groups.append([sp])
                    else:
                        groups[-1].append(sp)

                for grp in groups:
                    txt = "".join(str(s.get("text", "")) for s in grp).strip()
                    if not txt:
                        continue
                    grect = fitz.Rect(grp[0]["bbox"]) * rot_mat
                    for s in grp[1:]:
                        grect |= (fitz.Rect(s["bbox"]) * rot_mat)

                    non_ws = [s for s in grp if s.get("text", "").strip()] or grp
                    sizes = [float(s.get("size", 11.0)) for s in non_ws]
                    colors = [int(s.get("color", 0)) for s in non_ws]
                    fams = [detect_font_family(str(s.get("font", ""))) for s in non_ws]
                    bold_c = sum(
                        1 for s in non_ws
                        if (int(s.get("flags", 0)) & 16) or ("bold" in str(s.get("font", "")).lower()) or ("black" in str(s.get("font", "")).lower())
                    )
                    italic_c = sum(
                        1 for s in non_ws
                        if (int(s.get("flags", 0)) & 2) or ("italic" in str(s.get("font", "")).lower()) or ("oblique" in str(s.get("font", "")).lower())
                    )
                    orig_pt = fitz.Point(non_ws[0].get("origin", (grect.x0, grect.y1))) * rot_mat
                    raw_lines.append(
                        {
                            "block_no": int(block.get("number", 0)),
                            "rect": grect,
                            "text": txt,
                            "size": sum(sizes) / len(sizes),
                            "color": max(set(colors), key=colors.count),
                            "family": max(set(fams), key=fams.count),
                            "bold": bold_c * 2 >= len(non_ws),
                            "italic": italic_c * 2 >= len(non_ws),
                            "origin_y": float(orig_pt.y),
                        }
                    )

        raw_lines.sort(key=lambda ld: (round(ld["rect"].y0, 1), round(ld["rect"].x0, 1)))
        items: list[TextItem] = []
        if not raw_lines:
            return items

        cur_grp: list[dict[str, Any]] = [raw_lines[0]]
        for ld in raw_lines[1:]:
            prev = cur_grp[-1]
            dy = ld["rect"].y0 - prev["rect"].y1
            same_style = (
                ld["block_no"] == prev["block_no"]
                and abs(ld["size"] - prev["size"]) <= 0.8
                and ld["family"] == prev["family"]
                and ld["bold"] == prev["bold"]
                and ld["color"] == prev["color"]
            )
            x_overlap = min(prev["rect"].x1, ld["rect"].x1) - max(prev["rect"].x0, ld["rect"].x0)
            is_list_start = bool(re.match(r"^([A-Ea-e]\)|\d+[.)]|[•\-–—*])\s", ld["text"]))
            if (
                same_style
                and not is_list_start
                and -ld["size"] * 0.3 <= dy <= prev["size"] * 0.65
                and (x_overlap > 10.0 or abs(ld["rect"].x0 - prev["rect"].x0) <= 18.0)
            ):
                cur_grp.append(ld)
            else:
                built = self._build_text_item_from_lines(cur_grp, page_w)
                if built is not None:
                    items.append(built)
                cur_grp = [ld]

        built_last = self._build_text_item_from_lines(cur_grp, page_w)
        if built_last is not None:
            items.append(built_last)
        return items

    def _sample_background_rgb(self, page: fitz.Page, rect: fitz.Rect) -> tuple[float, float, float]:
        """Metin kutusunun hemen dışındaki kenar piksellerden arka plan rengini örnekler."""
        try:
            pad = 4.0
            clip = fitz.Rect(
                max(page.rect.x0, rect.x0 - pad),
                max(page.rect.y0, rect.y0 - pad),
                min(page.rect.x1, rect.x1 + pad),
                min(page.rect.y1, rect.y1 + pad),
            )
            pix = page.get_pixmap(clip=clip, matrix=fitz.Matrix(1, 1), alpha=False)
            if pix.width < 3 or pix.height < 3:
                return (1.0, 1.0, 1.0)
            samples = pix.samples
            rs, gs, bs = [], [], []
            for x in range(pix.width):
                for y in (0, pix.height - 1):
                    idx = (y * pix.width + x) * 3
                    rs.append(samples[idx])
                    gs.append(samples[idx + 1])
                    bs.append(samples[idx + 2])
            rs.sort()
            gs.sort()
            bs.sort()
            mid = len(rs) // 2
            return (rs[mid] / 255.0, gs[mid] / 255.0, bs[mid] / 255.0)
        except Exception:
            return (1.0, 1.0, 1.0)

    def sample_background_rgb(self, page_idx: int, rect: fitz.Rect) -> tuple[float, float, float]:
        """Belirtilen sayfadaki metin kutusunun arka plan rengini örnekler."""
        return self._sample_background_rgb(self.doc[page_idx], rect)

    @staticmethod
    def _draw_text_with_style(
        page: fitz.Page,
        dest: fitz.Rect,
        text: str,
        font_size: float,
        color_rgb: tuple[float, float, float],
        bold: bool,
        italic: bool,
        underline: bool,
        font_family: str,
        align: int,
        origin_y: float | None = None,
    ) -> None:
        fontname, fontfile = resolve_turkish_font(bold=bold, italic=italic, family=font_family)
        rot_angle = int(page.rotation or 0)
        derot = page.derotation_matrix if rot_angle else fitz.Identity

        # Tek satırlı metinde taban çizgisi (baseline) koruması
        is_single_line = ("\n" not in text) and (align == fitz.TEXT_ALIGN_LEFT) and (rot_angle == 0)
        if is_single_line and fontfile:
            try:
                font_obj = fitz.Font(fontfile=fontfile)
                cur_size = max(5.0, font_size)
                avail_w = max(20.0, dest.width)
                tw_len = font_obj.text_length(text, fontsize=cur_size)
                if tw_len > avail_w * 1.35:
                    # Kutu dar ve tek satır sığmıyorsa çok satırlı insert_textbox kullan
                    is_single_line = False
                else:
                    by = origin_y if (origin_y is not None and dest.y0 <= origin_y <= dest.y1 + 6.0) else (dest.y0 + cur_size * 0.92)
                    tw = fitz.TextWriter(page.rect, color=color_rgb)
                    tw.append(fitz.Point(dest.x0, by), text, font=font_obj, fontsize=cur_size)
                    tw.write_text(page)
                    if underline:
                        uy = by + max(1.0, cur_size * 0.12)
                        page.draw_line(
                            fitz.Point(dest.x0, uy),
                            fitz.Point(dest.x0 + tw_len, uy),
                            color=color_rgb,
                            width=max(0.6, cur_size * 0.07),
                        )
                    return
            except Exception:
                is_single_line = False

        # Çok satırlı veya döndürülmüş sayfa metin kutusu
        dest_raw = dest * derot
        target_box = fitz.Rect(
            dest_raw.x0,
            dest_raw.y0,
            max(dest_raw.x1 + 4.0, dest_raw.x0 + 40.0),
            max(dest_raw.y1 + 6.0, dest_raw.y0 + font_size * 1.5),
        )
        rc = -1
        cur_size = max(5.0, font_size)
        for attempt in range(6):
            box = fitz.Rect(
                target_box.x0,
                target_box.y0,
                target_box.x1,
                target_box.y1 + attempt * font_size * 1.2,
            )
            rc = page.insert_textbox(
                box,
                text,
                fontsize=cur_size,
                fontname=fontname,
                fontfile=fontfile,
                color=color_rgb,
                align=align,
                rotate=rot_angle,
            )
            if rc >= 0:
                break
            cur_size = max(6.0, cur_size * 0.9)

        if rc < 0:
            pt_raw = fitz.Point(dest.x0, dest.y0 + cur_size) * derot
            page.insert_text(
                pt_raw,
                text,
                fontsize=cur_size,
                fontname=fontname,
                fontfile=fontfile,
                color=color_rgb,
                rotate=rot_angle,
            )

        if underline and rot_angle == 0:
            lines = text.splitlines() or [text]
            for li, ln in enumerate(lines):
                if not ln.strip():
                    continue
                ly = dest.y0 + (li + 1) * cur_size * 1.15
                lw = min(dest.width, max(12.0, len(ln) * cur_size * 0.52))
                page.draw_line(
                    fitz.Point(dest.x0, ly),
                    fitz.Point(dest.x0 + lw, ly),
                    color=color_rgb,
                    width=max(0.6, cur_size * 0.07),
                )

    def edit_text_block(
        self,
        page_idx: int,
        orig_rect: fitz.Rect,
        new_text: str,
        font_size: float = 12.0,
        color_rgb: tuple[float, float, float] = (0.0, 0.0, 0.0),
        bold: bool = False,
        italic: bool = False,
        align: int = fitz.TEXT_ALIGN_LEFT,
        fill_bg: bool = False,
        target_rect: fitz.Rect | None = None,
        underline: bool = False,
        font_family: str = "sans",
        bg_color_rgb: tuple[float, float, float] | None = None,
        origin_y: float | None = None,
    ) -> None:
        self._push_undo()
        page = self.doc[page_idx]
        derot = page.derotation_matrix if page.rotation else fitz.Identity

        # Cerrahi glyph silme: komşu çizgilere, tablo kenarlıklarına ve arka plan rengine dokunma
        raw_orig = orig_rect * derot
        inset_y = min(0.6, raw_orig.height * 0.06)
        redact_rect = fitz.Rect(
            raw_orig.x0 - 0.5,
            raw_orig.y0 + inset_y,
            raw_orig.x1 + 0.5,
            max(raw_orig.y0 + inset_y + 1.0, raw_orig.y1 - inset_y),
        )
        page.add_redact_annot(redact_rect, fill=None)
        page.apply_redactions(
            images=fitz.PDF_REDACT_IMAGE_NONE,
            graphics=fitz.PDF_REDACT_LINE_ART_NONE,
            text=fitz.PDF_REDACT_TEXT_REMOVE,
        )

        dest = target_rect if target_rect is not None else orig_rect
        cleaned = new_text.strip()
        if cleaned:
            if fill_bg:
                bg = bg_color_rgb if bg_color_rgb is not None else self._sample_background_rgb(page, dest)
                dest_raw = dest * derot
                page.draw_rect(dest_raw, color=None, fill=bg)

            shifted_origin_y = origin_y
            if origin_y is not None and target_rect is not None:
                shifted_origin_y = origin_y + (target_rect.y0 - orig_rect.y0)

            self._draw_text_with_style(
                page,
                dest,
                cleaned,
                font_size=font_size,
                color_rgb=color_rgb,
                bold=bold,
                italic=italic,
                underline=underline,
                font_family=font_family,
                align=align,
                origin_y=shifted_origin_y,
            )

        self.dirty = True
        self._invalidate_cache()

    def add_text_box(
        self,
        page_idx: int,
        rect: fitz.Rect,
        text: str,
        font_size: float = 13.0,
        color_rgb: tuple[float, float, float] = (0.0, 0.0, 0.0),
        bold: bool = False,
        italic: bool = False,
        align: int = fitz.TEXT_ALIGN_LEFT,
        underline: bool = False,
        font_family: str = "sans",
        fill_bg: bool = False,
        bg_color_rgb: tuple[float, float, float] | None = None,
    ) -> None:
        cleaned = text.strip()
        if not cleaned:
            return
        self._push_undo()
        page = self.doc[page_idx]
        if fill_bg:
            derot = page.derotation_matrix if page.rotation else fitz.Identity
            bg = bg_color_rgb if bg_color_rgb is not None else (1.0, 1.0, 1.0)
            page.draw_rect(rect * derot, color=None, fill=bg)
        self._draw_text_with_style(
            page,
            rect,
            cleaned,
            font_size=font_size,
            color_rgb=color_rgb,
            bold=bold,
            italic=italic,
            underline=underline,
            font_family=font_family,
            align=align,
        )
        self.dirty = True
        self._invalidate_cache()

    # ------------------------------------------------------------------
    # Gömülü Resim Seçme, Taşıma, Boyutlandırma, Silme & Ekleme
    # ------------------------------------------------------------------
    def get_page_images(self, page_idx: int) -> list[ImageItem]:
        page = self.doc[page_idx]
        rot_mat = page.rotation_matrix if page.rotation else fitz.Identity
        items: list[ImageItem] = []
        seen: set[tuple[int, int, int, int, int]] = set()

        for info in page.get_images(full=True):
            xref = int(info[0])
            smask = int(info[1])
            width = int(info[2])
            height = int(info[3])
            # page.delete_image() silinen resmi 1x1 şeffaf placeholder ile değiştirir; bunları gizle
            if width <= 1 and height <= 1:
                continue
            try:
                rects = page.get_image_rects(xref)
            except Exception:
                rects = []
            for r in rects:
                vr = fitz.Rect(r) * rot_mat
                if vr.is_empty or vr.width < 2 or vr.height < 2:
                    continue
                sig = (xref, round(vr.x0), round(vr.y0), round(vr.x1), round(vr.y1))
                if sig in seen:
                    continue
                seen.add(sig)
                items.append(
                    ImageItem(
                        xref=xref,
                        rect=vr,
                        width=width,
                        height=height,
                        smask=smask,
                    )
                )
        return items

    def _extract_image_pixmap(self, xref: int, smask: int = 0) -> fitz.Pixmap:
        base_pix = fitz.Pixmap(self.doc, xref)
        if smask > 0:
            try:
                mask_pix = fitz.Pixmap(self.doc, smask)
                if base_pix.n > 3:
                    base_pix = fitz.Pixmap(fitz.csRGB, base_pix)
                pix = fitz.Pixmap(base_pix, mask_pix)
            except Exception:
                pix = base_pix
        else:
            pix = base_pix
        if pix.n - pix.alpha > 3:
            pix = fitz.Pixmap(fitz.csRGB, pix)
        return pix

    def delete_image(
        self,
        page_idx: int,
        xref: int,
        old_rect: fitz.Rect | None = None,
    ) -> None:
        self._push_undo()
        page = self.doc[page_idx]
        derot = page.derotation_matrix if page.rotation else fitz.Identity
        target = (old_rect * derot) if old_rect is not None else None
        if target is None:
            try:
                rects = page.get_image_rects(xref)
                if rects:
                    target = rects[0]
            except Exception:
                target = None

        if target is not None and not target.is_empty:
            clip = fitz.Rect(
                target.x0 + 0.5,
                target.y0 + 0.5,
                max(target.x0 + 1.0, target.x1 - 0.5),
                max(target.y0 + 1.0, target.y1 - 0.5),
            )
            page.add_redact_annot(clip, fill=None)
            page.apply_redactions(
                images=fitz.PDF_REDACT_IMAGE_REMOVE,
                graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                text=fitz.PDF_REDACT_TEXT_NONE,
            )
        else:
            page.delete_image(xref)
        self.dirty = True
        self._invalidate_cache()

    def transform_image(
        self,
        page_idx: int,
        xref: int,
        new_rect: fitz.Rect,
        smask: int = 0,
        old_rect: fitz.Rect | None = None,
    ) -> None:
        self._push_undo()
        page = self.doc[page_idx]
        derot = page.derotation_matrix if page.rotation else fitz.Identity
        rot_angle = int(page.rotation or 0) % 360
        full_pix = self._extract_image_pixmap(xref, smask=smask)

        target = (old_rect * derot) if old_rect is not None else None
        if target is None:
            try:
                rects = page.get_image_rects(xref)
                if rects:
                    target = rects[0]
            except Exception:
                target = None

        if target is not None and not target.is_empty:
            clip = fitz.Rect(
                target.x0 + 0.5,
                target.y0 + 0.5,
                max(target.x0 + 1.0, target.x1 - 0.5),
                max(target.y0 + 1.0, target.y1 - 0.5),
            )
            page.add_redact_annot(clip, fill=None)
            page.apply_redactions(
                images=fitz.PDF_REDACT_IMAGE_REMOVE,
                graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                text=fitz.PDF_REDACT_TEXT_NONE,
            )
        else:
            page.delete_image(xref)

        page.wrap_contents()
        page.insert_image(new_rect * derot, pixmap=full_pix, rotate=rot_angle, keep_proportion=False)
        self.dirty = True
        self._invalidate_cache()

    def insert_new_image(self, page_idx: int, rect: fitz.Rect, image_path: str) -> None:
        self._push_undo()
        page = self.doc[page_idx]
        derot = page.derotation_matrix if page.rotation else fitz.Identity
        rot_angle = int(page.rotation or 0) % 360
        page.insert_image(rect * derot, filename=image_path, rotate=rot_angle, keep_proportion=True)
        self.dirty = True
        self._invalidate_cache()

    def insert_image_bytes(
        self,
        page_idx: int,
        rect: fitz.Rect,
        img_bytes: bytes,
        keep_proportion: bool = True,
    ) -> None:
        self._push_undo()
        page = self.doc[page_idx]
        derot = page.derotation_matrix if page.rotation else fitz.Identity
        rot_angle = int(page.rotation or 0) % 360
        page.insert_image(rect * derot, stream=img_bytes, rotate=rot_angle, keep_proportion=keep_proportion)
        self.dirty = True
        self._invalidate_cache()

    def rotate_image(
        self,
        page_idx: int,
        xref: int,
        old_rect: fitz.Rect,
        delta: int = 90,
        smask: int = 0,
    ) -> fitz.Rect:
        self._push_undo()
        page = self.doc[page_idx]
        derot = page.derotation_matrix if page.rotation else fitz.Identity
        rot_angle = (int(page.rotation or 0) + delta) % 360
        full_pix = self._extract_image_pixmap(xref, smask=smask)
        raw_old = old_rect * derot
        clip = fitz.Rect(
            raw_old.x0 + 0.5,
            raw_old.y0 + 0.5,
            max(raw_old.x0 + 1.0, raw_old.x1 - 0.5),
            max(raw_old.y0 + 1.0, raw_old.y1 - 0.5),
        )
        page.add_redact_annot(clip, fill=None)
        page.apply_redactions(
            images=fitz.PDF_REDACT_IMAGE_REMOVE,
            graphics=fitz.PDF_REDACT_LINE_ART_NONE,
            text=fitz.PDF_REDACT_TEXT_NONE,
        )
        page.wrap_contents()
        cx, cy = (old_rect.x0 + old_rect.x1) / 2.0, (old_rect.y0 + old_rect.y1) / 2.0
        if delta % 180 != 0:
            nw, nh = old_rect.height, old_rect.width
        else:
            nw, nh = old_rect.width, old_rect.height
        new_rect = fitz.Rect(cx - nw / 2.0, cy - nh / 2.0, cx + nw / 2.0, cy + nh / 2.0)
        page.insert_image(new_rect * derot, pixmap=full_pix, rotate=rot_angle, keep_proportion=False)
        self.dirty = True
        self._invalidate_cache()
        return new_rect

    def replace_image(
        self,
        page_idx: int,
        xref: int,
        old_rect: fitz.Rect,
        new_image_path: str,
    ) -> None:
        self._push_undo()
        page = self.doc[page_idx]
        derot = page.derotation_matrix if page.rotation else fitz.Identity
        rot_angle = int(page.rotation or 0) % 360
        raw_old = old_rect * derot
        clip = fitz.Rect(
            raw_old.x0 + 0.5,
            raw_old.y0 + 0.5,
            max(raw_old.x0 + 1.0, raw_old.x1 - 0.5),
            max(raw_old.y0 + 1.0, raw_old.y1 - 0.5),
        )
        page.add_redact_annot(clip, fill=None)
        page.apply_redactions(
            images=fitz.PDF_REDACT_IMAGE_REMOVE,
            graphics=fitz.PDF_REDACT_LINE_ART_NONE,
            text=fitz.PDF_REDACT_TEXT_NONE,
        )
        page.wrap_contents()
        page.insert_image(raw_old, filename=new_image_path, rotate=rot_angle, keep_proportion=True)
        self.dirty = True
        self._invalidate_cache()

    def export_single_image(self, xref: int, out_path: str, smask: int = 0) -> None:
        pix = self._extract_image_pixmap(xref, smask=smask)
        pix.save(out_path)

    # ------------------------------------------------------------------
    # Açıklamalar, Çizimler, Vurgular, Silgi, Beyazlatma & Kalıcı Karartma
    # ------------------------------------------------------------------
    _EDITABLE_ANNOT_TYPES = {
        "Highlight", "Underline", "StrikeOut", "Squiggly",
        "Square", "Circle", "Line", "Ink", "Text", "FreeText",
        "Stamp", "Polygon", "PolyLine",
    }

    def get_page_annots(self, page_idx: int) -> list[AnnotItem]:
        page = self.doc[page_idx]
        rot_mat = page.rotation_matrix if page.rotation else fitz.Identity
        items: list[AnnotItem] = []
        for annot in page.annots() or []:
            t_code, t_name = int(annot.type[0]), str(annot.type[1])
            if t_name not in self._EDITABLE_ANNOT_TYPES:
                continue
            r = fitz.Rect(annot.rect) * rot_mat
            cols = annot.colors or {}
            st = cols.get("stroke")
            fl = cols.get("fill")
            stroke_rgb = (float(st[0]), float(st[1]), float(st[2])) if st and len(st) >= 3 else None
            fill_rgb = (float(fl[0]), float(fl[1]), float(fl[2])) if fl and len(fl) >= 3 else None
            bw = float((annot.border or {}).get("width", 1.5))
            op = float(annot.opacity if annot.opacity is not None and annot.opacity >= 0 else 1.0)
            content = str((annot.info or {}).get("content", "") or "")
            items.append(
                AnnotItem(
                    xref=int(annot.xref),
                    type_code=t_code,
                    type_name=t_name,
                    rect=r,
                    stroke_rgb=stroke_rgb,
                    fill_rgb=fill_rgb,
                    border_width=bw,
                    opacity=op,
                    content=content,
                )
            )
        return items

    def delete_annot(self, page_idx: int, xref: int) -> bool:
        page = self.doc[page_idx]
        for annot in page.annots() or []:
            if int(annot.xref) == xref:
                self._push_undo()
                page.delete_annot(annot)
                self.dirty = True
                self._invalidate_cache()
                return True
        return False

    def update_annot(
        self,
        page_idx: int,
        xref: int,
        new_rect: fitz.Rect | None = None,
        stroke_rgb: tuple[float, float, float] | None = None,
        fill_rgb: tuple[float, float, float] | None = None,
        border_width: float | None = None,
        opacity: float | None = None,
        content: str | None = None,
    ) -> bool:
        page = self.doc[page_idx]
        target = None
        for annot in page.annots() or []:
            if int(annot.xref) == xref:
                target = annot
                break
        if target is None:
            return False

        self._push_undo()
        t_name = str(target.type[1])
        derot = page.derotation_matrix if page.rotation else fitz.Identity

        # Line ve Ink için köşe noktalarını yeni dikdörtgene ölçekle
        if new_rect is not None and t_name in ("Line", "Ink"):
            raw_new = new_rect * derot
            old_r = fitz.Rect(target.rect)
            old_w = max(1.0, old_r.width)
            old_h = max(1.0, old_r.height)
            sx = raw_new.width / old_w
            sy = raw_new.height / old_h
            cols = target.colors or {}
            cur_stroke = stroke_rgb or (tuple(cols["stroke"][:3]) if cols.get("stroke") else (0.23, 0.51, 0.96))
            cur_bw = border_width if border_width is not None else float((target.border or {}).get("width", 2.0))
            cur_op = opacity if opacity is not None else float(target.opacity if target.opacity is not None and target.opacity >= 0 else 1.0)
            verts = target.vertices or []

            if t_name == "Line" and len(verts) >= 2:
                p1 = fitz.Point(raw_new.x0 + (verts[0][0] - old_r.x0) * sx, raw_new.y0 + (verts[0][1] - old_r.y0) * sy)
                p2 = fitz.Point(raw_new.x0 + (verts[1][0] - old_r.x0) * sx, raw_new.y0 + (verts[1][1] - old_r.y0) * sy)
                page.delete_annot(target)
                na = page.add_line_annot(p1, p2)
                na.set_line_ends(fitz.PDF_ANNOT_LE_NONE, fitz.PDF_ANNOT_LE_CLOSED_ARROW)
            elif t_name == "Ink" and verts:
                new_paths = [
                    [(raw_new.x0 + (pt[0] - old_r.x0) * sx, raw_new.y0 + (pt[1] - old_r.y0) * sy) for pt in path]
                    for path in verts
                ]
                page.delete_annot(target)
                na = page.add_ink_annot(new_paths)
            else:
                na = target

            na.set_colors(stroke=cur_stroke)
            na.set_border(width=cur_bw)
            if 0.0 <= cur_op <= 1.0:
                na.set_opacity(cur_op)
            na.update()
            self.dirty = True
            self._invalidate_cache()
            return True

        if new_rect is not None:
            target.set_rect(new_rect * derot)
        if stroke_rgb is not None or fill_rgb is not None:
            cols = target.colors or {}
            st = stroke_rgb if stroke_rgb is not None else cols.get("stroke")
            fl = fill_rgb if fill_rgb is not None else cols.get("fill")
            kwargs: dict[str, Any] = {}
            if st is not None:
                kwargs["stroke"] = tuple(st[:3])
            if fl is not None:
                kwargs["fill"] = tuple(fl[:3])
            if kwargs:
                target.set_colors(**kwargs)
        if border_width is not None:
            target.set_border(width=max(0.5, border_width))
        if opacity is not None:
            target.set_opacity(max(0.05, min(1.0, opacity)))
        if content is not None:
            target.set_info(content=content)
        target.update()
        self.dirty = True
        self._invalidate_cache()
        return True

    def erase_at(self, page_idx: int, pdf_rect: fitz.Rect) -> int:
        page = self.doc[page_idx]
        rot_mat = page.rotation_matrix if page.rotation else fitz.Identity
        to_delete = []
        for annot in page.annots() or []:
            t_name = str(annot.type[1])
            if t_name not in self._EDITABLE_ANNOT_TYPES:
                continue
            ar = fitz.Rect(annot.rect) * rot_mat
            if ar.intersects(pdf_rect):
                to_delete.append(annot)
        if not to_delete:
            return 0
        self._push_undo()
        for annot in to_delete:
            page.delete_annot(annot)
        self.dirty = True
        self._invalidate_cache()
        return len(to_delete)

    def apply_whiteout(
        self,
        page_idx: int,
        rect: fitz.Rect,
        fill_rgb: tuple[float, float, float] | None = None,
    ) -> None:
        self._push_undo()
        page = self.doc[page_idx]
        derot = page.derotation_matrix if page.rotation else fitz.Identity
        bg = fill_rgb if fill_rgb is not None else self._sample_background_rgb(page, rect)
        page.add_redact_annot(rect * derot, fill=bg)
        page.apply_redactions(
            images=fitz.PDF_REDACT_IMAGE_REMOVE,
            graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
            text=fitz.PDF_REDACT_TEXT_REMOVE,
        )
        self.dirty = True
        self._invalidate_cache()
    def add_highlight(
        self,
        page_idx: int,
        rect: fitz.Rect,
        color_rgb: tuple[float, float, float] = (1.0, 0.92, 0.23),
        underline: bool = False,
    ) -> None:
        self._push_undo()
        page = self.doc[page_idx]
        derot = page.derotation_matrix if page.rotation else fitz.Identity
        raw_rect = rect * derot
        if underline:
            annot = page.add_underline_annot(raw_rect)
        else:
            annot = page.add_highlight_annot(raw_rect)
        annot.set_colors(stroke=color_rgb)
        annot.update()
        self.dirty = True
        self._invalidate_cache()

    def add_ink_stroke(
        self,
        page_idx: int,
        points: list[tuple[float, float]],
        color_rgb: tuple[float, float, float] = (0.92, 0.25, 0.2),
        width: float = 2.5,
    ) -> None:
        if len(points) < 2:
            return
        self._push_undo()
        page = self.doc[page_idx]
        derot = page.derotation_matrix if page.rotation else fitz.Identity
        raw_pts = [(p.x, p.y) for p in (fitz.Point(x, y) * derot for x, y in points)]
        annot = page.add_ink_annot([raw_pts])
        annot.set_colors(stroke=color_rgb)
        annot.set_border(width=width)
        annot.update()
        self.dirty = True
        self._invalidate_cache()

    def add_shape(
        self,
        page_idx: int,
        kind: str,
        p1: fitz.Point,
        p2: fitz.Point,
        color_rgb: tuple[float, float, float] = (0.23, 0.51, 0.96),
        width: float = 2.2,
        fill_rgb: tuple[float, float, float] | None = None,
        fill_opacity: float = 1.0,
    ) -> None:
        self._push_undo()
        page = self.doc[page_idx]
        derot = page.derotation_matrix if page.rotation else fitz.Identity
        rp1, rp2 = p1 * derot, p2 * derot
        rect = fitz.Rect(min(rp1.x, rp2.x), min(rp1.y, rp2.y), max(rp1.x, rp2.x), max(rp1.y, rp2.y))
        if kind == "rect":
            annot = page.add_rect_annot(rect)
        elif kind == "ellipse":
            annot = page.add_circle_annot(rect)
        else:
            annot = page.add_line_annot(rp1, rp2)
            annot.set_line_ends(fitz.PDF_ANNOT_LE_NONE, fitz.PDF_ANNOT_LE_CLOSED_ARROW)
        if fill_rgb is not None and kind in ("rect", "ellipse"):
            annot.set_colors(stroke=color_rgb, fill=fill_rgb)
            if 0.0 < fill_opacity < 1.0:
                annot.set_opacity(fill_opacity)
        else:
            annot.set_colors(stroke=color_rgb)
        annot.set_border(width=width)
        annot.update()
        self.dirty = True
        self._invalidate_cache()

    def add_sticky_note(self, page_idx: int, point: fitz.Point, text: str) -> None:
        if not text.strip():
            return
        self._push_undo()
        page = self.doc[page_idx]
        derot = page.derotation_matrix if page.rotation else fitz.Identity
        annot = page.add_text_annot(point * derot, text.strip(), icon="Note")
        annot.update()
        self.dirty = True
        self._invalidate_cache()

    def apply_redaction(self, page_idx: int, rect: fitz.Rect) -> None:
        self._push_undo()
        page = self.doc[page_idx]
        derot = page.derotation_matrix if page.rotation else fitz.Identity
        page.add_redact_annot(rect * derot, fill=(0.0, 0.0, 0.0))
        page.apply_redactions()
        self.dirty = True
        self._invalidate_cache()

    # ------------------------------------------------------------------
    # Sayfa Yönetimi (Döndür, Sil, Çoğalt, Boş Ekle, Sırala, Birleştir, Ayır)
    # ------------------------------------------------------------------
    def rotate_page(self, page_idx: int, delta: int = 90) -> None:
        self._push_undo()
        page = self.doc[page_idx]
        page.set_rotation((page.rotation + delta) % 360)
        self.dirty = True
        self._invalidate_cache()

    def delete_page(self, page_idx: int) -> bool:
        if self.page_count <= 1:
            return False
        self._push_undo()
        self.doc.delete_page(page_idx)
        self.dirty = True
        self._invalidate_cache()
        return True

    def duplicate_page(self, page_idx: int) -> None:
        self._push_undo()
        self.doc.fullcopy_page(page_idx, page_idx + 1)
        self.dirty = True
        self._invalidate_cache()

    def insert_blank_page(self, page_idx: int, after: bool = True) -> int:
        self._push_undo()
        ref = self.doc[page_idx].rect
        pos = page_idx + 1 if after else page_idx
        self.doc.new_page(pno=pos, width=ref.width, height=ref.height)
        self.dirty = True
        self._invalidate_cache()
        return pos

    def move_page(self, src_idx: int, dst_idx: int) -> None:
        if src_idx == dst_idx:
            return
        self._push_undo()
        if dst_idx > src_idx:
            to = dst_idx + 1
            if to >= self.page_count:
                to = -1
        else:
            to = dst_idx
        self.doc.move_page(src_idx, to)
        self.dirty = True
        self._invalidate_cache()

    def merge_pdf(self, other_path: str, insert_at: int | None = None, password: str | None = None) -> int:
        other = fitz.open(other_path)
        try:
            if other.needs_pass:
                if not password or not other.authenticate(password):
                    raise PermissionError("Birleştirilecek PDF parola korumalı veya parola hatalı.")
            added = len(other)
            self._push_undo()
            start_at = self.page_count if insert_at is None else insert_at
            self.doc.insert_pdf(other, start_at=start_at)
        finally:
            other.close()
        self.dirty = True
        self._invalidate_cache()
        return added

    def extract_pages(self, page_indices: list[int], out_path: str) -> None:
        out_doc = fitz.open()
        for idx in page_indices:
            if 0 <= idx < self.page_count:
                out_doc.insert_pdf(self.doc, from_page=idx, to_page=idx)
        out_doc.save(out_path, garbage=3, deflate=True)
        out_doc.close()

    def export_page_image(self, page_idx: int, out_path: str, dpi: int = 200) -> None:
        scale = dpi / 72.0
        pix = self.doc[page_idx].get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        pix.save(out_path)

    def crop_page(self, page_idx: int, rect: fitz.Rect, all_pages: bool = False) -> None:
        self._push_undo()
        targets = range(self.page_count) if all_pages else [page_idx]
        for idx in targets:
            page = self.doc[idx]
            derot = page.derotation_matrix if page.rotation else fitz.Identity
            raw_r = (rect * derot) & page.mediabox
            if not raw_r.is_empty and raw_r.width >= 20 and raw_r.height >= 20:
                page.set_cropbox(raw_r)
        self.dirty = True
        self._invalidate_cache()

    def add_watermark(
        self,
        text: str,
        font_size: float = 44.0,
        color_rgb: tuple[float, float, float] = (0.55, 0.58, 0.65),
        opacity: float = 0.22,
        angle: float = 45.0,
        page_indices: list[int] | None = None,
    ) -> int:
        cleaned = text.strip()
        if not cleaned:
            return 0
        self._push_undo()
        _, fontfile = resolve_turkish_font(bold=True, family="sans")
        font_obj = fitz.Font(fontfile=fontfile) if fontfile else fitz.Font("helv")
        targets = page_indices if page_indices is not None else list(range(self.page_count))
        count = 0
        for idx in targets:
            if not (0 <= idx < self.page_count):
                continue
            page = self.doc[idx]
            pw, ph = float(page.rect.width), float(page.rect.height)
            rot = int(page.rotation or 0) % 360
            derot = page.derotation_matrix if rot else fitz.Identity

            fs = float(font_size)
            tw_len = font_obj.text_length(cleaned, fontsize=fs)
            max_w = max(60.0, pw * 0.78)
            if tw_len > max_w and tw_len > 0:
                fs = max(14.0, fs * (max_w / tw_len))
                tw_len = font_obj.text_length(cleaned, fontsize=fs)

            center_raw = fitz.Point(pw / 2.0, ph / 2.0) * derot
            tw = fitz.TextWriter(page.mediabox, color=color_rgb, opacity=max(0.05, min(0.95, opacity)))
            start_pt = fitz.Point(center_raw.x - tw_len / 2.0, center_raw.y + fs * 0.35)
            tw.append(start_pt, cleaned, font=font_obj, fontsize=fs)
            eff_angle = angle - rot
            if abs(eff_angle % 360) > 0.5:
                morph = (center_raw, fitz.Matrix(eff_angle))
                tw.write_text(page, morph=morph, overlay=True)
            else:
                tw.write_text(page, overlay=True)
            count += 1
        if count > 0:
            self.dirty = True
            self._invalidate_cache()
        return count

    def add_page_numbers(
        self,
        position: str = "bottom_center",
        fmt: str = "{n} / {total}",
        start_num: int = 1,
        font_size: float = 10.5,
        color_rgb: tuple[float, float, float] = (0.25, 0.28, 0.34),
    ) -> int:
        self._push_undo()
        tag, fontfile = resolve_turkish_font(family="sans")
        font_obj = fitz.Font(fontfile=fontfile) if fontfile else fitz.Font("helv")
        total = self.page_count
        for idx in range(total):
            page = self.doc[idx]
            pw, ph = float(page.rect.width), float(page.rect.height)
            rot = int(page.rotation or 0) % 360
            derot = page.derotation_matrix if rot else fitz.Identity
            label = fmt.format(n=start_num + idx, total=total + start_num - 1)
            tw_len = font_obj.text_length(label, fontsize=font_size)
            margin_x, margin_y = 28.0, 22.0
            if "top" in position:
                y = margin_y + font_size
            else:
                y = ph - margin_y
            if "left" in position:
                x = margin_x
            elif "right" in position:
                x = pw - margin_x - tw_len
            else:
                x = (pw - tw_len) / 2.0
            pt_raw = fitz.Point(x, y) * derot
            page.insert_text(
                pt_raw,
                label,
                fontsize=font_size,
                fontname=tag,
                fontfile=fontfile,
                color=color_rgb,
                rotate=rot,
            )
        self.dirty = True
        self._invalidate_cache()
        return total

    def export_to_docx(
        self,
        out_path: str,
        mode: str = "exact",
        page_indices: list[int] | None = None,
    ) -> None:
        """PDF sayfa düzenini koruyarak Word (.docx) aktarır."""
        from .docx_exporter import export_pdf_to_docx

        export_pdf_to_docx(self.doc, out_path, mode=mode, page_indices=page_indices)

    @staticmethod
    def _cluster_coords(coords: list[float], tol: float) -> list[float]:
        if not coords:
            return []
        sorted_c = sorted(coords)
        clusters = [sorted_c[0]]
        for val in sorted_c[1:]:
            if val - clusters[-1] > tol:
                clusters.append(val)
        return clusters

    @staticmethod
    def _find_band(edges: list[float], a: float, b: float) -> tuple[int, int]:
        """[a, b] aralığının denk geldiği 1-tabanlı (start_idx, end_idx) aralığını döner."""
        n_bands = max(1, len(edges) - 1)
        mid = (a + b) / 2.0
        s_idx = 0
        e_idx = 0
        for i in range(n_bands):
            if edges[i] - 2.0 <= a:
                s_idx = i
            if edges[i + 1] + 2.0 >= b:
                e_idx = i
                break
            e_idx = i
        if e_idx < s_idx:
            # Merkez noktasına göre tek bant seç
            for i in range(n_bands):
                if edges[i] <= mid <= edges[i + 1]:
                    return i + 1, i + 1
            return s_idx + 1, s_idx + 1
        return s_idx + 1, e_idx + 1

    def export_to_xlsx(self, out_path: str) -> None:
        """PDF sayfa düzenini (uzamsal X/Y ızgarası, birleştirme, stiller, kenarlık ve resimler) koruyarak Excel aktarır."""
        import io
        from openpyxl import Workbook
        from openpyxl.drawing.image import Image as XlImage
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter

        wb = Workbook()
        wb.remove(wb.active)
        thin_side = Side(style="thin", color="94A3B8")
        thin_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

        for pno in range(self.page_count):
            ws = wb.create_sheet(title=f"Sayfa {pno + 1}")
            page = self.doc[pno]
            pw = max(100.0, float(page.rect.width))
            ph = max(100.0, float(page.rect.height))

            ws.page_setup.orientation = (
                ws.ORIENTATION_LANDSCAPE if pw > ph else ws.ORIENTATION_PORTRAIT
            )
            ws.page_setup.paperSize = ws.PAPERSIZE_A4
            ws.sheet_properties.pageSetUpPr.fitToPage = True
            ws.page_setup.fitToWidth = 1
            ws.page_setup.fitToHeight = 0

            # 1. Tabloları ve sayfa metin satırlarını topla
            try:
                tf = page.find_tables()
                tables = tf.tables if tf else []
            except Exception:
                tables = []

            table_rects = [fitz.Rect(t.bbox) for t in tables]
            x_coords: list[float] = [0.0, pw]
            y_coords: list[float] = [0.0, ph]

            for tbl in tables:
                tb = fitz.Rect(tbl.bbox)
                x_coords.extend([tb.x0, tb.x1])
                y_coords.extend([tb.y0, tb.y1])
                for row_cells in getattr(tbl, "rows", []) or []:
                    for cell_box in getattr(row_cells, "cells", []) or []:
                        if cell_box:
                            x_coords.extend([float(cell_box[0]), float(cell_box[2])])
                            y_coords.extend([float(cell_box[1]), float(cell_box[3])])

            # Metin satırları (tablo içi/dışı tüm stil bilgisi için)
            dict_info = page.get_text("dict", flags=fitz.TEXTFLAGS_DICT)
            styled_items: list[dict[str, Any]] = []
            for block in dict_info.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    spans = [s for s in line.get("spans", []) if s.get("text", "").strip()]
                    if not spans:
                        continue
                    lrect = fitz.Rect(line["bbox"])
                    # Tablo dışındaki öğelerin sınırlarını ızgaraya ekle
                    in_table = any(tr.intersects(lrect) for tr in table_rects)
                    if not in_table:
                        x_coords.extend([lrect.x0, lrect.x1])
                        y_coords.extend([lrect.y0, lrect.y1])

                    text_str = "".join(s.get("text", "") for s in spans).strip()
                    first_s = spans[0]
                    flags = int(first_s.get("flags", 0))
                    fname = str(first_s.get("font", "")).lower()
                    bold = bool((flags & 16) or ("bold" in fname) or ("black" in fname))
                    italic = bool((flags & 2) or ("italic" in fname) or ("oblique" in fname))
                    size = float(first_s.get("size", 10.5))
                    color_rgb = _int_color_to_rgb(int(first_s.get("color", 0)))
                    styled_items.append(
                        {
                            "rect": lrect,
                            "text": text_str,
                            "bold": bold,
                            "italic": italic,
                            "size": size,
                            "color_rgb": color_rgb,
                            "in_table": in_table,
                        }
                    )

            imgs = self.get_page_images(pno)
            for im in imgs:
                x_coords.extend([im.rect.x0, im.rect.x1])
                y_coords.extend([im.rect.y0, im.rect.y1])

            x_edges = self._cluster_coords(x_coords, tol=14.0)
            y_edges = self._cluster_coords(y_coords, tol=6.0)
            if len(x_edges) < 2:
                x_edges = [0.0, pw]
            if len(y_edges) < 2:
                y_edges = [0.0, ph]

            # 2. Sütun genişlikleri ve satır yüksekliklerini PDF oranında ayarla
            for c_idx in range(len(x_edges) - 1):
                dx = max(18.0, x_edges[c_idx + 1] - x_edges[c_idx])
                ws.column_dimensions[get_column_letter(c_idx + 1)].width = min(
                    65.0, max(4.0, dx / 5.5)
                )
            for r_idx in range(len(y_edges) - 1):
                dy = max(12.0, y_edges[r_idx + 1] - y_edges[r_idx])
                ws.row_dimensions[r_idx + 1].height = min(140.0, max(14.0, dy * 1.15))

            occupied: set[tuple[int, int]] = set()

            def _write_cell(
                r1: int,
                c1: int,
                r2: int,
                c2: int,
                text: str,
                rect: fitz.Rect,
                bold: bool = False,
                italic: bool = False,
                size: float = 10.5,
                color_rgb: tuple[float, float, float] = (0.0, 0.0, 0.0),
                is_table_cell: bool = False,
            ) -> None:
                # Çakışmayı önle: hedef aralıktaki herhangi bir hücre doluysa bir alt boş satıra kaydır
                while any(
                    (rr, cc) in occupied
                    for rr in range(r1, r2 + 1)
                    for cc in range(c1, c2 + 1)
                ):
                    r1 += 1
                    r2 += 1
                for rr in range(r1, r2 + 1):
                    for cc in range(c1, c2 + 1):
                        occupied.add((rr, cc))

                cell = ws.cell(row=r1, column=c1, value=text)
                hex_fg = "{:02X}{:02X}{:02X}".format(
                    *[int(max(0, min(255, c * 255))) for c in color_rgb]
                )
                cell.font = Font(
                    name="Calibri",
                    size=max(8, min(36, round(size))),
                    bold=bold,
                    italic=italic,
                    color=hex_fg,
                )

                cx = (rect.x0 + rect.x1) / 2.0
                if abs(cx - pw / 2.0) < pw * 0.12 and rect.x0 > pw * 0.18:
                    h_align = "center"
                elif rect.x0 > pw * 0.60:
                    h_align = "right"
                else:
                    h_align = "left"
                cell.alignment = Alignment(horizontal=h_align, vertical="center", wrap_text=True)

                bg = self._sample_background_rgb(page, rect)
                if min(bg) < 0.94:
                    hex_bg = "{:02X}{:02X}{:02X}".format(
                        *[int(max(0, min(255, c * 255))) for c in bg]
                    )
                    cell.fill = PatternFill(start_color=hex_bg, end_color=hex_bg, fill_type="solid")

                if is_table_cell:
                    for rr in range(r1, r2 + 1):
                        for cc in range(c1, c2 + 1):
                            ws.cell(row=rr, column=cc).border = thin_border

                if r2 > r1 or c2 > c1:
                    ws.merge_cells(start_row=r1, start_column=c1, end_row=r2, end_column=c2)

            # 3. Önce tabloları konumunda yaz
            for tbl in tables:
                rows_obj = getattr(tbl, "rows", []) or []
                extracted = tbl.extract() or []
                for r_i, row_vals in enumerate(extracted):
                    row_boxes = (
                        getattr(rows_obj[r_i], "cells", []) if r_i < len(rows_obj) else []
                    )
                    for c_i, val in enumerate(row_vals):
                        txt = str(val).strip() if val is not None else ""
                        if c_i < len(row_boxes) and row_boxes[c_i]:
                            cb = fitz.Rect(row_boxes[c_i])
                        else:
                            cb = fitz.Rect(tbl.bbox)
                        c1, c2 = self._find_band(x_edges, cb.x0, cb.x1)
                        r1, r2 = self._find_band(y_edges, cb.y0, cb.y1)
                        # Hücre içindeki stil bilgisini bul
                        cell_bold = r_i == 0
                        cell_italic = False
                        cell_size = 10.5
                        cell_color = (0.0, 0.0, 0.0)
                        for st in styled_items:
                            if cb.intersects(st["rect"]):
                                cell_bold = st["bold"] or (r_i == 0)
                                cell_italic = st["italic"]
                                cell_size = st["size"]
                                cell_color = st["color_rgb"]
                                break
                        _write_cell(
                            r1,
                            c1,
                            r2,
                            c2,
                            txt,
                            cb,
                            bold=cell_bold,
                            italic=cell_italic,
                            size=cell_size,
                            color_rgb=cell_color,
                            is_table_cell=True,
                        )

            # 4. Tablo dışındaki metinleri uzamsal koordinatlarında yaz
            for item in styled_items:
                if item["in_table"]:
                    continue
                r = item["rect"]
                c1, c2 = self._find_band(x_edges, r.x0, r.x1)
                r1, r2 = self._find_band(y_edges, r.y0, r.y1)
                _write_cell(
                    r1,
                    c1,
                    r2,
                    c2,
                    item["text"],
                    r,
                    bold=item["bold"],
                    italic=item["italic"],
                    size=item["size"],
                    color_rgb=item["color_rgb"],
                    is_table_cell=False,
                )

            # 5. Gömülü resimleri konumlarında yerleştir
            for im in imgs:
                try:
                    pix = self._extract_image_pixmap(im.xref, smask=im.smask)
                    bio = io.BytesIO(pix.tobytes("png"))
                    xl_img = XlImage(bio)
                    xl_img.width = max(24, int(round(im.rect.width * 1.33)))
                    xl_img.height = max(24, int(round(im.rect.height * 1.33)))
                    c1, _ = self._find_band(x_edges, im.rect.x0, im.rect.x1)
                    r1, _ = self._find_band(y_edges, im.rect.y0, im.rect.y1)
                    anchor = f"{get_column_letter(c1)}{r1}"
                    ws.add_image(xl_img, anchor)
                except Exception:
                    pass

        wb.save(out_path)

    # ------------------------------------------------------------------
    # Arama, Bul ve Değiştir, İçindekiler, Bağlantılar, Metadata & Atomik Kayıt
    # ------------------------------------------------------------------
    def search_all(self, query: str, match_case: bool = False) -> list[SearchHit]:
        q = query.strip()
        if not q:
            return []
        q_norm = q if match_case else _tr_lower(q)
        hits: list[SearchHit] = []
        for pno in range(self.page_count):
            chars = self.get_page_chars(pno)
            if not chars:
                continue
            page_str = "".join(c.char for c in chars)
            hay = page_str if match_case else _tr_lower(page_str)
            start = 0
            q_len = len(q_norm)
            while start < len(hay):
                idx = hay.find(q_norm, start)
                if idx < 0:
                    break
                end = min(len(chars), idx + q_len)
                rect: fitz.Rect | None = None
                for ci in range(idx, end):
                    cr = chars[ci].rect
                    rect = fitz.Rect(cr) if rect is None else (rect | cr)
                if rect is not None and not rect.is_empty:
                    snip = page_str[max(0, idx - 16) : min(len(page_str), end + 24)].replace("\n", " ").strip()
                    hits.append(SearchHit(page_idx=pno, rect=rect, snippet=snip))
                start = idx + max(1, q_len)
        return hits

    def _replace_in_page_line(
        self,
        page: fitz.Page,
        hit_rect_vis: fitz.Rect,
        old_query: str,
        new_text: str,
        match_case: bool = False,
    ) -> bool:
        rot_mat = page.rotation_matrix if page.rotation else fitz.Identity
        derot = page.derotation_matrix if page.rotation else fitz.Identity
        info = page.get_text("dict", flags=fitz.TEXTFLAGS_DICT)

        target_line = None
        target_spans: list[dict[str, Any]] = []
        q_cmp = old_query if match_case else _tr_lower(old_query)
        for block in info.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                lr = fitz.Rect(line["bbox"]) * rot_mat
                if lr.intersects(hit_rect_vis):
                    sps = [s for s in line.get("spans", []) if s.get("text", "")]
                    full_ln = "".join(str(s.get("text", "")) for s in sps)
                    hay = full_ln if match_case else _tr_lower(full_ln)
                    if q_cmp in hay:
                        target_line = lr
                        target_spans = sps
                        break
            if target_line is not None:
                break

        if target_line is None or not target_spans:
            return False

        full_ln = "".join(str(s.get("text", "")) for s in target_spans)
        if match_case:
            replaced_ln = full_ln.replace(old_query, new_text)
        else:
            hay = _tr_lower(full_ln)
            parts: list[str] = []
            pos = 0
            q_len = len(q_cmp)
            while pos < len(full_ln):
                found = hay.find(q_cmp, pos)
                if found < 0:
                    parts.append(full_ln[pos:])
                    break
                parts.append(full_ln[pos:found])
                parts.append(new_text)
                pos = found + q_len
            replaced_ln = "".join(parts)
        if replaced_ln == full_ln:
            return False

        non_ws = [s for s in target_spans if s.get("text", "").strip()] or target_spans
        s0 = non_ws[0]
        fs = float(s0.get("size", 11.0))
        color_rgb = _int_color_to_rgb(int(s0.get("color", 0)))
        fname = str(s0.get("font", ""))
        flags = int(s0.get("flags", 0))
        bold = bool((flags & 16) or ("bold" in fname.lower()) or ("black" in fname.lower()))
        italic = bool((flags & 2) or ("italic" in fname.lower()) or ("oblique" in fname.lower()))
        fam = detect_font_family(fname)
        orig_y = float((fitz.Point(s0.get("origin", (target_line.x0, target_line.y1))) * rot_mat).y)

        raw_line = target_line * derot
        inset_y = min(0.5, raw_line.height * 0.05)
        redact_r = fitz.Rect(
            raw_line.x0 - 0.5,
            raw_line.y0 + inset_y,
            raw_line.x1 + 0.5,
            max(raw_line.y0 + inset_y + 1.0, raw_line.y1 - inset_y),
        )
        page.add_redact_annot(redact_r, fill=None)
        page.apply_redactions(
            images=fitz.PDF_REDACT_IMAGE_NONE,
            graphics=fitz.PDF_REDACT_LINE_ART_NONE,
            text=fitz.PDF_REDACT_TEXT_REMOVE,
        )
        if replaced_ln.strip():
            dest_r = fitz.Rect(target_line.x0, target_line.y0, max(target_line.x1, page.rect.width - 18.0), target_line.y1 + 4.0)
            self._draw_text_with_style(
                page,
                dest_r,
                replaced_ln.strip(),
                font_size=fs,
                color_rgb=color_rgb,
                bold=bold,
                italic=italic,
                underline=False,
                font_family=fam,
                align=fitz.TEXT_ALIGN_LEFT,
                origin_y=orig_y,
            )
        return True

    def replace_text_hit(
        self,
        hit: SearchHit,
        old_query: str,
        new_text: str,
        match_case: bool = False,
    ) -> bool:
        if not old_query.strip():
            return False
        self._push_undo()
        ok = self._replace_in_page_line(
            self.doc[hit.page_idx],
            hit.rect,
            old_query.strip(),
            new_text,
            match_case=match_case,
        )
        if ok:
            self.dirty = True
            self._invalidate_cache()
        elif self._undo_stack:
            self._undo_stack.pop()
        return ok

    def replace_all_text(
        self,
        old_query: str,
        new_text: str,
        match_case: bool = False,
    ) -> int:
        q = old_query.strip()
        if not q:
            return 0
        hits = self.search_all(q, match_case=match_case)
        if not hits:
            return 0
        self._push_undo()
        replaced_count = 0
        for pno in range(self.page_count):
            page = self.doc[pno]
            # Her eşleşen satırı bir kez değiştir
            for h in [x for x in hits if x.page_idx == pno]:
                if self._replace_in_page_line(page, h.rect, q, new_text, match_case=match_case):
                    replaced_count += 1
        if replaced_count > 0:
            self.dirty = True
            self._invalidate_cache()
        elif self._undo_stack:
            self._undo_stack.pop()
        return replaced_count

    def get_toc(self) -> list[list[Any]]:
        try:
            return self.doc.get_toc()
        except Exception:
            return []

    def get_links(self, page_idx: int) -> list[dict[str, Any]]:
        try:
            return self.doc[page_idx].get_links()
        except Exception:
            return []

    def get_metadata(self) -> dict[str, str]:
        meta = self.doc.metadata or {}
        return {k: str(v or "") for k, v in meta.items()}

    def set_metadata(self, meta: dict[str, str]) -> None:
        self._push_undo()
        self.doc.set_metadata(meta)
        self.dirty = True

    def save(
        self,
        target_path: str | None = None,
        password: str | None = None,
        remove_password: bool = False,
    ) -> str:
        dest = os.path.realpath(target_path) if target_path else self.path
        dest_dir = os.path.dirname(dest)
        os.makedirs(dest_dir, exist_ok=True)
        tmp_dest = os.path.join(dest_dir, f".{Path(dest).name}.tmp.{os.getpid()}")

        eff_pw = None if remove_password else (password if password is not None else self._password)
        save_kwargs: dict[str, Any] = {"garbage": 3, "deflate": True}
        if eff_pw:
            save_kwargs["encryption"] = fitz.PDF_ENCRYPT_AES_256
            save_kwargs["user_pw"] = eff_pw
            save_kwargs["owner_pw"] = eff_pw

        try:
            self.doc.save(tmp_dest, **save_kwargs)
        except Exception:
            try:
                if os.path.exists(tmp_dest):
                    os.unlink(tmp_dest)
            except OSError:
                pass
            raise

        try:
            self.doc.close()
        except Exception:
            pass

        try:
            os.replace(tmp_dest, dest)
        except Exception:
            try:
                if os.path.exists(tmp_dest):
                    os.unlink(tmp_dest)
            except OSError:
                pass
            self.doc = fitz.open(self.path)
            if self._password and self.doc.needs_pass:
                self.doc.authenticate(self._password)
            raise

        self.path = dest
        self._password = eff_pw
        self.doc = fitz.open(self.path)
        if eff_pw and self.doc.needs_pass:
            self.doc.authenticate(eff_pw)
        self.dirty = False
        self._invalidate_cache()
        return self.path
