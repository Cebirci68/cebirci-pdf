"""PDF belgelerini orijinal görünümünü %100 koruyarak Word (.docx) formatına dönüştüren motor."""

from __future__ import annotations

import io
import os
import re
import tempfile
import zipfile
from dataclasses import dataclass
from typing import Any

import pymupdf as fitz
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Pt, RGBColor
from PIL import Image


# ----------------------------------------------------------------------
# OOXML / Ölçü / Renk Yardımcıları
# ----------------------------------------------------------------------
def _pt_to_twips(pt: float) -> int:
    return max(0, int(round(pt * 20.0)))


def _pt_to_signed_twips(pt: float) -> int:
    return int(round(pt * 20.0))


def _pt_to_emu(pt: float) -> int:
    return max(0, int(round(pt * 12700.0)))


def _rgb_to_hex(rgb: tuple[float, float, float]) -> str:
    r, g, b = [int(max(0, min(255, round(c * 255)))) for c in rgb]
    return f"{r:02X}{g:02X}{b:02X}"


def _int_color_to_rgb(color_int: int) -> tuple[float, float, float]:
    r = ((color_int >> 16) & 0xFF) / 255.0
    g = ((color_int >> 8) & 0xFF) / 255.0
    b = (color_int & 0xFF) / 255.0
    return (r, g, b)


def _map_pdf_font_to_word(raw_font: str) -> str:
    name = raw_font or ""
    if "+" in name:
        name = name.split("+", 1)[1]
    low = name.lower()
    if any(k in low for k in ("times", "serif", "georgia", "cambria", "garamond", "palatino", "cmr")):
        return "Times New Roman"
    if "calibri" in low:
        return "Calibri"
    if "segoe" in low:
        return "Segoe UI"
    if "verdana" in low:
        return "Verdana"
    if "tahoma" in low:
        return "Tahoma"
    if any(k in low for k in ("mono", "courier", "consolas", "dejavusansmono", "liberationmono")):
        return "Consolas"
    return "Arial"


def _set_run_font_all_slots(
    run: Any,
    font_name: str,
    size_pt: float,
    color_rgb: tuple[float, float, float],
    bold: bool = False,
    italic: bool = False,
    underline: bool = False,
    superscript: bool = False,
    subscript: bool = False,
) -> None:
    run.bold = bold
    run.italic = italic
    run.underline = underline
    if superscript:
        run.font.superscript = True
    elif subscript:
        run.font.subscript = True
    run.font.name = font_name
    run.font.size = Pt(max(5.0, min(96.0, size_pt)))
    r, g, b = [int(max(0, min(255, round(c * 255)))) for c in color_rgb]
    run.font.color.rgb = RGBColor(r, g, b)

    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = parse_xml(f'<w:rFonts {nsdecls("w")}/>')
        rPr.insert(0, rFonts)
    for slot in ("ascii", "hAnsi", "cs", "eastAsia"):
        rFonts.set(qn(f"w:{slot}"), font_name)


def _convert_inline_to_anchor(
    run: Any,
    x_pt: float,
    y_pt: float,
    w_pt: float,
    h_pt: float,
    z_order: int = 1000,
    behind_doc: bool = True,
) -> None:
    """run.add_picture() ile eklenmiş wp:inline resmi sayfa koordinatlı wp:anchor resme dönüştürür."""
    drawings = run._r.xpath("./w:drawing")
    if not drawings:
        return
    drawing = drawings[0]
    inlines = drawing.xpath("./wp:inline")
    if not inlines:
        return
    inline = inlines[0]

    extent = inline.find(qn("wp:extent"))
    docPr = inline.find(qn("wp:docPr"))
    cNv = inline.find(qn("wp:cNvGraphicFramePr"))
    graphic = inline.find(qn("a:graphic"))
    if extent is None or docPr is None or cNv is None or graphic is None:
        return

    x_emu = _pt_to_signed_twips(x_pt) * 635
    y_emu = _pt_to_signed_twips(y_pt) * 635
    w_emu = max(12700, _pt_to_emu(w_pt))
    h_emu = max(12700, _pt_to_emu(h_pt))
    extent.set("cx", str(w_emu))
    extent.set("cy", str(h_emu))

    behind_val = "1" if behind_doc else "0"
    rel_h = max(1000, int(z_order))

    anchor = parse_xml(
        f'<wp:anchor {nsdecls("wp")} '
        f'distT="0" distB="0" distL="0" distR="0" '
        f'simplePos="0" relativeHeight="{rel_h}" behindDoc="{behind_val}" '
        f'locked="0" layoutInCell="1" allowOverlap="1">'
        f'<wp:simplePos x="0" y="0"/>'
        f'<wp:positionH relativeFrom="page"><wp:posOffset>{x_emu}</wp:posOffset></wp:positionH>'
        f'<wp:positionV relativeFrom="page"><wp:posOffset>{y_emu}</wp:posOffset></wp:positionV>'
        f'</wp:anchor>'
    )
    anchor.append(extent)
    anchor.append(parse_xml(f'<wp:effectExtent {nsdecls("wp")} l="0" t="0" r="0" b="0"/>'))
    anchor.append(parse_xml(f'<wp:wrapNone {nsdecls("wp")}/>'))
    anchor.append(docPr)
    anchor.append(cNv)
    anchor.append(graphic)
    drawing.remove(inline)
    drawing.append(anchor)


