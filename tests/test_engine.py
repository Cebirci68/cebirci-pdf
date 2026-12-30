"""Cebirci PDF çekirdek motor ve kalıcılık testleri."""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

import pymupdf as fitz
from PyQt6.QtGui import qGray

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cebirci_pdf.pdf_engine import PdfEngine, resolve_turkish_font
from cebirci_pdf.state import StateManager


def _make_sample_png(path: Path) -> None:
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 80, 60), False)
    pix.clear_with(180)
    pix.save(str(path))


def _create_test_pdf(pdf_path: Path, png_path: Path) -> None:
    doc = fitz.open()
    tag, fpath = resolve_turkish_font()
    for i in range(3):
        page = doc.new_page(width=595, height=842)
        page.insert_text(
            fitz.Point(60, 80),
            f"Sayfa {i + 1}: Eski Başlık Metni çğıöşü",
            fontsize=16,
            fontname=tag,
            fontfile=fpath,
            color=(0, 0, 0),
        )
        if i == 0:
            page.insert_image(fitz.Rect(60, 140, 220, 260), filename=str(png_path))
    doc.save(str(pdf_path))
    doc.close()


def run_tests() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        png_path = tmp_dir / "sample.png"
        pdf_path = tmp_dir / "test.pdf"
        extra_pdf = tmp_dir / "extra.pdf"
        split_pdf = tmp_dir / "split.pdf"
        state_path = tmp_dir / "state.json"

        _make_sample_png(png_path)
        _create_test_pdf(pdf_path, png_path)
        _create_test_pdf(extra_pdf, png_path)

        engine = PdfEngine(str(pdf_path))
        assert engine.page_count == 3

        # 1. Metin bloğu düzenleme ve yeni konuma taşıma (Türkçe karakterlerle)
        blocks = engine.get_text_blocks(0)
        assert len(blocks) >= 1, "Metin bloğu okunamadı"
        orig = blocks[0]
        moved_rect = fitz.Rect(140, 110, 480, 160)
        engine.edit_text_block(
            0,
            orig.rect,
            "Güncel Türkçe Başlık: Şeker Ağacı ĞÜŞİÖÇ",
            font_size=16.0,
            color_rgb=(0.1, 0.2, 0.6),
            bold=True,
            target_rect=moved_rect,
        )
        page0_text = engine.doc[0].get_text()
        assert "Güncel Türkçe Başlık" in page0_text, "Yeni metin yazılmadı"
        assert "Eski Başlık Metni" not in page0_text, "Eski metin temizlenmedi"
        new_blocks = [b for b in engine.get_text_blocks(0) if "Güncel Türkçe" in b.text]
        assert len(new_blocks) == 1 and new_blocks[0].rect.x0 > 120, "Metin yeni konuma taşınmadı"

        # 2. Gömülü resim boyutlandırma & taşıma (ardışık çoklu büyütme/küçültme + alfa kanalı)
        imgs = engine.get_page_images(0)
        assert len(imgs) == 1, f"Beklenen 1 resim, bulunan {len(imgs)}"
        for step_rect in [
            fitz.Rect(120, 200, 380, 395),
            fitz.Rect(100, 180, 450, 442),
            fitz.Rect(80, 160, 240, 280),
        ]:
            cur_imgs = engine.get_page_images(0)
            assert len(cur_imgs) == 1, "Resim boyutlandırma sırasında kayboldu"
            engine.transform_image(
                0,
                cur_imgs[0].xref,
                step_rect,
                smask=cur_imgs[0].smask,
                old_rect=cur_imgs[0].rect,
            )
            pix_check = engine.doc[0].get_pixmap(clip=step_rect, alpha=False)
            non_white = sum(
                1 for i in range(0, len(pix_check.samples), 3) if pix_check.samples[i] < 250
            )
            assert non_white > 100, "Yeniden boyutlandırılan resim boş/görünmez oldu"

        imgs_after = engine.get_page_images(0)
        assert len(imgs_after) == 1
        assert abs(imgs_after[0].rect.width - 160) < 3.0
        assert abs(imgs_after[0].rect.height - 120) < 3.0

        # 3. Resim silme + Undo/Redo
        engine.delete_image(0, imgs_after[0].xref)
        assert len(engine.get_page_images(0)) == 0, "Resim silinemedi"
        assert engine.undo() is True
        assert len(engine.get_page_images(0)) == 1, "Undo ile resim geri gelmedi"
        assert engine.redo() is True
        assert len(engine.get_page_images(0)) == 0, "Redo ile resim tekrar silinmedi"

        # 4. Sayfa döndürme, sıralama, birleştirme, ayırma
        engine.rotate_page(1, 90)
        assert engine.doc[1].rotation == 90
        engine.move_page(0, 2)
        added = engine.merge_pdf(str(extra_pdf))
        assert added == 3 and engine.page_count == 6
        engine.extract_pages([0, 2], str(split_pdf))
        sp = fitz.open(str(split_pdf))
        assert len(sp) == 2
        sp.close()

        # 5. Sayfa düzeni koruyan Word (.docx) ve Excel (.xlsx) dışa aktarma
        # Döndürülmemiş olan Sayfa 2 (indeks 2) üzerine çizgili tablo ve resim ekleyelim
        pg0 = engine.doc[2]
        for y in (320, 350, 380):
            pg0.draw_line(fitz.Point(60, y), fitz.Point(420, y), color=(0, 0, 0), width=1)
        for x in (60, 240, 420):
            pg0.draw_line(fitz.Point(x, 320), fitz.Point(x, 380), color=(0, 0, 0), width=1)
        tag, fpath = resolve_turkish_font(bold=True)
        pg0.insert_text(fitz.Point(70, 340), "Ürün Adı", fontsize=11, fontname=tag, fontfile=fpath)
        pg0.insert_text(fitz.Point(250, 340), "Fiyat", fontsize=11, fontname=tag, fontfile=fpath)
        pg0.insert_text(fitz.Point(70, 370), "Kalem", fontsize=11, fontname=tag, fontfile=fpath)
        pg0.insert_text(fitz.Point(250, 370), "150 TL", fontsize=11, fontname=tag, fontfile=fpath)
        pg0.insert_image(fitz.Rect(60, 420, 180, 510), filename=str(png_path))

        docx_out = tmp_dir / "cikti.docx"
        xlsx_out = tmp_dir / "cikti.xlsx"
        engine.export_to_docx(str(docx_out))
        engine.export_to_xlsx(str(xlsx_out))
        assert docx_out.is_file() and docx_out.stat().st_size > 1000
        assert xlsx_out.is_file() and xlsx_out.stat().st_size > 1000

        import re
        import zipfile
        import docx as py_docx
        import openpyxl

        wd = py_docx.Document(str(docx_out))
        wd_all = [p.text for p in wd.paragraphs]
        for tbl in wd.tables:
            for row in tbl.rows:
                for cell in row.cells:
                    wd_all.append(cell.text)
        assert "Kalem" in "\n".join(wd_all), "Word çıktısında tablo metni bulunamadı"
        assert len(wd.sections) == engine.page_count, "Word bölüm sayısı sayfa sayısıyla eşleşmeli"

        # 5b. Karma sınav/rapor düzeni (2 sütun, renkli başlık kutusu, vektörel üçgen, üslü sayı, tablo) -> Birebir & Flow Word testi
        exam_pdf = tmp_dir / "exam_layout.pdf"
        ex_doc = fitz.open()
        ep = ex_doc.new_page(width=595, height=842)
        ep.draw_rect(fitz.Rect(40, 30, 555, 95), color=(0.1, 0.3, 0.7), fill=(0.92, 0.96, 1.0), width=1.5)
        ep.insert_image(fitz.Rect(50, 38, 100, 88), filename=str(png_path))
        ep.insert_text((120, 58), "CEBİRCİ LİSESİ 1. DÖNEM SINAVI", fontsize=14, fontname=tag, fontfile=fpath)
        ep.draw_line(fitz.Point(297, 110), fitz.Point(297, 420), color=(0.5, 0.5, 0.5), width=1)
        ep.insert_textbox(fitz.Rect(45, 115, 285, 240), "1) f(x) = x2 + 5 ise f(3) nedir?\nA) 8   B) 9   C) 14   D) 15", fontsize=11, fontname=tag, fontfile=fpath)
        ep.insert_textbox(fitz.Rect(315, 115, 550, 240), "2) Üçgenin iç açıları toplamı nedir?\nA) 90  B) 180  C) 270  D) 360", fontsize=11, fontname=tag, fontfile=fpath)
        ep.draw_polyline([fitz.Point(340, 310), fitz.Point(440, 310), fitz.Point(390, 250), fitz.Point(340, 310)], color=(0.8, 0.1, 0.1), width=2)
        for y in (460, 490, 520):
            ep.draw_line(fitz.Point(45, y), fitz.Point(550, y), color=(0, 0, 0), width=1)
        for x in (45, 240, 550):
            ep.draw_line(fitz.Point(x, 460), fitz.Point(x, 520), color=(0, 0, 0), width=1)
        ep.insert_text((60, 480), "Soru", fontsize=11, fontname=tag, fontfile=fpath)
        ep.insert_text((255, 480), "Puan", fontsize=11, fontname=tag, fontfile=fpath)
        ep.insert_text((60, 510), "Soru 1", fontsize=11, fontname=tag, fontfile=fpath)
        ep.insert_text((255, 510), "50", fontsize=11, fontname=tag, fontfile=fpath)
        ex_doc.save(str(exam_pdf))
        ex_doc.close()

        ex_eng = PdfEngine(str(exam_pdf))
        ex_exact = tmp_dir / "exam_exact.docx"
        ex_flow = tmp_dir / "exam_flow.docx"
        ex_eng.export_to_docx(str(ex_exact), mode="exact")
        ex_eng.export_to_docx(str(ex_flow), mode="flow")
        ex_eng.close()

        ewd = py_docx.Document(str(ex_exact))
        assert len(ewd.sections) == 1
        assert len(ewd.tables) >= 1, "Birebir Word çıktısında tablo korunmalı"
        col1_x = col2_x = None
        for para in ewd.paragraphs:
            fps = para._p.xpath("./w:pPr/w:framePr")
            if fps:
                xv = int(fps[0].get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}x") or 0)
                if "1) f(x)" in para.text:
                    col1_x = xv
                elif "2) Üçgenin" in para.text:
                    col2_x = xv
        assert col1_x is not None and col2_x is not None and col2_x > col1_x + 3000, (
            f"2 sütunlu konum korunmadı: col1={col1_x}, col2={col2_x}"
        )
        with zipfile.ZipFile(str(ex_exact), "r") as zf:
            doc_xml = zf.read("word/document.xml").decode("utf-8")
            assert not re.search(r'w:sz="\d+\.\d+"', doc_xml), "Geçersiz ondalıklı w:sz bulundu"
            assert not re.search(r'w:color="#[0-9A-Fa-f]{6}"', doc_xml), "Geçersiz # önekli renk bulundu"
            assert "w:tblpPr" in doc_xml and "wp:anchor" in doc_xml

        # 5c. Cerrahi metin düzenleme (kutu çizgilerini bozmadan), Bul & Değiştir, Açıklama Yönetimi, Silgi, Beyazlatma, Kırpma, Filigran, Sayfa Numarası
        surg_pdf = tmp_dir / "surgical.pdf"
        sdoc = fitz.open()
        spg = sdoc.new_page(width=500, height=700)
        spg.draw_rect(fitz.Rect(40, 40, 320, 90), color=(0, 0, 1), fill=(0.9, 0.95, 1.0), width=1.5)
        spg.insert_text((55, 70), "Eski Kutu Yazısı", fontsize=13, fontname=tag, fontfile=fpath)
        sdoc.save(str(surg_pdf))
        sdoc.close()

        se = PdfEngine(str(surg_pdf))
        drawings_before = len(se.doc[0].get_drawings())
        blk = se.get_text_blocks(0)[0]
        se.edit_text_block(0, blk.rect, "Yeni Kutu Yazısı", font_size=13.0, font_family="serif", underline=True)
        assert "Yeni Kutu Yazısı" in se.doc[0].get_text()
        assert len(se.doc[0].get_drawings()) >= drawings_before, "Cerrahi düzenlemede vektör kutu çizgisi kayboldu!"

        rep_n = se.replace_all_text("Yeni Kutu", "Güncel Kutu")
        assert rep_n >= 1 and "Güncel Kutu Yazısı" in se.doc[0].get_text()

        se.add_shape(0, "rect", fitz.Point(50, 150), fitz.Point(180, 220), color_rgb=(1, 0, 0), width=2.0)
        se.add_sticky_note(0, fitz.Point(220, 170), "İlk Not")
        anns = se.get_page_annots(0)
        assert len(anns) == 2
        sq_ann = [a for a in anns if a.type_name == "Square"][0]
        se.update_annot(0, sq_ann.xref, new_rect=fitz.Rect(70, 170, 210, 250), stroke_rgb=(0, 0.6, 0))
        erased = se.erase_at(0, fitz.Rect(65, 165, 100, 200))
        assert erased >= 1

        se.apply_whiteout(0, fitz.Rect(50, 300, 150, 340))
        se.add_watermark("TASLAK")
        se.add_page_numbers()
        assert "1 / 1" in se.doc[0].get_text()
        se.crop_page(0, fitz.Rect(20, 20, 460, 660))
        assert se.page_size(0)[0] <= 442.0
        se.close()

        wb = openpyxl.load_workbook(str(xlsx_out))
        assert "Sayfa 3" in wb.sheetnames
        ws_vals = " ".join(
            str(c.value or "")
            for name in wb.sheetnames
            for row in wb[name].iter_rows()
            for c in row
        )
        assert "Güncel" in ws_vals and "150 TL" in ws_vals
        assert len(wb["Sayfa 3"]._images) >= 1, "Excel çıktısında gömülü resim aktarılmadı"

        # 6. Atomik kaydet ve tekrar aç
        engine.save()
        engine.close()

        reopened = PdfEngine(str(pdf_path))
        assert reopened.page_count == 6
        reopened.close()

        # 7. Kalıcı durum yöneticisi (son sayfa, zoom, yer imi)
        sm = StateManager(state_path=state_path)
        sm.update_doc_state(
            str(pdf_path),
            page=4,
            scroll_y=0.62,
            zoom=1.45,
            fit_mode="manual",
            view_mode="two_page",
            reading_filter="sepia",
            bookmarks=[{"page": 2, "label": "Önemli Bölüm"}],
            total_pages=6,
        )
        sm.save()

        sm2 = StateManager(state_path=state_path)
        st = sm2.get_doc_state(str(pdf_path))
        assert st["page"] == 4
        assert abs(st["scroll_y"] - 0.62) < 1e-4
        assert abs(st["zoom"] - 1.45) < 1e-4
        assert st["view_mode"] == "two_page"
        assert st["reading_filter"] == "sepia"
        assert len(st["bookmarks"]) == 1 and st["bookmarks"][0]["label"] == "Önemli Bölüm"

        # 8. Sayfa taşıma (move_page) içerik doğrulaması
        move_pdf = tmp_dir / "move_test.pdf"
        mdoc = fitz.open()
        for i in range(5):
            mp = mdoc.new_page(width=400, height=600)
            mp.insert_text((50, 50), f"P{i}")
        mdoc.save(str(move_pdf))
        mdoc.close()

        me = PdfEngine(str(move_pdf))
        me.move_page(1, 3)
        assert [me.doc[i].get_text().strip() for i in range(5)] == ["P0", "P2", "P3", "P1", "P4"]
        me.close()

        me2 = PdfEngine(str(move_pdf))
        me2.move_page(3, 1)
        assert [me2.doc[i].get_text().strip() for i in range(5)] == ["P0", "P3", "P1", "P2", "P4"]
        me2.close()

        me3 = PdfEngine(str(move_pdf))
        me3.move_page(0, 4)
        assert [me3.doc[i].get_text().strip() for i in range(5)] == ["P1", "P2", "P3", "P4", "P0"]

        # 9. Okuma filtresi (dark / sepia) hız ve renk doğrulaması
        t0 = time.monotonic()
        dark_img = me3.render_page(0, zoom=1.5, dpr=1.0, reading_filter="dark")
        sepia_img = me3.render_page(0, zoom=1.5, dpr=1.0, reading_filter="sepia")
        elapsed = time.monotonic() - t0
        assert not dark_img.isNull() and not sepia_img.isNull()
        assert elapsed < 0.3, f"Okuma filtresi beklenenden yavaş: {elapsed:.3f}s"
        assert qGray(dark_img.pixel(0, 0)) < 60, "Gece filtresi arka planı koyulaştırmadı"

        # 10. Bölge render (ekran görüntüsü), sayfa metni ve karakter bazlı okuma doğrulaması
        reg_img = me3.render_region(0, fitz.Rect(20, 20, 250, 140), dpi=240)
        assert not reg_img.isNull() and reg_img.width() > 300 and reg_img.height() > 200
        assert "P1" in me3.get_page_text(0)
        chars = me3.get_page_chars(0)
        assert len(chars) >= 2 and "".join(c.char for c in chars).strip() == "P1"
        me3.close()

        # 11. Güncelleme sürüm karşılaştırma doğrulaması
        from cebirci_pdf.updater import is_newer_version, parse_version

        assert parse_version("v1.2.0") == (1, 2, 0)
        assert is_newer_version("1.2.1", "1.2.0") is True
        assert is_newer_version("2.0", "1.9.9") is True
        assert is_newer_version("1.2.0", "1.2.0") is False
        assert is_newer_version("1.1.9", "1.2.0") is False

        # 12. 90° döndürülmüş sayfa koordinatları (karartma, vurgu, resim taşıma, filigran, sayfa numarası)
        rot_pdf = tmp_dir / "rot90.pdf"
        rdoc = fitz.open()
        rp = rdoc.new_page(width=400, height=600)
        rp.insert_text(fitz.Point(50, 80), "GIZLI_METIN", fontsize=14, fontname=tag, fontfile=fpath)
        red_pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 40, 40), False)
        red_pix.set_rect(red_pix.irect, (255, 0, 0))
        rp.insert_image(fitz.Rect(50, 200, 150, 300), pixmap=red_pix)
        rp.set_rotation(90)
        rdoc.save(str(rot_pdf))
        rdoc.close()

        re_eng = PdfEngine(str(rot_pdf))
        rhits = re_eng.search_all("GIZLI_METIN")
        assert len(rhits) == 1
        vis_r = rhits[0].rect
        re_eng.apply_redaction(0, vis_r)
        assert "GIZLI_METIN" not in re_eng.get_page_text(0), "Döndürülmüş sayfada karartma metni silmedi"

        re_hl = PdfEngine(str(rot_pdf))
        re_hl.add_highlight(0, vis_r)
        hl_ann = re_hl.get_page_annots(0)[0]
        assert abs(hl_ann.rect.x0 - vis_r.x0) < 12 and abs(hl_ann.rect.y0 - vis_r.y0) < 12

        r_imgs = re_hl.get_page_images(0)
        assert len(r_imgs) == 1 and re_hl.doc[0].rect.contains(r_imgs[0].rect)
        target_img_r = fitz.Rect(20, 20, 120, 120)
        re_hl.transform_image(0, r_imgs[0].xref, target_img_r, smask=r_imgs[0].smask, old_rect=r_imgs[0].rect)
        chk_pix = re_hl.doc[0].get_pixmap(clip=target_img_r, alpha=False)
        red_px = sum(
            1 for idx in range(0, len(chk_pix.samples), 3)
            if chk_pix.samples[idx] > 200 and chk_pix.samples[idx + 1] < 60
        )
        assert red_px > 100, "Döndürülmüş sayfada taşınan resim hedef konumda görünmüyor"

        re_hl.add_watermark("ÇOK UZUN TÜRKÇE FİLİGRAN METNİ ÖRNEĞİDİR")
        re_hl.add_page_numbers()
        pn_blocks = [b for b in re_hl.get_text_blocks(0) if "1 / 1" in b.text]
        assert pn_blocks and pn_blocks[0].rect.y0 > 300, "Döndürülmüş sayfada sayfa numarası alt banda yerleşmedi"
        re_eng.close()
        re_hl.close()

        # 13. Türkçe büyük/küçük harf duyarsız arama ve Bul & Değiştir
        tr_pdf = tmp_dir / "tr_case.pdf"
        tdoc = fitz.open()
        tpg = tdoc.new_page()
        tpg.insert_text(fitz.Point(50, 80), "İSTANBUL ve ISPARTA", fontsize=14, fontname=tag, fontfile=fpath)
        tdoc.save(str(tr_pdf))
        tdoc.close()
        tre = PdfEngine(str(tr_pdf))
        assert len(tre.search_all("istanbul")) == 1
        assert len(tre.search_all("ısparta")) == 1
        assert tre.replace_all_text("istanbul", "Ankara") == 1
        assert "Ankara" in tre.get_page_text(0)
        tre.close()

        # 14. Şifreli PDF kaydetme koruması ve hatalı save() kurtarması
        enc_pdf = tmp_dir / "enc_keep.pdf"
        e_eng = PdfEngine(str(tr_pdf))
        e_eng.save(str(enc_pdf), password="parola123")
        e_eng.close()
        e_eng2 = PdfEngine(str(enc_pdf), password="parola123")
        e_eng2.add_sticky_note(0, fitz.Point(100, 120), "not")
        e_eng2.save()
        e_eng2.close()
        chk_enc = fitz.open(str(enc_pdf))
        assert chk_enc.needs_pass, "Ctrl+S sonrası şifreli PDF şifresiz kaydedildi!"
        chk_enc.close()

        e_fail = PdfEngine(str(tr_pdf))
        bad_dir = tmp_dir / "not_a_file_dir"
        bad_dir.mkdir()
        try:
            e_fail.save(str(bad_dir))
            assert False, "Klasör üzerine kayıt hata vermeliydi"
        except Exception:
            assert not e_fail.doc.is_closed, "Başarısız save() sonrası doc kapalı kaldı!"
            leftover = [p for p in tmp_dir.iterdir() if ".tmp." in p.name]
            assert not leftover, f"Geçici dosya temizlenmedi: {leftover}"
        e_fail.close()

        # 15. Excel çakışan birleştirme yok + Flow fallback DOCX testi
        ov_pdf = tmp_dir / "overlap_xlsx.pdf"
        odoc = fitz.open()
        opg = odoc.new_page(width=500, height=500)
        opg.insert_text(fitz.Point(100, 100), "RightCol", fontsize=12, fontname=tag, fontfile=fpath)
        opg.insert_text(fitz.Point(20, 100), "VeryLongSpanningTextAcrossColumns", fontsize=12, fontname=tag, fontfile=fpath)
        opg.insert_text(fitz.Point(20, 116), "Second line of same paragraph", fontsize=12, fontname=tag, fontfile=fpath)
        opg.insert_image(fitz.Rect(20, 160, 140, 240), filename=str(png_path))
        odoc.save(str(ov_pdf))
        odoc.close()
        ove = PdfEngine(str(ov_pdf))
        ov_xlsx = tmp_dir / "ov.xlsx"
        ove.export_to_xlsx(str(ov_xlsx))
        wb_ov = openpyxl.load_workbook(str(ov_xlsx))
        merges = list(wb_ov.active.merged_cells.ranges)
        for i in range(len(merges)):
            for j in range(i + 1, len(merges)):
                assert merges[i].isdisjoint(merges[j]), f"Çakışan Excel birleştirmesi: {merges[i]} vs {merges[j]}"

        from cebirci_pdf.docx_exporter import _export_flow_fallback

        fb_docx = tmp_dir / "flow_fb.docx"
        _export_flow_fallback(ove.doc, str(fb_docx), [0])
        assert fb_docx.is_file() and fb_docx.stat().st_size > 1000
        ove.close()

    print("✓ Tüm PdfEngine ve StateManager testleri başarıyla geçti.")


if __name__ == "__main__":
    run_tests()
