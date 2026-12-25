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

            # 8c. Kenar çubuğu kapat (kırmızı X) ve menü/F9 ile geri aç
            assert tab.sidebar.isVisible()
            tab.sidebar.toggle_btn.click()
            QTest.qWait(60)
            assert not tab.sidebar.isVisible()
            snap("04b_sidebar_hidden")
            win._toggle_sidebar()
            QTest.qWait(60)
            assert tab.sidebar.isVisible()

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