def _apply_frame_pr(
    paragraph: Any,
    x_pt: float,
    y_pt: float,
    w_pt: float,
    h_pt: float | None = None,
    text_dir: str | None = None,
) -> None:
    """Paragrafı sayfadaki kesin (x, y) koordinatına w:framePr ile sabitler."""
    pPr = paragraph._p.get_or_add_pPr()
    existing = pPr.find(qn("w:framePr"))
    if existing is not None:
        pPr.remove(existing)

    x_tw = _pt_to_signed_twips(x_pt)
    y_tw = _pt_to_signed_twips(y_pt)
    w_tw = max(120, _pt_to_twips(w_pt))
    if h_pt is not None and h_pt > 2.0:
        h_attr = f'w:h="{_pt_to_twips(h_pt)}" w:hRule="atLeast"'
    else:
        h_attr = 'w:hRule="auto"'

    frame_el = parse_xml(
        f'<w:framePr {nsdecls("w")} '
        f'w:w="{w_tw}" {h_attr} '
        f'w:hSpace="0" w:vSpace="0" w:wrap="none" '
        f'w:vAnchor="page" w:hAnchor="page" '
        f'w:x="{x_tw}" w:y="{y_tw}"/>'
    )

    # CT_PPr XSD sırası: pStyle, keepNext, keepLines, pageBreakBefore, framePr, ...
    before_tags = {
        qn("w:pStyle"),
        qn("w:keepNext"),
        qn("w:keepLines"),
        qn("w:pageBreakBefore"),
    }
    insert_pos = 0
    for idx, child in enumerate(pPr):
        if child.tag in before_tags:
            insert_pos = idx + 1
    pPr.insert(insert_pos, frame_el)

    if text_dir in ("btLr", "tbRl"):
        td_old = pPr.find(qn("w:textDirection"))
        if td_old is not None:
            pPr.remove(td_old)
        td_el = parse_xml(f'<w:textDirection {nsdecls("w")} w:val="{text_dir}"/>')
        # textDirection comes after jc
        after_jc = {
            qn("w:pStyle"), qn("w:keepNext"), qn("w:keepLines"), qn("w:pageBreakBefore"),
            qn("w:framePr"), qn("w:widowControl"), qn("w:numPr"), qn("w:suppressLineNumbers"),
            qn("w:pBdr"), qn("w:shd"), qn("w:tabs"), qn("w:suppressAutoHyphens"),
            qn("w:kinsoku"), qn("w:wordWrap"), qn("w:overflowPunct"), qn("w:topLinePunct"),
            qn("w:autoSpaceDE"), qn("w:autoSpaceDN"), qn("w:bidi"), qn("w:adjustRightInd"),
            qn("w:snapToGrid"), qn("w:spacing"), qn("w:ind"), qn("w:contextualSpacing"),
            qn("w:mirrorIndents"), qn("w:suppressOverlap"), qn("w:jc"),
        }
        td_pos = 0
        for idx, child in enumerate(pPr):
            if child.tag in after_jc:
                td_pos = idx + 1
        pPr.insert(td_pos, td_el)


def _add_tab_stops(paragraph: Any, tab_positions_pt: list[float]) -> None:
    if not tab_positions_pt:
        return
    pPr = paragraph._p.get_or_add_pPr()
    old_tabs = pPr.find(qn("w:tabs"))
    if old_tabs is not None:
        pPr.remove(old_tabs)
    tabs_xml = f'<w:tabs {nsdecls("w")}>'
    for pos_pt in tab_positions_pt:
        tabs_xml += f'<w:tab w:val="left" w:pos="{max(60, _pt_to_twips(pos_pt))}"/>'
    tabs_xml += "</w:tabs>"
    tabs_el = parse_xml(tabs_xml)

    before_tags = {
        qn("w:pStyle"), qn("w:keepNext"), qn("w:keepLines"), qn("w:pageBreakBefore"),
        qn("w:framePr"), qn("w:widowControl"), qn("w:numPr"), qn("w:suppressLineNumbers"),
        qn("w:pBdr"), qn("w:shd"),
    }
    ins_pos = 0
    for idx, child in enumerate(pPr):
        if child.tag in before_tags:
            ins_pos = idx + 1
    pPr.insert(ins_pos, tabs_el)


def _apply_floating_table_pr(
    table: Any,
    x_pt: float,
    y_pt: float,
    col_widths_pt: list[float],
) -> None:
    tbl = table._tbl
    tblPr = tbl.tblPr
    for tag in ("w:tblpPr", "w:tblOverlap", "w:tblLayout", "w:tblCellMar"):
        old = tblPr.find(qn(tag))
        if old is not None:
            tblPr.remove(old)

    x_tw = _pt_to_signed_twips(x_pt)
    y_tw = _pt_to_signed_twips(y_pt)
    tblpPr = parse_xml(
        f'<w:tblpPr {nsdecls("w")} '
        f'w:leftFromText="0" w:rightFromText="0" '
        f'w:topFromText="0" w:bottomFromText="0" '
        f'w:vertAnchor="page" w:horzAnchor="page" '
        f'w:tblpX="{x_tw}" w:tblpY="{y_tw}"/>'
    )
    tblOverlap = parse_xml(f'<w:tblOverlap {nsdecls("w")} w:val="overlap"/>')

    style_el = tblPr.find(qn("w:tblStyle"))
    ins_idx = list(tblPr).index(style_el) + 1 if style_el is not None else 0
    tblPr.insert(ins_idx, tblpPr)
    tblPr.insert(ins_idx + 1, tblOverlap)

    total_tw = max(200, sum(_pt_to_twips(w) for w in col_widths_pt))
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is not None:
        tblW.set(qn("w:w"), str(total_tw))
        tblW.set(qn("w:type"), "dxa")

    # tblLayout -> tblLook öncesi
    layout_el = parse_xml(f'<w:tblLayout {nsdecls("w")} w:type="fixed"/>')
    cell_mar_el = parse_xml(
        f'<w:tblCellMar {nsdecls("w")}>'
        f'<w:top w:w="20" w:type="dxa"/>'
        f'<w:left w:w="50" w:type="dxa"/>'
        f'<w:bottom w:w="20" w:type="dxa"/>'
        f'<w:right w:w="50" w:type="dxa"/>'
        f'</w:tblCellMar>'
    )
    look_el = tblPr.find(qn("w:tblLook"))
    if look_el is not None:
        look_idx = list(tblPr).index(look_el)
        tblPr.insert(look_idx, layout_el)
        tblPr.insert(look_idx + 1, cell_mar_el)
    else:
        tblPr.append(layout_el)
        tblPr.append(cell_mar_el)

    tblGrid = tbl.tblGrid
    for gc in list(tblGrid):
        tblGrid.remove(gc)
    for w_pt in col_widths_pt:
        tblGrid.append(parse_xml(f'<w:gridCol {nsdecls("w")} w:w="{max(40, _pt_to_twips(w_pt))}"/>'))


def _style_table_cell(
    cell: Any,
    width_pt: float,
    bg_rgb: tuple[float, float, float] | None = None,
    border_hex: str = "475569",
    has_borders: bool = True,
) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcW = tcPr.find(qn("w:tcW"))
    if tcW is None:
        tcW = parse_xml(f'<w:tcW {nsdecls("w")} w:w="{max(40, _pt_to_twips(width_pt))}" w:type="dxa"/>')
        tcPr.insert(0, tcW)
    else:
        tcW.set(qn("w:w"), str(max(40, _pt_to_twips(width_pt))))
        tcW.set(qn("w:type"), "dxa")

    old_bdr = tcPr.find(qn("w:tcBorders"))
    if old_bdr is not None:
        tcPr.remove(old_bdr)
    if has_borders:
        bdr = parse_xml(
            f'<w:tcBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{border_hex}"/>'
            f'<w:left w:val="single" w:sz="6" w:space="0" w:color="{border_hex}"/>'
            f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{border_hex}"/>'
            f'<w:right w:val="single" w:sz="6" w:space="0" w:color="{border_hex}"/>'
            f'</w:tcBorders>'
        )
        tcPr.append(bdr)

    old_shd = tcPr.find(qn("w:shd"))
    if old_shd is not None:
        tcPr.remove(old_shd)
    if bg_rgb is not None and min(bg_rgb) < 0.96:
        shd = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{_rgb_to_hex(bg_rgb)}"/>')
        tcPr.append(shd)


