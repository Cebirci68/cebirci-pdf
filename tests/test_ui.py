"""Cebirci PDF arayüz ve etkileşim testleri (offscreen)."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("CEBIRCI_PDF_NO_SINGLE", "1")

import pymupdf as fitz
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMessageBox

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cebirci_pdf.state as state_mod
from cebirci_pdf.main_window import MainWindow
from cebirci_pdf.pdf_engine import resolve_turkish_font


def _build_sample_pdf(pdf_path: Path, png_path: Path) -> None:
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 120, 80), False)
    pix.clear_with(150)
    pix.save(str(png_path))

    doc = fitz.open()
    tag, fpath = resolve_turkish_font()
    for i in range(5):
        page = doc.new_page(width=595, height=842)
        page.insert_text(
            fitz.Point(60, 90),
            f"Bölüm {i + 1}: Türkçe Başlık çğıöşü",
            fontsize=22,
            fontname=tag,
            fontfile=fpath,
            color=(0, 0, 0),
        )
        page.insert_textbox(
            fitz.Rect(60, 120, 535, 400),
            "Lorem ipsum dolor sit amet, şğüçö. " * 12,
            fontsize=11,
            fontname=tag,
            fontfile=fpath,
            color=(0.1, 0.1, 0.1),
        )
        if i == 0:
            page.insert_image(fitz.Rect(60, 420, 220, 520), filename=str(png_path))
    doc.set_toc([[1, "Bölüm 1", 1], [1, "Bölüm 2", 2], [2, "Alt Başlık", 2]])
    doc.save(str(pdf_path))
    doc.close()


def run_ui_tests() -> None:
    shots_dir_env = os.environ.get("CEBIRCI_PDF_SHOTS")
    shots_dir = Path(shots_dir_env) if shots_dir_env else None
    if shots_dir is not None:
        shots_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        state_mod.STATE_FILE = tmp_dir / "state.json"

        pdf_path = tmp_dir / "ornek_belge.pdf"
        png_path = tmp_dir / "ornek.png"
        _build_sample_pdf(pdf_path, png_path)

        orig_question = QMessageBox.question
        QMessageBox.question = staticmethod(lambda *a, **kw: QMessageBox.StandardButton.Discard)  # type: ignore[assignment]
        try:
            app = QApplication.instance() or QApplication(sys.argv)
            app.setStyle("Fusion")

            win = MainWindow(initial_files=[])
            win.resize(1400, 900)
            win.show()
            QTest.qWait(150)

            def snap(name: str) -> None:
                if shots_dir is not None:
                    app.processEvents()
                    win.grab().save(str(shots_dir / f"{name}.png"))

            # 1. Hoş geldin ekranı aktif
            assert win.stack.currentWidget() is win.welcome
            snap("01_welcome_dark")

            # 2. PDF aç ve araç çubuğu senkronunu doğrula
            win.open_pdf(str(pdf_path))
            QTest.qWait(220)
            assert win.tabs.count() == 1
            tab = win.current_tab()
            assert tab is not None
            expected_pct = f"{int(round(tab.canvas.zoom * 100))}%"
            assert win.zoom_combo.currentText() == expected_pct, (
                f"Beklenen zoom {expected_pct}, görünen {win.zoom_combo.currentText()}"
            )
            assert win.page_input.text() == "1"
            snap("02_doc_dark")

            # 3. Tema değişimi ve düzenle modu araçları
            win._toggle_ui_theme()
            QTest.qWait(100)
            snap("03_doc_light")
            win._toggle_ui_theme()
            QTest.qWait(100)

            win.edit_toggle_btn.setChecked(True)
            QTest.qWait(80)
            for btn in win.tool_group.buttons():
                tid = str(btn.property("tool_id"))
                if tid == "stamp":
                    continue  # modal diyalog açar
                btn.click()
                assert tab.canvas.active_tool == tid
            win.tool_group.buttons()[0].click()
            snap("04_edit_dark")

            # 3b. Panodan resim yapıştırma + Undo
            from PyQt6.QtGui import QImage
            clip_img = QImage(64, 48, QImage.Format.Format_RGB32)
            clip_img.fill(0xFF3B82F6)
            app.clipboard().setImage(clip_img)
            img_before = len(tab.engine.get_page_images(0))
            assert tab.canvas.paste_clipboard_image() is True
            assert len(tab.engine.get_page_images(0)) == img_before + 1
            win._undo()
            assert len(tab.engine.get_page_images(0)) == img_before

            # 3c. Ctrl+H Bul ve Değiştir arayüzü üzerinden canlı değiştirme
            win._open_replace()
            QTest.qWait(40)
            assert tab.find_bar.rep_row.isVisible()
            tab.find_bar.input.setText("Türkçe Başlık")
            tab.find_bar.replace_input.setText("Güncel Başlık")
            tab.find_bar.rep_all_btn.click()
            QTest.qWait(60)
            assert "Güncel Başlık" in tab.engine.doc[0].get_text()
            win._on_escape()
            win.edit_toggle_btn.setChecked(False)

            # 4. Tek sayfa modunda klavye ile gezinme
            win.view_combo.setCurrentIndex(win.view_combo.findData("single"))
            QTest.qWait(80)
            tab.canvas.setFocus()
            QTest.keyClick(tab.canvas, Qt.Key.Key_Right)
            QTest.qWait(80)
            assert tab.canvas.current_page == 1
            QTest.keyClick(tab.canvas, Qt.Key.Key_Home)
            QTest.qWait(80)
            assert tab.canvas.current_page == 0

            # 5. Sunum modu giriş/çıkış ve geri yükleme
            prev_view = tab.canvas.view_mode
            prev_fit = tab.canvas.fit_mode
            win._toggle_presentation()
            QTest.qWait(100)
            assert not win.main_tb.isVisible()
            assert tab.canvas.view_mode == "single"
            win._toggle_presentation()
            QTest.qWait(100)
            assert win.main_tb.isVisible()
            assert tab.canvas.view_mode == prev_view
            assert tab.canvas.fit_mode == prev_fit

            # 6. Sayfa taşıma doğrulaması
            tab._move_page(0, 2)
            QTest.qWait(80)
            assert "Bölüm 1" in tab.engine.doc[2].get_text()

            # 7. Arama ve Esc zinciri
            win._open_find()
            tab.find_bar.input.setText("Lorem")
            QTest.qWait(60)
            assert len(tab._hits) > 0
            assert tab.find_bar.isVisible()
            win._on_escape()
            assert not tab.find_bar.isVisible()

            # 8. İmleç odaklı tekerlek zoom
            old_zoom = tab.canvas.zoom
            tab._on_wheel_zoom(1.12, QPointF(200.0, 200.0))
            assert tab.canvas.zoom > old_zoom

            # 8b. Okuma ve düzenleme modlarında fare hareketi (hover) + karakter bazlı metin seçme/kopyalama/snapshot
            lay0 = tab.canvas._layouts[0]
            QTest.mouseMove(tab.canvas, lay0.rect.center().toPoint())
            QTest.qWait(40)
            tab.engine.add_shape(0, "rect", fitz.Point(80, 140), fitz.Point(180, 200))
            tab.canvas.invalidate_overlays()
            win.edit_toggle_btn.setChecked(True)
            QTest.qWait(40)
            QTest.mouseMove(tab.canvas, lay0.rect.center().toPoint())
            QTest.qWait(40)

            # Düzenleme modunda metin bloğuna tek tıklama -> canlı metin düzenleyici açılmalı ve değişiklik kaydedilmeli
            blocks0 = tab.canvas._get_texts(0)
            assert len(blocks0) > 0
            tb0 = blocks0[0]
            click_pt = tab.canvas._pdf_to_widget_rect(lay0, tb0.rect).center().toPoint()
            QTest.mouseClick(tab.canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, click_pt)
            QTest.qWait(50)
            assert tab.canvas.inline_editor.isVisible(), "Düzenleme modunda metne tıklayınca inline_editor açılmadı"
            assert tab.canvas.text_format_bar.isVisible(), "Düzenleme modunda metne tıklayınca text_format_bar açılmadı"
            tab.canvas.inline_editor.editor.setPlainText("Canlı Düzenlenen Başlık ĞÜŞİÖÇ")
            tab.canvas._commit_on_page_text()
            QTest.qWait(40)
            assert "Canlı Düzenlenen Başlık ĞÜŞİÖÇ" in tab.engine.doc[0].get_text()

            win.edit_toggle_btn.setChecked(False)

            win.snapshot_btn.click()
            QTest.qWait(40)
            assert tab.canvas.read_mode == "snapshot"
            win.hand_btn.click()
            QTest.qWait(40)
            assert tab.canvas.read_mode == "hand"
            win.cursor_btn.click()
            QTest.qWait(40)
            assert tab.canvas.read_mode == "text_select"
            # Kısmi karakter seçimi + kopyala
            tab.canvas._text_sel_page = 0
            tab.canvas._text_sel_anchor = 0
            tab.canvas._text_sel_end = 5
            assert tab.canvas.has_text_selection()
            assert tab.canvas.copy_selected_text() is True
            assert len(app.clipboard().text().strip()) > 0
            # Tümünü seç + kopyala
            assert tab.canvas.select_all_text() is True
            assert tab.canvas.copy_selected_text() is True
            assert len(app.clipboard().text().strip()) > 10
            tab.canvas.clear_read_selection()
            assert not tab.canvas.has_text_selection()

            # 8c. Sekme çubuğu sol başındaki sabit yan panel aç/kapa düğmesi testi
            assert win.tabs.cornerWidget(Qt.Corner.TopLeftCorner) is win.tab_sidebar_btn
            assert tab.sidebar.isVisible()
            assert win.tab_sidebar_btn.isChecked()
            win.tab_sidebar_btn.click()
            QTest.qWait(60)
            assert not tab.sidebar.isVisible()
            assert not win.tab_sidebar_btn.isChecked()
            snap("04b_sidebar_hidden")
            win.tab_sidebar_btn.click()
            QTest.qWait(60)
            assert tab.sidebar.isVisible()
            assert win.tab_sidebar_btn.isChecked()

            # 8d. Sağ tık bağlam menüleri (Okuma modunda resim + Düzenleme modunda resim ve boş alan)
            # Not: 6. adımda sayfa 0 -> sayfa 2'ye taşındığı için gömülü resim sayfa 2'dedir
            img_page = next(i for i in range(tab.engine.page_count) if tab.canvas._get_images(i))
            tab.go_to_page(img_page)
            QTest.qWait(40)
            lay_ctx = tab.canvas.layout_for_page(img_page)
            assert lay_ctx is not None
            imgs_p = tab.canvas._get_images(img_page)
            assert len(imgs_p) > 0
            img_center = tab.canvas._pdf_to_widget_rect(lay_ctx, imgs_p[0].rect).center()
            # Okuma modunda resme sağ tık -> Resmi Kaydet ve Resmi Kopyala
            read_img_menu = tab.canvas._build_context_menu(img_center)
            assert read_img_menu is not None
            read_img_labels = [a.text() for a in read_img_menu.actions() if not a.isSeparator()]
            assert "Resmi Kaydet (PNG)..." in read_img_labels
            assert "Resmi Kopyala" in read_img_labels
            assert tab.canvas.copy_image_item(imgs_p[0]) is True
            assert not app.clipboard().image().isNull()

            # Düzenleme modunda seçili olmayan resme sağ tık
            win.edit_toggle_btn.setChecked(True)
            QTest.qWait(40)
            tab.canvas._selected_image = None
            edit_img_menu = tab.canvas._build_context_menu(img_center)
            assert edit_img_menu is not None
            edit_img_labels = [a.text() for a in edit_img_menu.actions() if not a.isSeparator()]
            for expected_lbl in (
                "Resmi Kaydet (PNG)...",
                "Resmi Kopyala",
                "Resmi 90° Döndür",
                "Resmi Değiştir...",
                "Resmi Çoğalt (Ctrl+D)",
                "Resmi Sil (Del)",
            ):
                assert expected_lbl in edit_img_labels, f"Eksik resim menüsü öğesi: {expected_lbl}"
            assert tab.canvas._selected_image is not None

            # Düzenleme modunda boş bir yere sağ tık -> kompakt sayfa + ekleme menüsü
            blank_pt = QPointF(lay_ctx.rect.right() - 25.0, lay_ctx.rect.bottom() - 25.0)
            blank_menu = tab.canvas._build_context_menu(blank_pt)
            assert blank_menu is not None
            blank_labels = [a.text() for a in blank_menu.actions() if not a.isSeparator()]
            for expected_lbl in (
                "Metin Ekle",
                "Resim Ekle...",
                "Sayfayı 90° Sağa Döndür",
                "Sayfayı 90° Sola Döndür",
                "Boş Sayfa Ekle",
                "Sayfayı Çoğalt",
                "Sayfayı Sil",
            ):
                assert expected_lbl in blank_labels, f"Eksik boş alan menüsü öğesi: {expected_lbl}"
            rot_before = tab.engine.doc[img_page].rotation
            for act in blank_menu.actions():
                if act.text() == "Sayfayı 90° Sağa Döndür":
                    act.trigger()
                    break
            QTest.qWait(40)
            assert tab.engine.doc[img_page].rotation == (rot_before + 90) % 360
            win._undo()
            QTest.qWait(40)
            win.edit_toggle_btn.setChecked(False)

            # 9b. Ardışık güncelleme denetimi (QThread silinmiş nesne çökme regresyon testi)
            import cebirci_pdf.updater as updater_mod
            from cebirci_pdf import __version__

            orig_fetch = updater_mod.fetch_update_info
            updater_mod.fetch_update_info = lambda timeout=8.0: {"version": __version__}
            try:
                win._start_update_check(manual=False)
                QTest.qWait(120)
                win._start_update_check(manual=False)
                QTest.qWait(120)
            finally:
                updater_mod.fetch_update_info = orig_fetch

            # 10. Sekmeyi kapat -> Hoş geldin ekranı (son dosya kartı görünümü)
            win._close_tab(0)
            QTest.qWait(120)
            assert win.tabs.count() == 0
            assert win.stack.currentWidget() is win.welcome

            # 11. Duyarlı pencere minimum genişliği, fill_shape senkronu, file:// URI & kaşe sığdırma
            win.edit_toggle_btn.setChecked(True)
            QTest.qWait(40)
            assert win.minimumSizeHint().width() <= 1050, (
                f"Pencere minimum genişliği çok büyük: {win.minimumSizeHint().width()}"
            )
            win.fill_shape_btn.setChecked(True)
            win.open_pdf(str(pdf_path))
            QTest.qWait(150)
            t2 = win.current_tab()
            assert t2 is not None and t2.canvas.fill_shape is True
            win._close_tab(0)
            QTest.qWait(80)

            import run as run_mod
            from cebirci_pdf.dialogs import SignatureStampDialog
            from cebirci_pdf.print_dialog import (
                PDF_VIRTUAL_PRINTER,
                CustomPrintDialog,
                PrintSettings,
                build_sheet_plans,
                execute_print_job,
                parse_page_range,
            )

            assert run_mod._resolve_input_path(Path(pdf_path).as_uri()) == str(pdf_path.resolve())
            stamp_dlg = SignatureStampDialog(win)
            stamp_dlg.stamp_title.setText("T.C. MİLLİ EĞİTİM BAKANLIĞI ONAYLANDI")
            stamp_img = stamp_dlg._render_stamp_image()
            assert not stamp_img.isNull() and stamp_img.width() == 520

            # 12. Özel Yazdırma Penceresi, canlı önizleme, N-up, kitapçık ve PDF çıktısı
            win.open_pdf(str(pdf_path))
            QTest.qWait(150)
            t_pr = win.current_tab()
            assert t_pr is not None

            assert parse_page_range("1-3, 5", 5) == [0, 1, 2, 4]
            # N-up 2x2 planlama (5 sayfa -> 2 yaprak)
            st_nup = PrintSettings(layout_mode="multiple", nup_preset="4", paper_key="A4")
            nup_sheets, nup_pages, nup_err = build_sheet_plans(st_nup, t_pr.engine, 0)
            assert nup_err is None and len(nup_pages) == 5 and len(nup_sheets) == 2
            assert nup_sheets[0].cells == [0, 1, 2, 3]
            assert nup_sheets[1].cells == [4, None, None, None]

            # Kitapçık (5 sayfa -> 8'e tamamlanır -> 4 yüz: Ön1 [None, 0], Arka1 [1, None], Ön2 [None, 2], Arka2 [3, 4])
            st_book = PrintSettings(layout_mode="booklet", booklet_subset="both", booklet_binding="left")
            book_sheets, _, book_err = build_sheet_plans(st_book, t_pr.engine, 0)
            assert book_err is None and len(book_sheets) == 4
            assert book_sheets[0].cells == [None, 0]
            assert book_sheets[3].cells == [3, 4]

            # Özel yazdırma diyaloğu etkileşim, kaydırmasız düzen, katlanabilir bölüm ve önizleme testi
            from PyQt6.QtWidgets import QScrollArea

            pr_dlg = CustomPrintDialog(
                t_pr.engine, current_page=1, state_mgr=win.state_mgr, theme_name="dark", parent=win
            )
            pr_dlg.show()
            QTest.qWait(120)
            assert len(pr_dlg.findChildren(QScrollArea)) == 0, "Sol panelde kaydırma alanı olmamalı"
            assert pr_dlg._colors["bg"] == "#2b2f36"
            assert not pr_dlg.advanced_content.isVisible()
            assert not pr_dlg.page_more_box.isVisible()
            assert pr_dlg.delay_spin.value() == 5
            assert pr_dlg.sheet_pos_lbl.text() == "1 / 5"

            # Slider ile yaprak değiştirme
            pr_dlg.sheet_slider.setValue(2)
            assert pr_dlg.sheet_pos_lbl.text() == "3 / 5"
            pr_dlg.sheet_slider.setValue(0)

            # Katlanabilir bölümleri aç/kapa ve görsel kaydet
            if shots_dir is not None:
                app.processEvents()
                pr_dlg.grab().save(str(shots_dir / "06_print_dark_compact.png"))

            pr_dlg.btn_page_more.click()
            assert pr_dlg.page_more_box.isVisible()
            pr_dlg.btn_advanced_toggle.click()
            assert pr_dlg.advanced_content.isVisible()
            if shots_dir is not None:
                app.processEvents()
                pr_dlg.grab().save(str(shots_dir / "07_print_dark_expanded.png"))

            pr_dlg.rb_custom.setChecked(True)
            pr_dlg.range_edit.setText("1-4")
            pr_dlg.subset_combo.setCurrentIndex(pr_dlg.subset_combo.findData("odd"))
            pr_dlg._rebuild_plan_and_preview()
            assert len(pr_dlg._sheets) == 2 and pr_dlg._selected_pages == [0, 2]
            pr_dlg.btn_mode_multi.click()
            pr_dlg._rebuild_plan_and_preview()
            assert len(pr_dlg._sheets) == 1
            pr_dlg.gray_cb.setChecked(True)
            pr_dlg._rebuild_plan_and_preview()

            # PrintSettings aralıklı yazdırma kalıcılık doğrulaması
            st_delay = PrintSettings(page_delay_enabled=True, page_delay_seconds=7)
            restored_delay = PrintSettings.from_persisted_dict(st_delay.to_persisted_dict())
            assert restored_delay.page_delay_enabled is True
            assert restored_delay.page_delay_seconds == 7

            pr_dlg.grab()  # paintEvent + preview_canvas render doğrulaması
            pr_dlg.close()

            # Açık temalı yazdırma penceresi doğrulaması
            pr_dlg_light = CustomPrintDialog(
                t_pr.engine, current_page=0, state_mgr=win.state_mgr, theme_name="light", parent=win
            )
            pr_dlg_light.show()
            QTest.qWait(80)
            if shots_dir is not None:
                app.processEvents()
                pr_dlg_light.grab().save(str(shots_dir / "08_print_light.png"))
            pr_dlg_light.close()

            # Sanal PDF yazıcısı ile gerçek PDF dosyası üretimi
            out_print_pdf = tmp_dir / "yazdirma_cikti.pdf"
            st_pdf = PrintSettings(
                printer_name=PDF_VIRTUAL_PRINTER,
                layout_mode="multiple",
                nup_preset="2",
                grayscale=True,
                draw_border=True,
                dpi=150,
            )
            pdf_sheets, _, pdf_err = build_sheet_plans(st_pdf, t_pr.engine, 0)
            assert pdf_err is None and len(pdf_sheets) == 3
            ok_pr, msg_pr = execute_print_job(
                t_pr.engine, st_pdf, pdf_sheets, parent=win, output_pdf_path=str(out_print_pdf)
            )
            assert ok_pr, f"PDF yazdırma başarısız: {msg_pr}"
            assert out_print_pdf.is_file() and out_print_pdf.stat().st_size > 1000
            printed_doc = fitz.open(str(out_print_pdf))
            assert len(printed_doc) == 3
            printed_doc.close()

            win._close_tab(0)
            QTest.qWait(80)

            win._toggle_ui_theme()
            QTest.qWait(100)
            snap("05_welcome_light")
            win._toggle_ui_theme()
            win.close()
        finally:
            QMessageBox.question = orig_question  # type: ignore[assignment]

    print("✓ Arayüz testleri başarıyla geçti.")


if __name__ == "__main__":
    run_ui_tests()