# ----------------------------------------------------------------------
# Veri Yapıları & Sayfa Analizi
# ----------------------------------------------------------------------
@dataclass
class _SpanInfo:
    text: str
    bbox: fitz.Rect
    origin_x: float
    origin_y: float
    size: float
    color_rgb: tuple[float, float, float]
    bold: bool
    italic: bool
    font_name: str
    is_super: bool = False
    is_sub: bool = False


@dataclass
class _SegmentInfo:
    rect: fitz.Rect
    spans: list[_SpanInfo]
    origin_y: float
    font_size: float
    text_dir: str | None = None  # None, "btLr", "tbRl"

    @property
    def text(self) -> str:
        return "".join(s.text for s in self.spans)


def _cluster_coords(coords: list[float], tol: float) -> list[float]:
    if not coords:
        return []
    sc = sorted(coords)
    out = [sc[0]]
    for v in sc[1:]:
        if v - out[-1] > tol:
            out.append(v)
    return out


def _normalize_page(work_doc: fitz.Document, pno: int) -> tuple[fitz.Document, fitz.Page]:
    """Döndürülmüş sayfaları 0° görsel koordinat uzayına normalize eder."""
    src_page = work_doc[pno]
    ndoc = fitz.open()
    pw = max(10.0, float(src_page.rect.width))
    ph = max(10.0, float(src_page.rect.height))
    npage = ndoc.new_page(width=pw, height=ph)
    npage.show_pdf_page(npage.rect, work_doc, pno)
    return ndoc, npage


def _sample_bg_from_pixmap(pix: fitz.Pixmap, rect: fitz.Rect, scale: float) -> tuple[float, float, float] | None:
    try:
        cx = int(round(((rect.x0 + rect.x1) / 2.0) * scale))
        cy = int(round(((rect.y0 + rect.y1) / 2.0) * scale))
        samples: list[tuple[int, int, int]] = []
        for dx, dy in ((0, 0), (-4, -4), (4, -4), (-4, 4), (4, 4)):
            px = max(0, min(pix.width - 1, cx + dx))
            py = max(0, min(pix.height - 1, cy + dy))
            r, g, b = pix.pixel(px, py)[:3]
            samples.append((r, g, b))
        rs = sorted(s[0] for s in samples)
        gs = sorted(s[1] for s in samples)
        bs = sorted(s[2] for s in samples)
        mid = len(samples) // 2
        rgb = (rs[mid] / 255.0, gs[mid] / 255.0, bs[mid] / 255.0)
        return rgb
    except Exception:
        return None


def _extract_image_pixmap(doc: fitz.Document, xref: int, smask: int = 0) -> fitz.Pixmap:
    base_pix = fitz.Pixmap(doc, xref)
    if smask > 0:
        try:
            mask_pix = fitz.Pixmap(doc, smask)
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


def _is_paragraph_break_start(text: str) -> bool:
    s = text.lstrip()
    if not s:
        return False
    if re.match(r"^([A-Ea-e]\)|\d+[.)]|[•\-–—*])\s", s):
        return True
    return False


def _has_barrier_between(
    r1: fitz.Rect,
    r2: fitz.Rect,
    barriers: list[fitz.Rect],
) -> bool:
    y_top = min(r1.y1, r2.y1) - 1.0
    y_bot = max(r1.y0, r2.y0) + 1.0
    if y_bot <= y_top:
        return False
    x0 = min(r1.x0, r2.x0)
    x1 = max(r1.x1, r2.x1)
    band = fitz.Rect(x0, y_top, x1, y_bot)
    for b in barriers:
        if b.intersects(band):
            return True
    return False


def _collect_page_segments(
    page: fitz.Page,
    table_rects: list[fitz.Rect],
) -> list[_SegmentInfo]:
    """Tablo dışı tüm metin satırlarını segmentlere (aynı satırdaki ayrı sütunlar bölünerek) çıkarır."""
    info = page.get_text("dict", flags=fitz.TEXTFLAGS_DICT)
    segments: list[_SegmentInfo] = []

    for block in info.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            raw_spans = [s for s in line.get("spans", []) if s.get("text", "")]
            if not raw_spans:
                continue
            lrect = fitz.Rect(line["bbox"])
            if any(tr.intersects(lrect) and (tr & lrect).get_area() > 0.45 * max(1.0, lrect.get_area()) for tr in table_rects):
                continue

            # Dikey yazı yönünü kontrol et
            ldir = line.get("dir", (1.0, 0.0))
            text_dir: str | None = None
            if abs(ldir[1]) > 0.7 and abs(ldir[0]) < 0.3:
                text_dir = "btLr" if ldir[1] < 0 else "tbRl"

            # Baskın boyut ve taban çizgisi
            non_ws_sizes = [float(s.get("size", 11.0)) for s in raw_spans if s.get("text", "").strip()]
            dom_size = max(set(non_ws_sizes), key=non_ws_sizes.count) if non_ws_sizes else 11.0
            dom_origins = [float(s.get("origin", (0.0, lrect.y1))[1]) for s in raw_spans if abs(float(s.get("size", 11.0)) - dom_size) < 1.2]
            dom_origin_y = dom_origins[0] if dom_origins else float(lrect.y1)

            span_objs: list[_SpanInfo] = []
            for s in raw_spans:
                txt = str(s.get("text", ""))
                sbbox = fitz.Rect(s["bbox"])
                sz = float(s.get("size", dom_size))
                orig = s.get("origin", (sbbox.x0, sbbox.y1))
                oy = float(orig[1])
                ox = float(orig[0])
                flags = int(s.get("flags", 0))
                fname_raw = str(s.get("font", ""))
                low_fn = fname_raw.lower()
                bold = bool((flags & 16) or ("bold" in low_fn) or ("black" in low_fn))
                italic = bool((flags & 2) or ("italic" in low_fn) or ("oblique" in low_fn))
                color_rgb = _int_color_to_rgb(int(s.get("color", 0)))

                is_super = False
                is_sub = False
                if text_dir is None and sz < dom_size * 0.82 and txt.strip():
                    dy = oy - dom_origin_y
                    if dy < -dom_size * 0.14:
                        is_super = True
                    elif dy > dom_size * 0.12:
                        is_sub = True

                span_objs.append(
                    _SpanInfo(
                        text=txt,
                        bbox=sbbox,
                        origin_x=ox,
                        origin_y=oy,
                        size=sz,
                        color_rgb=color_rgb,
                        bold=bold,
                        italic=italic,
                        font_name=_map_pdf_font_to_word(fname_raw),
                        is_super=is_super,
                        is_sub=is_sub,
                    )
                )

            if not span_objs:
                continue

            if text_dir is not None:
                # Dikey metni tek segment olarak ekle
                segments.append(
                    _SegmentInfo(
                        rect=lrect,
                        spans=span_objs,
                        origin_y=dom_origin_y,
                        font_size=dom_size,
                        text_dir=text_dir,
                    )
                )
                continue

            # Yatay satırı büyük boşluklardan segmentlere böl
            span_objs.sort(key=lambda sp: sp.bbox.x0)
            cur_group: list[_SpanInfo] = [span_objs[0]]
            for sp in span_objs[1:]:
                prev = cur_group[-1]
                gap = sp.bbox.x0 - prev.bbox.x1
                split_thresh = max(28.0, dom_size * 2.4)
                if gap > split_thresh and prev.text.strip() and sp.text.strip():
                    g_rect = fitz.Rect(
                        min(x.bbox.x0 for x in cur_group),
                        min(x.bbox.y0 for x in cur_group),
                        max(x.bbox.x1 for x in cur_group),
                        max(x.bbox.y1 for x in cur_group),
                    )
                    if "".join(x.text for x in cur_group).strip():
                        segments.append(
                            _SegmentInfo(
                                rect=g_rect,
                                spans=cur_group,
                                origin_y=dom_origin_y,
                                font_size=dom_size,
                            )
                        )
                    cur_group = [sp]
                else:
                    # Orta boy boşluklarda sekme veya boşluk koru
                    if gap > dom_size * 0.85 and not prev.text.endswith((" ", "\t")) and not sp.text.startswith((" ", "\t")):
                        cur_group.append(
                            _SpanInfo(
                                text="\t",
                                bbox=fitz.Rect(prev.bbox.x1, sp.bbox.y0, sp.bbox.x0, sp.bbox.y1),
                                origin_x=sp.bbox.x0,
                                origin_y=dom_origin_y,
                                size=dom_size,
                                color_rgb=sp.color_rgb,
                                bold=False,
                                italic=False,
                                font_name=sp.font_name,
                            )
                        )
                    elif gap > dom_size * 0.18 and not prev.text.endswith((" ", "\t")) and not sp.text.startswith((" ", "\t")):
                        cur_group.append(
                            _SpanInfo(
                                text=" ",
                                bbox=fitz.Rect(prev.bbox.x1, sp.bbox.y0, sp.bbox.x0, sp.bbox.y1),
                                origin_x=prev.bbox.x1,
                                origin_y=dom_origin_y,
                                size=dom_size,
                                color_rgb=sp.color_rgb,
                                bold=False,
                                italic=False,
                                font_name=sp.font_name,
                            )
                        )
                    cur_group.append(sp)

            if cur_group and "".join(x.text for x in cur_group).strip():
                g_rect = fitz.Rect(
                    min(x.bbox.x0 for x in cur_group),
                    min(x.bbox.y0 for x in cur_group),
                    max(x.bbox.x1 for x in cur_group),
                    max(x.bbox.y1 for x in cur_group),
                )
                segments.append(
                    _SegmentInfo(
                        rect=g_rect,
                        spans=cur_group,
                        origin_y=dom_origin_y,
                        font_size=dom_size,
                    )
                )

    segments.sort(key=lambda seg: (round(seg.rect.y0, 1), round(seg.rect.x0, 1)))
    return segments


def _group_segments_into_frames(
    segments: list[_SegmentInfo],
    barriers: list[fitz.Rect],
    page_w: float,
) -> list[list[_SegmentInfo]]:
    """Yakın ve aynı sütundaki segmentleri tek w:framePr grubunda toplar."""
    if not segments:
        return []

    used = [False] * len(segments)
    groups: list[list[_SegmentInfo]] = []

    for i, first in enumerate(segments):
        if used[i]:
            continue
        used[i] = True
        grp = [first]

        if first.text_dir is not None:
            groups.append(grp)
            continue

        cur_last = first
        grp_x0 = first.rect.x0
        grp_x1 = first.rect.x1

        for j in range(i + 1, len(segments)):
            if used[j]:
                continue
            cand = segments[j]
            if cand.text_dir is not None:
                continue

            dy = cand.rect.y0 - cur_last.rect.y1
            if dy < -cand.font_size * 0.4:
                continue
            if dy > max(cur_last.font_size, cand.font_size) * 1.45:
                continue

            # Yatay çakışma veya aynı sol hizalama kontrolü
            x_overlap = min(grp_x1, cand.rect.x1) - max(grp_x0, cand.rect.x0)
            same_left = abs(cand.rect.x0 - grp_x0) <= 24.0
            if x_overlap < -10.0 and not same_left:
                continue
            # Farklı sütunlarda kalma kontrolü
            if abs(cand.rect.x0 - grp_x0) > max(85.0, page_w * 0.20) and x_overlap < 20.0:
                continue

            if _has_barrier_between(cur_last.rect, cand.rect, barriers):
                continue

            used[j] = True
            grp.append(cand)
            cur_last = cand
            grp_x0 = min(grp_x0, cand.rect.x0)
            grp_x1 = max(grp_x1, cand.rect.x1)

        groups.append(grp)

    return groups


def _write_segment_runs(paragraph: Any, seg: _SegmentInfo, frame_x0: float) -> None:
    tab_positions: list[float] = []
    for sp in seg.spans:
        if sp.text == "\t":
            rel_x = max(12.0, sp.origin_x - frame_x0)
            tab_positions.append(rel_x)
    if tab_positions:
        _add_tab_stops(paragraph, tab_positions)

    for sp in seg.spans:
        if not sp.text:
            continue
        run = paragraph.add_run(sp.text)
        _set_run_font_all_slots(
            run,
            font_name=sp.font_name,
            size_pt=sp.size,
            color_rgb=sp.color_rgb,
            bold=sp.bold,
            italic=sp.italic,
            superscript=sp.is_super,
            subscript=sp.is_sub,
        )


def _export_exact_mode(
    work_doc: fitz.Document,
    out_path: str,
    page_indices: list[int],
) -> None:
    word_doc = Document()
    normal_style = word_doc.styles["Normal"]
    normal_style.font.name = "Arial"
    normal_style.font.size = Pt(10.5)

    for sec_idx, pno in enumerate(page_indices):
        ndoc, page = _normalize_page(work_doc, pno)
        try:
            pw = max(100.0, float(page.rect.width))
            ph = max(100.0, float(page.rect.height))
            page_area = pw * ph

            if sec_idx == 0:
                sec = word_doc.sections[0]
            else:
                sec = word_doc.add_section(WD_SECTION.NEW_PAGE)
            sec.page_width = Pt(pw)
            sec.page_height = Pt(ph)
            sec.top_margin = Pt(12)
            sec.bottom_margin = Pt(12)
            sec.left_margin = Pt(18)
            sec.right_margin = Pt(18)
            sec.header_distance = Pt(0)
            sec.footer_distance = Pt(0)

            # Çapa paragrafı (arka plan görselleri ve bağımsız resimler buna bağlanır)
            anchor_p = word_doc.add_paragraph()
            anchor_p.paragraph_format.space_before = Pt(0)
            anchor_p.paragraph_format.space_after = Pt(0)
            anchor_p.paragraph_format.line_spacing = Pt(1)

            # 1. Gerçek çok hücreli tabloları bul
            try:
                tf = page.find_tables()
                raw_tables = tf.tables if tf else []
            except Exception:
                raw_tables = []

            real_tables: list[Any] = []
            table_rects: list[fitz.Rect] = []
            for tbl in raw_tables:
                rows_obj = getattr(tbl, "rows", []) or []
                extracted = tbl.extract() or []
                nrows = len(extracted)
                ncols = max((len(r) for r in extracted), default=0)
                if (nrows >= 2 and ncols >= 2) or (nrows * ncols >= 4):
                    real_tables.append(tbl)
                    table_rects.append(fitz.Rect(tbl.bbox))

            # 2. Bağımsız gömülü resimleri çıkar
            imgs_to_embed: list[tuple[fitz.Rect, bytes, int]] = []
            has_page_text = bool(page.get_text("text").strip())
            seen_img_sigs: set[tuple[int, int, int, int, int]] = set()
            for info in page.get_images(full=True):
                xref = int(info[0])
                smask = int(info[1])
                iw = int(info[2])
                ih = int(info[3])
                if iw <= 1 and ih <= 1:
                    continue
                try:
                    rects = page.get_image_rects(xref)
                except Exception:
                    rects = []
                for r in rects:
                    ir = fitz.Rect(r)
                    if ir.is_empty or ir.width < 10 or ir.height < 10:
                        continue
                    sig = (xref, round(ir.x0), round(ir.y0), round(ir.x1), round(ir.y1))
                    if sig in seen_img_sigs:
                        continue
                    seen_img_sigs.add(sig)
                    if has_page_text and ir.get_area() > 0.88 * page_area:
                        # Tam sayfa arka plan görüntüsü -> arka plan katmanında kalabilir
                        continue
                    try:
                        pix = _extract_image_pixmap(ndoc, xref, smask=smask)
                        imgs_to_embed.append((ir, pix.tobytes("png"), xref))
                    except Exception:
                        pass
                if len(imgs_to_embed) >= 30:
                    break

            # 3. Metinsiz kopyadan arka plan rengi ve vektör grafik katmanı oluştur
            bg_ndoc = fitz.open(stream=ndoc.tobytes(garbage=0, deflate=False), filetype="pdf")
            try:
                bg_page = bg_ndoc[0]
                # Tüm metinleri cerrahi olarak kaldır (vektör dolguları ve çizgileri koru!)
                bg_page.add_redact_annot(bg_page.rect, fill=None)
                bg_page.apply_redactions(
                    images=fitz.PDF_REDACT_IMAGE_NONE,
                    graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                    text=fitz.PDF_REDACT_TEXT_REMOVE,
                )
                # Bağımsız gömülü resimleri arka plandan kaldır (çift görünmesinler)
                for ir, _, _ in imgs_to_embed:
                    clip = fitz.Rect(
                        ir.x0 + 0.5,
                        ir.y0 + 0.5,
                        max(ir.x0 + 1.0, ir.x1 - 0.5),
                        max(ir.y0 + 1.0, ir.y1 - 0.5),
                    )
                    bg_page.add_redact_annot(clip, fill=None)
                    bg_page.apply_redactions(
                        images=fitz.PDF_REDACT_IMAGE_REMOVE,
                        graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                        text=fitz.PDF_REDACT_TEXT_NONE,
                    )

                # Önce hücre arka plan örneklemesi için tablo çizgileri silinmeden pixmap al
                bg_scale = min(3.0, max(2.0, 2400.0 / max(pw, ph)))
                bg_pix_for_sample = bg_page.get_pixmap(matrix=fitz.Matrix(bg_scale, bg_scale), alpha=False)

                # Gerçek tabloların ızgara çizgilerini (içinde resim yoksa) arka plandan temizle
                for tr in table_rects:
                    has_img_inside = any(tr.intersects(ir) for ir, _, _ in imgs_to_embed)
                    if not has_img_inside:
                        bg_page.add_redact_annot(tr, fill=(1.0, 1.0, 1.0))
                        bg_page.apply_redactions(
                            images=fitz.PDF_REDACT_IMAGE_NONE,
                            graphics=fitz.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED,
                            text=fitz.PDF_REDACT_TEXT_NONE,
                        )

                bg_pix = bg_page.get_pixmap(matrix=fitz.Matrix(bg_scale, bg_scale), alpha=False)
                pil_bg = Image.frombytes("RGB", [bg_pix.width, bg_pix.height], bg_pix.samples)
                extrema = pil_bg.getextrema()
                is_all_white = all(lo >= 253 for lo, _hi in extrema)
                if not is_all_white:
                    bio_bg = io.BytesIO()
                    pil_bg.save(bio_bg, format="JPEG", quality=88, optimize=True)
                    bio_bg.seek(0)
                    r_bg = anchor_p.add_run()
                    r_bg.add_picture(bio_bg, width=Pt(pw), height=Pt(ph))
                    _convert_inline_to_anchor(r_bg, 0.0, 0.0, pw, ph, z_order=1000, behind_doc=True)
            finally:
                bg_ndoc.close()

            # 4. Bağımsız resimleri sayfadaki gerçek koordinatlarına anchor olarak ekle
            for idx_im, (ir, png_bytes, _) in enumerate(imgs_to_embed):
                r_im = anchor_p.add_run()
                r_im.add_picture(io.BytesIO(png_bytes), width=Pt(ir.width), height=Pt(ir.height))
                _convert_inline_to_anchor(
                    r_im,
                    ir.x0,
                    ir.y0,
                    ir.width,
                    ir.height,
                    z_order=2000 + idx_im,
                    behind_doc=True,
                )

            # 5. Gerçek çok hücreli tabloları konumlu <w:tbl> olarak oluştur
            dict_info = page.get_text("dict", flags=fitz.TEXTFLAGS_DICT)
            all_line_spans: list[tuple[fitz.Rect, list[dict[str, Any]]]] = []
            for block in dict_info.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    sps = [s for s in line.get("spans", []) if s.get("text", "").strip()]
                    if sps:
                        all_line_spans.append((fitz.Rect(line["bbox"]), sps))

            for tbl in real_tables:
                tb = fitz.Rect(tbl.bbox)
                rows_obj = getattr(tbl, "rows", []) or []
                extracted = tbl.extract() or []
                if not extracted:
                    continue

                # Hücre koordinatlarından sütun/satır ızgarası çıkar
                tx_list = [tb.x0, tb.x1]
                ty_list = [tb.y0, tb.y1]
                for ro in rows_obj:
                    for cb in getattr(ro, "cells", []) or []:
                        if cb:
                            tx_list.extend([float(cb[0]), float(cb[2])])
                            ty_list.extend([float(cb[1]), float(cb[3])])
                tx_edges = _cluster_coords(tx_list, tol=3.0)
                ty_edges = _cluster_coords(ty_list, tol=3.0)
                n_cols = max(1, len(tx_edges) - 1)
                n_rows = max(1, len(ty_edges) - 1)
                col_widths = [max(16.0, tx_edges[c + 1] - tx_edges[c]) for c in range(n_cols)]

                w_tbl = word_doc.add_table(rows=n_rows, cols=n_cols)
                w_tbl.alignment = WD_TABLE_ALIGNMENT.LEFT
                _apply_floating_table_pr(w_tbl, tb.x0, tb.y0, col_widths)

                for r_i in range(n_rows):
                    row_h = max(12.0, ty_edges[r_i + 1] - ty_edges[r_i])
                    w_tbl.rows[r_i].height = Pt(row_h)
                    w_tbl.rows[r_i].height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
                    for c_i in range(n_cols):
                        _style_table_cell(w_tbl.cell(r_i, c_i), col_widths[c_i], has_borders=True)

                # Hücreleri doldur ve birleşik hücreleri (gridSpan / vMerge) işle
                def _band(edges: list[float], a: float, b: float) -> tuple[int, int]:
                    s_i, e_i = 0, len(edges) - 2
                    for k in range(len(edges) - 1):
                        if edges[k] - 2.0 <= a:
                            s_i = k
                        if edges[k + 1] + 2.0 >= b:
                            e_i = k
                            break
                    e_i = max(s_i, e_i)
                    return s_i, e_i

                visited_grid: set[tuple[int, int]] = set()
                for r_i, row_vals in enumerate(extracted):
                    row_boxes = getattr(rows_obj[r_i], "cells", []) if r_i < len(rows_obj) else []
                    for c_i, val in enumerate(row_vals):
                        if c_i < len(row_boxes) and row_boxes[c_i]:
                            cb = fitz.Rect(row_boxes[c_i])
                            c_start, c_end = _band(tx_edges, cb.x0, cb.x1)
                            r_start, r_end = _band(ty_edges, cb.y0, cb.y1)
                        else:
                            if r_i >= n_rows or c_i >= n_cols:
                                continue
                            cb = fitz.Rect(tx_edges[c_i], ty_edges[r_i], tx_edges[c_i + 1], ty_edges[r_i + 1])
                            c_start, c_end = c_i, c_i
                            r_start, r_end = r_i, r_i

                        if (r_start, c_start) in visited_grid:
                            continue
                        for rr in range(r_start, r_end + 1):
                            for cc in range(c_start, c_end + 1):
                                visited_grid.add((rr, cc))

                        target_cell = w_tbl.cell(r_start, c_start)
                        if r_end > r_start or c_end > c_start:
                            try:
                                target_cell = target_cell.merge(w_tbl.cell(r_end, c_end))
                            except Exception:
                                pass

                        cell_bg = _sample_bg_from_pixmap(bg_pix_for_sample, cb, bg_scale)
                        cell_w = sum(col_widths[c_start : c_end + 1])
                        _style_table_cell(target_cell, cell_w, bg_rgb=cell_bg, has_borders=True)

                        # Hücre içindeki PDF satır/span'larını stil koruyarak yaz
                        matching_lines = [
                            (lr, sps) for lr, sps in all_line_spans
                            if cb.intersects(lr) and (cb & lr).get_area() > 0.35 * max(1.0, lr.get_area())
                        ]
                        p_cell = target_cell.paragraphs[0]
                        p_cell.paragraph_format.space_before = Pt(0)
                        p_cell.paragraph_format.space_after = Pt(1)
                        if matching_lines:
                            matching_lines.sort(key=lambda item: (round(item[0].y0, 1), round(item[0].x0, 1)))
                            for l_idx, (lr, sps) in enumerate(matching_lines):
                                cp = p_cell if l_idx == 0 else target_cell.add_paragraph()
                                cp.paragraph_format.space_before = Pt(0)
                                cp.paragraph_format.space_after = Pt(1)
                                cx = (lr.x0 + lr.x1) / 2.0
                                c_mid = (cb.x0 + cb.x1) / 2.0
                                if abs(cx - c_mid) < max(8.0, cb.width * 0.12) and lr.x0 > cb.x0 + 8.0:
                                    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                                elif lr.x1 > cb.x1 - 10.0 and lr.x0 > c_mid:
                                    cp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                                for sp_idx, sp in enumerate(sps):
                                    txt = str(sp.get("text", ""))
                                    if sp_idx > 0:
                                        txt = " " + txt.lstrip()
                                    run = cp.add_run(txt)
                                    flags = int(sp.get("flags", 0))
                                    fname = str(sp.get("font", ""))
                                    _set_run_font_all_slots(
                                        run,
                                        font_name=_map_pdf_font_to_word(fname),
                                        size_pt=float(sp.get("size", 10.0)),
                                        color_rgb=_int_color_to_rgb(int(sp.get("color", 0))),
                                        bold=bool((flags & 16) or ("bold" in fname.lower()) or (r_start == 0)),
                                        italic=bool((flags & 2) or ("italic" in fname.lower())),
                                    )
                        else:
                            txt = str(val).strip() if val is not None else ""
                            if txt:
                                run = p_cell.add_run(txt)
                                _set_run_font_all_slots(
                                    run,
                                    font_name="Arial",
                                    size_pt=10.0,
                                    color_rgb=(0.0, 0.0, 0.0),
                                    bold=(r_start == 0),
                                )

            # 6. Tablo dışı metinleri segmentlere böl ve konumlu w:framePr paragraflarına yaz
            barriers: list[fitz.Rect] = list(table_rects)
            barriers.extend(ir for ir, _, _ in imgs_to_embed)
            for drw in page.get_drawings():
                dr = fitz.Rect(drw["rect"])
                if dr.width > 12.0 or dr.height > 12.0:
                    barriers.append(dr)

            segments = _collect_page_segments(page, table_rects)
            frames = _group_segments_into_frames(segments, barriers, pw)

            used_frame_sigs: set[tuple[int, int, int]] = set()
            for grp in frames:
                if not grp:
                    continue
                fx0 = min(s.rect.x0 for s in grp)
                fy0 = min(s.rect.y0 for s in grp)
                fx1 = max(s.rect.x1 for s in grp)
                fy1 = max(s.rect.y1 for s in grp)
                max_fs = max(s.font_size for s in grp)

                # Sağ tarafta çakışan başka öğe yoksa küçük güvenlik genişliği ekle
                free_right = pw - 12.0 - fx1
                for b in barriers:
                    if b.y1 > fy0 and b.y0 < fy1 and b.x0 > fx1 - 2.0:
                        free_right = min(free_right, max(0.0, b.x0 - fx1 - 4.0))
                for other_seg in segments:
                    if other_seg in grp:
                        continue
                    if other_seg.rect.y1 > fy0 and other_seg.rect.y0 < fy1 and other_seg.rect.x0 > fx1 - 2.0:
                        free_right = min(free_right, max(0.0, other_seg.rect.x0 - fx1 - 4.0))
                fw = max(24.0, (fx1 - fx0) + min(max(0.0, free_right), max(10.0, max_fs * 0.85)))

                # Ardışık ayrı çerçevelerin Word tarafından birleştirilmesini önle
                sig = (_pt_to_signed_twips(fx0), _pt_to_signed_twips(fy0), _pt_to_twips(fw))
                while sig in used_frame_sigs:
                    fw += 1.0
                    sig = (_pt_to_signed_twips(fx0), _pt_to_signed_twips(fy0), _pt_to_twips(fw))
                used_frame_sigs.add(sig)

                # Grup içindeki satırları akıllı paragraflara ayır
                paras_in_frame: list[list[_SegmentInfo]] = [[grp[0]]]
                for seg in grp[1:]:
                    prev_seg = paras_in_frame[-1][-1]
                    gap_y = seg.rect.y0 - prev_seg.rect.y1
                    prev_fills_width = (prev_seg.rect.x1 - fx0) > 0.78 * (fx1 - fx0)
                    same_font = abs(seg.font_size - prev_seg.font_size) <= 0.8
                    has_tab = "\t" in seg.text or "\t" in prev_seg.text
                    if (
                        same_font
                        and not has_tab
                        and not _is_paragraph_break_start(seg.text)
                        and prev_fills_width
                        and gap_y <= prev_seg.font_size * 0.65
                        and abs(seg.rect.x0 - prev_seg.rect.x0) <= 10.0
                    ):
                        paras_in_frame[-1].append(seg)
                    else:
                        paras_in_frame.append([seg])

                # İlk paragrafın üst boşluğunu ayarla ve çerçeve içindeki tüm paragraflara aynı framePr ver
                fh = max(12.0, fy1 - fy0 + 2.0) if grp[0].text_dir else None
                for p_idx_in_grp, p_segs in enumerate(paras_in_frame):
                    wp = word_doc.add_paragraph()
                    wp.paragraph_format.space_before = Pt(0)
                    if p_idx_in_grp < len(paras_in_frame) - 1:
                        next_top = paras_in_frame[p_idx_in_grp + 1][0].rect.y0
                        cur_bot = p_segs[-1].rect.y1
                        wp.paragraph_format.space_after = Pt(max(0.0, min(24.0, next_top - cur_bot)))
                    else:
                        wp.paragraph_format.space_after = Pt(0)

                    # Satır yüksekliği
                    line_h = max(s.rect.height for s in p_segs)
                    if len(p_segs) > 1:
                        step_y = p_segs[1].rect.y0 - p_segs[0].rect.y0
                        wp.paragraph_format.line_spacing = Pt(max(p_segs[0].font_size * 1.05, step_y))
                    else:
                        wp.paragraph_format.line_spacing = Pt(max(p_segs[0].font_size * 1.05, line_h))

                    # Hizalama (çerçeve içinde ortalı/sağlıysa)
                    if len(grp) == 1 and grp[0].text_dir is None:
                        cx = (fx0 + fx1) / 2.0
                        if abs(cx - pw / 2.0) < 16.0 and fx0 > pw * 0.15 and fx1 < pw * 0.85:
                            wp.alignment = WD_ALIGN_PARAGRAPH.CENTER

                    _apply_frame_pr(wp, fx0, fy0, fw, h_pt=fh, text_dir=p_segs[0].text_dir)

                    for s_idx, seg in enumerate(p_segs):
                        if s_idx > 0:
                            r_sp = wp.add_run(" ")
                            _set_run_font_all_slots(
                                r_sp,
                                font_name=seg.spans[0].font_name,
                                size_pt=seg.font_size,
                                color_rgb=seg.spans[0].color_rgb,
                            )
                        _write_segment_runs(wp, seg, fx0)

            # Bölüm sonu temiz ayracı (son framePr paragrafının sectPr ile çakışmaması için)
            if sec_idx < len(page_indices) - 1:
                end_p = word_doc.add_paragraph()
                end_p.paragraph_format.space_before = Pt(0)
                end_p.paragraph_format.space_after = Pt(0)
                end_p.paragraph_format.line_spacing = Pt(1)
        finally:
            ndoc.close()

    word_doc.save(out_path)


# ----------------------------------------------------------------------
# Akıcı Düzen (Flow Mode) & OOXML Onarıcı
# ----------------------------------------------------------------------
def _sanitize_ooxml_docx(docx_path: str) -> None:
    """pdf2docx çıktısındaki ondalıklı XML ölçülerini ve # önekli renkleri temizler."""
    if not os.path.isfile(docx_path):
        return
    tmp_zip = docx_path + ".san.tmp"
    with zipfile.ZipFile(docx_path, "r") as zin, zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.endswith(".xml"):
                txt = data.decode("utf-8", errors="replace")
                txt = re.sub(
                    r'(w:(?:sz|w|h|x|y|ind|left|right|top|bottom|before|after|line|tblInd|trHeight|val|pos)=")(-?\d+)\.\d+"',
                    r'\1\2"',
                    txt,
                )
                txt = re.sub(r'(w:color=")#([0-9A-Fa-f]{6})"', r'\1\2"', txt)
                txt = re.sub(r'(w:fill=")#([0-9A-Fa-f]{6})"', r'\1\2"', txt)
                data = txt.encode("utf-8")
            zout.writestr(item, data)
    os.replace(tmp_zip, docx_path)


def _export_flow_fallback(
    work_doc: fitz.Document,
    out_path: str,
    page_indices: list[int],
) -> None:
    from docx.shared import Inches

    word_doc = Document()
    if page_indices:
        p0 = work_doc[page_indices[0]]
        sec = word_doc.sections[0]
        sec.page_width = Pt(float(p0.rect.width))
        sec.page_height = Pt(float(p0.rect.height))

    for idx_in_out, pno in enumerate(page_indices):
        if idx_in_out > 0:
            word_doc.add_page_break()
        ndoc, page = _normalize_page(work_doc, pno)
        try:
            pw = max(1.0, float(page.rect.width))
            table_rects: list[fitz.Rect] = []
            try:
                tf = page.find_tables()
                tables = tf.tables if tf else []
            except Exception:
                tables = []

            flow_items: list[tuple[float, str, Any]] = []
            for tbl in tables:
                tb = fitz.Rect(tbl.bbox)
                table_rects.append(tb)
                flow_items.append((tb.y0, "table", tbl))

            segs = _collect_page_segments(page, table_rects)
            # Yakın satırları akıcı paragraflarda birleştir
            para_groups: list[list[_SegmentInfo]] = []
            for seg in segs:
                if not para_groups:
                    para_groups.append([seg])
                    continue
                prev = para_groups[-1][-1]
                dy = seg.rect.y0 - prev.rect.y1
                same_col = abs(seg.rect.x0 - prev.rect.x0) <= 24.0
                same_fs = abs(seg.font_size - prev.font_size) <= 1.0
                if (
                    same_col
                    and same_fs
                    and -seg.font_size * 0.3 <= dy <= prev.font_size * 0.75
                    and not _is_paragraph_break_start(seg.text)
                ):
                    para_groups[-1].append(seg)
                else:
                    para_groups.append([seg])

            for pg in para_groups:
                flow_items.append((pg[0].rect.y0, "para", pg))

            for info in page.get_images(full=True):
                xref = int(info[0])
                smask = int(info[1])
                if int(info[2]) <= 1 and int(info[3]) <= 1:
                    continue
                try:
                    rects = page.get_image_rects(xref)
                    if not rects:
                        continue
                    pix = _extract_image_pixmap(ndoc, xref, smask=smask)
                    bio = io.BytesIO(pix.tobytes("png"))
                    width_in = max(0.5, min(6.2, rects[0].width / 72.0))
                    flow_items.append((rects[0].y0, "image", (bio, width_in)))
                except Exception:
                    pass

            flow_items.sort(key=lambda it: it[0])

            for _y0, kind, payload in flow_items:
                if kind == "table":
                    rows_data = payload.extract() or []
                    if not rows_data:
                        continue
                    ncols = max(len(r) for r in rows_data)
                    if ncols <= 0:
                        continue
                    w_tbl = word_doc.add_table(rows=len(rows_data), cols=ncols)
                    w_tbl.style = "Table Grid"
                    for r_i, row in enumerate(rows_data):
                        for c_i in range(ncols):
                            val = row[c_i] if c_i < len(row) and row[c_i] is not None else ""
                            w_tbl.cell(r_i, c_i).text = str(val).strip()
                elif kind == "para":
                    pg_segs: list[_SegmentInfo] = payload
                    para = word_doc.add_paragraph()
                    first_seg = pg_segs[0]
                    cx = (first_seg.rect.x0 + first_seg.rect.x1) / 2.0
                    if abs(cx - pw / 2.0) < pw * 0.12 and first_seg.rect.x0 > pw * 0.18:
                        para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    elif first_seg.rect.x0 > pw * 0.55:
                        para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    for s_i, seg in enumerate(pg_segs):
                        if s_i > 0:
                            r_sp = para.add_run(" ")
                            _set_run_font_all_slots(
                                r_sp,
                                font_name=seg.spans[0].font_name,
                                size_pt=seg.font_size,
                                color_rgb=seg.spans[0].color_rgb,
                            )
                        _write_segment_runs(para, seg, seg.rect.x0)
                elif kind == "image":
                    bio, width_in = payload
                    word_doc.add_picture(bio, width=Inches(width_in))
        finally:
            ndoc.close()

    word_doc.save(out_path)


def _export_flow_mode(
    work_doc: fitz.Document,
    out_path: str,
    page_indices: list[int],
) -> None:
    tmp_pdf_path: str | None = None
    try:
        from pdf2docx import Converter

        sub_doc = fitz.open()
        for pno in page_indices:
            sub_doc.insert_pdf(work_doc, from_page=pno, to_page=pno)
        pdf_bytes = sub_doc.tobytes(garbage=0, deflate=False)
        sub_doc.close()

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
            tf.write(pdf_bytes)
            tmp_pdf_path = tf.name

        cv = Converter(tmp_pdf_path)
        try:
            cv.convert(
                out_path,
                line_break_width_ratio=0.85,
                new_paragraph_free_space_ratio=0.75,
            )
        finally:
            cv.close()
        _sanitize_ooxml_docx(out_path)
    except Exception:
        _export_flow_fallback(work_doc, out_path, page_indices)
    finally:
        if tmp_pdf_path and os.path.isfile(tmp_pdf_path):
            try:
                os.unlink(tmp_pdf_path)
            except OSError:
                pass


def export_pdf_to_docx(
    doc: fitz.Document,
    out_path: str,
    mode: str = "exact",
    page_indices: list[int] | None = None,
) -> None:
    """PDF belgesini Word (.docx) olarak dışa aktarır.

    mode="exact": Birebir orijinal görünüm (1 PDF sayfası = 1 Word sayfası).
    mode="flow" : Akıcı Word paragrafları (düz metin belgeleri için).
    """
    raw_bytes = doc.tobytes(garbage=0, deflate=False)
    work_doc = fitz.open(stream=raw_bytes, filetype="pdf")
    try:
        if hasattr(work_doc, "bake"):
            try:
                work_doc.bake()
            except Exception:
                pass

        total = len(work_doc)
        if page_indices is None:
            targets = list(range(total))
        else:
            targets = [p for p in page_indices if 0 <= p < total]
        if not targets:
            targets = list(range(total))

        if mode == "flow":
            _export_flow_mode(work_doc, out_path, targets)
        else:
            _export_exact_mode(work_doc, out_path, targets)
    finally:
        work_doc.close()
