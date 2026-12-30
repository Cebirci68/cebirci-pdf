"""Hoş geldiniz ekranı ve yardımcı diyaloglar."""

from __future__ import annotations

import datetime
import io
import os
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QBuffer, QIODevice, QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .icons import get_icon
from .theme import colors


class WelcomeWidget(QWidget):
    """Hiç PDF açık değilken gösterilen modern başlangıç ve son dosyalar ekranı."""

    open_requested = pyqtSignal()
    file_selected = pyqtSignal(str)
    remove_recent_requested = pyqtSignal(str)
    clear_recent_requested = pyqtSignal()

    def __init__(self, icon: QIcon | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAcceptDrops(True)

        self._colors: dict[str, str] = colors("dark")
        self._last_items: list[dict[str, Any]] = []
        self._hero_icon = icon

        root = QVBoxLayout(self)
        root.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.setContentsMargins(40, 32, 40, 32)

        col = QWidget()
        col.setMaximumWidth(720)
        col.setMinimumWidth(480)
        col_lay = QVBoxLayout(col)
        col_lay.setContentsMargins(0, 0, 0, 0)
        col_lay.setSpacing(14)

        # Hero
        self.icon_label = QLabel()
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        app_icon = self._hero_icon if (self._hero_icon and not self._hero_icon.isNull()) else QApplication.windowIcon()
        if not app_icon.isNull():
            self.icon_label.setPixmap(app_icon.pixmap(72, 72))
        col_lay.addWidget(self.icon_label)

        title = QLabel("Cebirci PDF")
        title.setObjectName("heroTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col_lay.addWidget(title)

        subtitle = QLabel("Hızlı, sade PDF görüntüleyici ve düzenleyici")
        subtitle.setObjectName("mutedLabel")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col_lay.addWidget(subtitle)

        # Sürükle-bırak alanı
        self.drop_zone = QFrame()
        self.drop_zone.setObjectName("dropZone")
        self.drop_zone.setProperty("dragActive", False)
        dz_lay = QVBoxLayout(self.drop_zone)
        dz_lay.setContentsMargins(24, 22, 24, 22)
        dz_lay.setSpacing(8)
        dz_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.dz_icon_lbl = QLabel()
        self.dz_icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dz_lay.addWidget(self.dz_icon_lbl)

        dz_text = QLabel("PDF dosyasını buraya sürükleyip bırakın")
        dz_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dz_lay.addWidget(dz_text)

        dz_or = QLabel("veya")
        dz_or.setObjectName("mutedLabel")
        dz_or.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dz_lay.addWidget(dz_or)

        open_btn = QPushButton("Dosya Seç  (Ctrl+O)")
        open_btn.setObjectName("primaryBtn")
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_btn.clicked.connect(self.open_requested.emit)
        dz_lay.addWidget(open_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        col_lay.addWidget(self.drop_zone)

        # Son Açılanlar başlığı
        sec_row = QHBoxLayout()
        sec_row.setContentsMargins(2, 6, 2, 0)
        recent_header = QLabel("Son Açılanlar")
        recent_header.setObjectName("sectionTitle")
        sec_row.addWidget(recent_header)
        sec_row.addStretch()
        self.clear_btn = QPushButton("Listeyi Temizle")
        self.clear_btn.setObjectName("linkBtn")
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(self.clear_recent_requested.emit)
        sec_row.addWidget(self.clear_btn)
        col_lay.addLayout(sec_row)

        self.recent_list = QListWidget()
        self.recent_list.setObjectName("recentList")
        self.recent_list.setFrameShape(QFrame.Shape.NoFrame)
        self.recent_list.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.recent_list.setSpacing(6)
        self.recent_list.setMaximumHeight(280)
        self.recent_list.itemClicked.connect(self._on_item_activated)
        col_lay.addWidget(self.recent_list)

        self.empty_label = QLabel("Henüz açılmış PDF yok")
        self.empty_label.setObjectName("mutedLabel")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setContentsMargins(0, 14, 0, 14)
        col_lay.addWidget(self.empty_label)

        hint = QLabel("İpucu: Bir dosyaya tıklayarak kaldığınız sayfadan devam edin.")
        hint.setObjectName("mutedLabel")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col_lay.addWidget(hint)

        root.addWidget(col)
        self.apply_theme(self._colors)

    def apply_theme(self, c: dict[str, str]) -> None:
        self._colors = c
        self.dz_icon_lbl.setPixmap(get_icon("open", c["accent"], 40).pixmap(40, 40))
        self.refresh_recent(self._last_items)

    def refresh_recent(self, items: list[dict[str, Any]]) -> None:
        self._last_items = list(items)
        self.recent_list.clear()
        has_items = bool(items)
        self.recent_list.setVisible(has_items)
        self.clear_btn.setVisible(has_items)
        self.empty_label.setVisible(not has_items)
        if not has_items:
            return

        home_str = str(Path.home())
        c = self._colors
        doc_svg = Path(__file__).resolve().parents[1] / "assets" / "cebirci-pdf-doc.svg"
        if doc_svg.is_file():
            file_pix = QIcon(str(doc_svg)).pixmap(28, 28)
        else:
            file_pix = get_icon("file", c["accent"], 20).pixmap(20, 20)
        close_ico = get_icon("close", c["icon"], 16)

        for entry in items:
            path = str(entry["path"])
            name = str(entry["name"])
            page = int(entry["page"]) + 1
            total = int(entry["total_pages"])
            page_txt = f"Sayfa {page}/{total}" if total > 0 else f"Sayfa {page}"

            short_path = path
            if short_path.startswith(home_str):
                short_path = "~" + short_path[len(home_str):]

            row_card = QFrame()
            row_card.setObjectName("recentRow")
            row_card.setFixedHeight(60)
            row_card.setCursor(Qt.CursorShape.PointingHandCursor)
            row_lay = QHBoxLayout(row_card)
            row_lay.setContentsMargins(12, 8, 10, 8)
            row_lay.setSpacing(12)

            tile = QLabel()
            tile.setObjectName("fileTile")
            tile.setFixedSize(40, 40)
            tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
            tile.setPixmap(file_pix)
            row_lay.addWidget(tile)

            info_col = QVBoxLayout()
            info_col.setContentsMargins(0, 0, 0, 0)
            info_col.setSpacing(2)

            lbl_name = QLabel(name)
            lbl_name.setStyleSheet("font-size: 13px; font-weight: 600;")
            info_col.addWidget(lbl_name)

            meta_raw = f"{page_txt}  •  {short_path}"
            fm = QFontMetrics(self.font())
            meta_elided = fm.elidedText(meta_raw, Qt.TextElideMode.ElideMiddle, 420)
            lbl_meta = QLabel(meta_elided)
            lbl_meta.setObjectName("mutedLabel")
            lbl_meta.setToolTip(path)
            info_col.addWidget(lbl_meta)

            row_lay.addLayout(info_col, 1)

            rm_btn = QToolButton()
            rm_btn.setIcon(close_ico)
            rm_btn.setIconSize(QSize(16, 16))
            rm_btn.setFixedSize(28, 28)
            rm_btn.setToolTip("Listeden kaldır")
            rm_btn.clicked.connect(lambda _c=False, p=path: self.remove_recent_requested.emit(p))
            row_lay.addWidget(rm_btn)

            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setSizeHint(QSize(0, 68))
            self.recent_list.addItem(item)
            self.recent_list.setItemWidget(item, row_card)

        list_h = min(280, len(items) * 74)
        self.recent_list.setFixedHeight(max(74, list_h))

    def _on_item_activated(self, item: QListWidgetItem) -> None:
        path = item.data(Qt.ItemDataRole.UserRole)
        if path:
            self.file_selected.emit(str(path))

    def _set_drag_active(self, active: bool) -> None:
        self.drop_zone.setProperty("dragActive", active)
        self.drop_zone.style().unpolish(self.drop_zone)
        self.drop_zone.style().polish(self.drop_zone)

    def dragEnterEvent(self, event: Any) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.toLocalFile().lower().endswith(".pdf"):
                    self._set_drag_active(True)
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dragLeaveEvent(self, event: Any) -> None:
        self._set_drag_active(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: Any) -> None:
        self._set_drag_active(False)
        for url in event.mimeData().urls():
            local = url.toLocalFile()
            if local.lower().endswith(".pdf") and os.path.isfile(local):
                self.file_selected.emit(local)
                event.acceptProposedAction()
                return


class MergeDialog(QDialog):
    """Başka PDF dosyalarını açık belgeye birleştirme penceresi."""

    def __init__(self, current_page: int, total_pages: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("PDF Birleştir")
        self.setMinimumWidth(460)
        self.selected_files: list[str] = []

        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Eklenecek PDF dosyalarını seçin (sırayla eklenecektir):"))

        self.file_list = QListWidget()
        lay.addWidget(self.file_list)

        btn_row = QHBoxLayout()
        add_btn = QPushButton("PDF Ekle...")
        add_btn.clicked.connect(self._add_files)
        rm_btn = QPushButton("Seçileni Çıkar")
        rm_btn.clicked.connect(self._remove_selected)
        btn_row.addWidget(add_btn)
        btn_row.addWidget(rm_btn)
        btn_row.addStretch()
        lay.addLayout(btn_row)

        form = QFormLayout()
        self.pos_combo = QComboBox()
        self.pos_combo.addItem("Belgenin Sonuna Ekle", total_pages)
        self.pos_combo.addItem("Belgenin Başına Ekle", 0)
        self.pos_combo.addItem(f"Geçerli Sayfadan Sonra (Sayfa {current_page + 1})", current_page + 1)
        form.addRow("Konum:", self.pos_combo)
        lay.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Birleştir")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("İptal")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def _add_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "Birleştirilecek PDF Dosyaları", "", "PDF Dosyaları (*.pdf)"
        )
        for f in files:
            if f not in self.selected_files:
                self.selected_files.append(f)
                self.file_list.addItem(f)

    def _remove_selected(self) -> None:
        row = self.file_list.currentRow()
        if row >= 0:
            self.file_list.takeItem(row)
            self.selected_files.pop(row)

    def insert_index(self) -> int:
        return int(self.pos_combo.currentData() or 0)


class SplitDialog(QDialog):
    """Belirli sayfa aralıklarını yeni PDF olarak ayırma/dışa aktarma penceresi."""

    def __init__(self, current_page: int, total_pages: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Sayfaları Ayır / Dışa Aktar")
        self.setMinimumWidth(400)
        self.total_pages = total_pages

        lay = QVBoxLayout(self)
        lay.addWidget(
            QLabel(
                f"Toplam {total_pages} sayfa var.\n"
                "Çıkarmak istediğiniz sayfaları girin (örnek: 1-3, 5, 8-10):"
            )
        )
        self.range_edit = QLineEdit(f"{current_page + 1}")
        lay.addWidget(self.range_edit)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Dışa Aktar...")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("İptal")
        buttons.accepted.connect(self._validate)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

        self.parsed_indices: list[int] = []

    def _validate(self) -> None:
        raw = self.range_edit.text().strip()
        indices: list[int] = []
        try:
            for part in raw.split(","):
                p = part.strip()
                if not p:
                    continue
                if "-" in p:
                    a_s, b_s = p.split("-", 1)
                    a, b = int(a_s.strip()), int(b_s.strip())
                    if a < 1 or b > self.total_pages or a > b:
                        raise ValueError
                    indices.extend(range(a - 1, b))
                else:
                    n = int(p)
                    if n < 1 or n > self.total_pages:
                        raise ValueError
                    indices.append(n - 1)
        except ValueError:
            QMessageBox.warning(
                self,
                "Geçersiz Aralık",
                f"Lütfen 1 ile {self.total_pages} arasında geçerli sayfa numaraları girin.",
            )
            return

        if not indices:
            QMessageBox.warning(self, "Boş Seçim", "En az bir sayfa seçmelisiniz.")
            return
        self.parsed_indices = indices
        self.accept()


class PropertiesDialog(QDialog):
    """PDF belge özellikleri ve metadata düzenleme penceresi."""

    def __init__(self, path: str, page_count: int, meta: dict[str, str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Belge Özellikleri")
        self.setMinimumWidth(440)

        lay = QVBoxLayout(self)
        form = QFormLayout()

        size_mb = os.path.getsize(path) / (1024 * 1024) if os.path.isfile(path) else 0.0
        form.addRow("Dosya:", QLabel(os.path.basename(path)))
        form.addRow("Konum:", QLabel(os.path.dirname(path)))
        form.addRow("Sayfa Sayısı:", QLabel(str(page_count)))
        form.addRow("Boyut:", QLabel(f"{size_mb:.2f} MB"))

        self.title_edit = QLineEdit(meta.get("title", ""))
        self.author_edit = QLineEdit(meta.get("author", ""))
        self.subject_edit = QLineEdit(meta.get("subject", ""))
        self.keywords_edit = QLineEdit(meta.get("keywords", ""))

        form.addRow("Başlık:", self.title_edit)
        form.addRow("Yazar:", self.author_edit)
        form.addRow("Konu:", self.subject_edit)
        form.addRow("Anahtar Kelimeler:", self.keywords_edit)
        lay.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Close
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Bilgileri Güncelle")
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("Kapat")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def get_updated_meta(self) -> dict[str, str]:
        return {
            "title": self.title_edit.text().strip(),
            "author": self.author_edit.text().strip(),
            "subject": self.subject_edit.text().strip(),
            "keywords": self.keywords_edit.text().strip(),
        }


class PasswordDialog(QDialog):
    """PDF dosyasını AES-256 parola ile şifreleyerek kaydetme penceresi."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("PDF Parola Koruması")
        self.setMinimumWidth(360)

        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.pw1 = QLineEdit()
        self.pw1.setEchoMode(QLineEdit.EchoMode.Password)
        self.pw2 = QLineEdit()
        self.pw2.setEchoMode(QLineEdit.EchoMode.Password)
        self.show_cb = QCheckBox("Parolayı göster")
        self.show_cb.toggled.connect(self._toggle_echo)

        form.addRow("Parola:", self.pw1)
        form.addRow("Parola (Tekrar):", self.pw2)
        lay.addLayout(form)
        lay.addWidget(self.show_cb)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Şifreli Kaydet...")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("İptal")
        buttons.accepted.connect(self._validate)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def _toggle_echo(self, checked: bool) -> None:
        mode = QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        self.pw1.setEchoMode(mode)
        self.pw2.setEchoMode(mode)

    def _validate(self) -> None:
        if not self.pw1.text():
            QMessageBox.warning(self, "Hata", "Parola boş olamaz.")
            return
        if self.pw1.text() != self.pw2.text():
            QMessageBox.warning(self, "Hata", "Parolalar eşleşmiyor.")
            return
        self.accept()

    def password(self) -> str:
        return self.pw1.text()


class ShortcutsDialog(QDialog):
    """Klavye kısayolları rehberi."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Klavye Kısayolları")
        self.setMinimumWidth(480)

        lay = QVBoxLayout(self)
        lay.setSpacing(12)
        rows = [
            ("Ctrl + O", "PDF Aç"),
            ("Ctrl + S / Ctrl + Shift + S", "Kaydet / Farklı Kaydet"),
            ("Ctrl + W", "Sekmeyi Kapat"),
            ("Ctrl + Tab / Ctrl + Shift + Tab", "Sekmeler Arası Geçiş"),
            ("Ctrl + E", "Düzenle Modunu Aç / Kapat"),
            ("Ctrl + Z / Ctrl + Y", "Geri Al / Yinele"),
            ("Ctrl + F / Ctrl + H", "Belge İçinde Ara / Bul ve Değiştir"),
            ("F3 / Shift + F3", "Sonraki / Önceki Eşleşme"),
            ("Ctrl + C / Ctrl + V", "Metni Kopyala / Panodan Resim Yapıştır"),
            ("Ctrl + D", "Düzenle Modunda Seçili Resmi Çoğalt"),
            ("Ok Tuşları / Shift+Ok", "Seçili Nesneyi Hassas Kaydır (1 / 10 pt)"),
            ("Ctrl + Tekerlek", "İmlece Odaklı Yakınlaştır / Uzaklaştır"),
            ("Ctrl + 0 / Ctrl + 1", "Genişliğe Sığdır / %100"),
            ("← → / PageUp PageDown", "Tek Sayfa / Sunumda Sayfa Değiştir"),
            ("Home / End", "İlk / Son Sayfa"),
            ("Delete", "Seçili Resmi veya Çizimi Sil"),
            ("F5", "Sunum Modu"),
            ("F9", "Kenar Çubuğunu Göster / Gizle"),
            ("F11", "Tam Ekran"),
            ("Esc", "Aramayı / Düzenleyiciyi / Sunumu Kapat"),
            ("F1", "Bu Yardım Penceresi"),
        ]
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        for idx, (k, v) in enumerate(rows):
            lbl_k = QLabel(k)
            lbl_k.setObjectName("kbd")
            lbl_k.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_v = QLabel(v)
            grid.addWidget(lbl_k, idx, 0)
            grid.addWidget(lbl_v, idx, 1)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)

        close_btn = QPushButton("Tamam")
        close_btn.setDefault(True)
        close_btn.clicked.connect(self.accept)
        lay.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)


def _parse_page_range_expr(raw: str, total_pages: int) -> list[int]:
    indices: list[int] = []
    for part in raw.split(","):
        p = part.strip()
        if not p:
            continue
        if "-" in p:
            a_s, b_s = p.split("-", 1)
            a, b = int(a_s.strip()), int(b_s.strip())
            if a < 1 or b > total_pages or a > b:
                raise ValueError
            indices.extend(range(a - 1, b))
        else:
            n = int(p)
            if n < 1 or n > total_pages:
                raise ValueError
            indices.append(n - 1)
    return indices


class DocxExportDialog(QDialog):
    """PDF -> Word (.docx) dışa aktarma modu ve sayfa aralığı seçim penceresi."""

    def __init__(self, total_pages: int, current_page: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Word Olarak Dışa Aktar (.docx)")
        self.setMinimumWidth(480)
        self.total_pages = total_pages
        self.selected_mode: str = "exact"
        self.selected_pages: list[int] | None = None

        lay = QVBoxLayout(self)
        lay.setSpacing(12)

        hdr = QLabel("Dönüştürme Modu")
        hdr.setObjectName("sectionTitle")
        lay.addWidget(hdr)

        self.mode_group = QButtonGroup(self)

        card_exact = QFrame()
        card_exact.setObjectName("modeCard")
        ce_lay = QVBoxLayout(card_exact)
        ce_lay.setSpacing(4)
        self.rb_exact = QRadioButton("Birebir Orijinal Görünüm (Önerilen)")
        self.rb_exact.setChecked(True)
        self.rb_exact.setStyleSheet("font-weight: 600;")
        lbl_exact = QLabel(
            "Sayfa düzeni, sütunlar, şekiller, tablolar ve konumlar %100 korunur; "
            "tüm metin ve tablolar Word'de doğrudan düzenlenebilir."
        )
        lbl_exact.setObjectName("mutedLabel")
        lbl_exact.setWordWrap(True)
        ce_lay.addWidget(self.rb_exact)
        ce_lay.addWidget(lbl_exact)
        lay.addWidget(card_exact)

        card_flow = QFrame()
        card_flow.setObjectName("modeCard")
        cf_lay = QVBoxLayout(card_flow)
        cf_lay.setSpacing(4)
        self.rb_flow = QRadioButton("Akıcı Belge Düzeni")
        self.rb_flow.setStyleSheet("font-weight: 600;")
        lbl_flow = QLabel(
            "Düz metin ağırlıklı belgeler için standart kayan Word paragrafları oluşturur."
        )
        lbl_flow.setObjectName("mutedLabel")
        lbl_flow.setWordWrap(True)
        cf_lay.addWidget(self.rb_flow)
        cf_lay.addWidget(lbl_flow)
        lay.addWidget(card_flow)

        self.mode_group.addButton(self.rb_exact)
        self.mode_group.addButton(self.rb_flow)

        scope_hdr = QLabel(f"Sayfa Kapsamı (Toplam {total_pages} sayfa)")
        scope_hdr.setObjectName("sectionTitle")
        lay.addWidget(scope_hdr)

        self.rb_all = QRadioButton("Tüm sayfalar")
        self.rb_all.setChecked(True)
        lay.addWidget(self.rb_all)

        range_row = QHBoxLayout()
        self.rb_range = QRadioButton("Sayfa aralığı:")
        self.range_edit = QLineEdit(f"{current_page + 1}")
        self.range_edit.setPlaceholderText("Örnek: 1-3, 5")
        self.range_edit.setEnabled(False)
        self.rb_range.toggled.connect(self.range_edit.setEnabled)
        range_row.addWidget(self.rb_range)
        range_row.addWidget(self.range_edit, 1)
        lay.addLayout(range_row)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Dönüştür ve Kaydet...")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("İptal")
        buttons.accepted.connect(self._validate)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def _validate(self) -> None:
        self.selected_mode = "exact" if self.rb_exact.isChecked() else "flow"
        if self.rb_all.isChecked():
            self.selected_pages = None
            self.accept()
            return
        try:
            indices = _parse_page_range_expr(self.range_edit.text().strip(), self.total_pages)
            if not indices:
                raise ValueError
            self.selected_pages = indices
            self.accept()
        except ValueError:
            QMessageBox.warning(
                self,
                "Geçersiz Sayfa Aralığı",
                f"Lütfen 1 ile {self.total_pages} arasında geçerli sayfa numaraları girin.",
            )


class SignaturePadWidget(QWidget):
    """Yumuşatılmış ıslak imza çizim alanı (şeffaf PNG çıktı üretir)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("signaturePad")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumSize(440, 180)
        self.setCursor(Qt.CursorShape.CrossCursor)

        self._strokes: list[tuple[list[QPointF], QColor, float]] = []
        self._active_pts: list[QPointF] = []
        self.pen_color = QColor("#1d4ed8")
        self.pen_width = 3.2

    def clear(self) -> None:
        self._strokes.clear()
        self._active_pts.clear()
        self.update()

    def is_empty(self) -> bool:
        return not self._strokes and not self._active_pts

    def mousePressEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._active_pts = [event.position()]
            self.update()

    def mouseMoveEvent(self, event: Any) -> None:
        if self._active_pts:
            pt = event.position()
            if (pt - self._active_pts[-1]).manhattanLength() >= 2.0:
                self._active_pts.append(pt)
                self.update()

    def mouseReleaseEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton and len(self._active_pts) >= 1:
            if len(self._active_pts) == 1:
                self._active_pts.append(self._active_pts[0] + QPointF(0.5, 0.5))
            self._strokes.append((list(self._active_pts), QColor(self.pen_color), self.pen_width))
            self._active_pts.clear()
            self.update()

    @staticmethod
    def _draw_smooth_stroke(painter: QPainter, pts: list[QPointF], color: QColor, width: float) -> None:
        if len(pts) < 2:
            return
        pen = QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        path = QPainterPath(pts[0])
        if len(pts) == 2:
            path.lineTo(pts[1])
        else:
            for i in range(1, len(pts) - 1):
                mid = (pts[i] + pts[i + 1]) * 0.5
                path.quadTo(pts[i], mid)
            path.lineTo(pts[-1])
        painter.drawPath(path)

    def paintEvent(self, _event: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # Hafif imza rehber çizgisi
        painter.setPen(QPen(QColor(203, 213, 225), 1.0, Qt.PenStyle.DashLine))
        y_guide = int(self.height() * 0.74)
        painter.drawLine(24, y_guide, self.width() - 24, y_guide)

        for pts, col, w in self._strokes:
            self._draw_smooth_stroke(painter, pts, col, w)
        if self._active_pts:
            self._draw_smooth_stroke(painter, self._active_pts, self.pen_color, self.pen_width)

    def export_cropped_png(self) -> tuple[bytes, float] | None:
        if not self._strokes:
            return None
        scale = 3.0
        img = QImage(int(self.width() * scale), int(self.height() * scale), QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        painter = QPainter(img)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.scale(scale, scale)
        for pts, col, w in self._strokes:
            self._draw_smooth_stroke(painter, pts, col, w)
        painter.end()

        # Kırpma sınırlarını bul
        all_pts = [pt for pts, _, _ in self._strokes for pt in pts]
        pad = 10.0
        min_x = max(0, int((min(p.x() for p in all_pts) - pad) * scale))
        min_y = max(0, int((min(p.y() for p in all_pts) - pad) * scale))
        max_x = min(img.width(), int((max(p.x() for p in all_pts) + pad) * scale))
        max_y = min(img.height(), int((max(p.y() for p in all_pts) + pad) * scale))
        cropped = img.copy(min_x, min_y, max(20, max_x - min_x), max(20, max_y - min_y))

        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        cropped.save(buf, "PNG")
        data = bytes(buf.data())
        aspect = cropped.width() / max(1.0, float(cropped.height()))
        return data, aspect


class SignatureStampDialog(QDialog):
    """Islak imza çizme/kaydetme ve hazır Türkçe kaşe/damga oluşturma penceresi."""

    SIGNATURES_DIR = Path.home() / ".config" / "cebirci-pdf" / "signatures"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("İmza ve Kaşe / Damga")
        self.setMinimumWidth(520)
        self.result_png: bytes | None = None
        self.result_aspect: float = 2.4

        lay = QVBoxLayout(self)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs)

        # --- Sekme 1: Islak İmza ---
        sig_tab = QWidget()
        s_lay = QVBoxLayout(sig_tab)
        s_lay.setSpacing(8)

        ctrl_row = QHBoxLayout()
        ctrl_row.addWidget(QLabel("Kalem Rengi:"))
        for name, hx in (("Mavi", "#1d4ed8"), ("Siyah", "#111827"), ("Kırmızı", "#dc2626")):
            btn = QPushButton(name)
            btn.setFixedHeight(28)
            btn.clicked.connect(lambda _c=False, c=hx: self._set_sig_color(c))
            ctrl_row.addWidget(btn)
        ctrl_row.addStretch()
        btn_load = QPushButton("PNG Yükle...")
        btn_load.clicked.connect(self._load_sig_file)
        btn_clear = QPushButton("Temizle")
        btn_clear.clicked.connect(lambda: self.pad.clear())
        ctrl_row.addWidget(btn_load)
        ctrl_row.addWidget(btn_clear)
        s_lay.addLayout(ctrl_row)

        self.pad = SignaturePadWidget()
        s_lay.addWidget(self.pad)

        save_row = QHBoxLayout()
        self.save_sig_cb = QCheckBox("Bu imzayı sonraki kullanımlar için kaydet")
        self.save_sig_cb.setChecked(True)
        save_row.addWidget(self.save_sig_cb)
        save_row.addStretch()
        s_lay.addLayout(save_row)

        saved_row = QHBoxLayout()
        saved_lbl = QLabel("Kayıtlı İmzalar (tıklayıp doğrudan kullanabilirsiniz):")
        saved_lbl.setObjectName("mutedLabel")
        saved_row.addWidget(saved_lbl)
        saved_row.addStretch()
        self.del_saved_btn = QPushButton("Seçileni Sil")
        self.del_saved_btn.setFixedHeight(24)
        self.del_saved_btn.clicked.connect(self._delete_saved_sig)
        saved_row.addWidget(self.del_saved_btn)
        s_lay.addLayout(saved_row)

        self.saved_list = QListWidget()
        self.saved_list.setViewMode(QListWidget.ViewMode.IconMode)
        self.saved_list.setIconSize(QSize(110, 46))
        self.saved_list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.saved_list.setMaximumHeight(82)
        self.saved_list.itemDoubleClicked.connect(self._use_saved_sig)
        self.saved_list.itemClicked.connect(self._select_saved_sig)
        s_lay.addWidget(self.saved_list)
        self._selected_saved_bytes: bytes | None = None
        self._selected_saved_aspect: float = 2.4
        self._reload_saved_signatures()

        self.tabs.addTab(sig_tab, "Islak İmza")

        # --- Sekme 2: Kaşe / Damga ---
        stamp_tab = QWidget()
        st_lay = QVBoxLayout(stamp_tab)
        st_lay.setSpacing(10)

        presets_row = QHBoxLayout()
        for preset in ("ONAYLANDI", "ASLI GİBİDİR", "İNCELENDİ", "ÖNEMLİ", "TASLAK", "GİZLİ"):
            pbtn = QPushButton(preset)
            pbtn.setFixedHeight(28)
            pbtn.clicked.connect(lambda _c=False, t=preset: self._apply_stamp_preset(t))
            presets_row.addWidget(pbtn)
        st_lay.addLayout(presets_row)

        form = QFormLayout()
        self.stamp_title = QLineEdit("ONAYLANDI")
        self.stamp_title.textChanged.connect(self._update_stamp_preview)
        self.stamp_sub = QLineEdit(datetime.date.today().strftime("%d.%m.%Y"))
        self.stamp_sub.textChanged.connect(self._update_stamp_preview)
        self.stamp_color_combo = QComboBox()
        self.stamp_color_combo.addItem("Kırmızı", "#dc2626")
        self.stamp_color_combo.addItem("Mavi", "#1d4ed8")
        self.stamp_color_combo.addItem("Yeşil", "#15803d")
        self.stamp_color_combo.addItem("Siyah", "#111827")
        self.stamp_color_combo.currentIndexChanged.connect(self._update_stamp_preview)
        form.addRow("Kaşe Başlığı:", self.stamp_title)
        form.addRow("Alt Satır / Tarih:", self.stamp_sub)
        form.addRow("Kaşe Rengi:", self.stamp_color_combo)
        st_lay.addLayout(form)

        self.stamp_preview = QLabel()
        self.stamp_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stamp_preview.setMinimumHeight(110)
        st_lay.addWidget(self.stamp_preview)
        self._update_stamp_preview()

        self.tabs.addTab(stamp_tab, "Kaşe / Damga")

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Sayfaya Yerleştir")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("İptal")
        buttons.accepted.connect(self._accept_current)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def _set_sig_color(self, hex_c: str) -> None:
        self.pad.pen_color = QColor(hex_c)

    def _reload_saved_signatures(self) -> None:
        self.saved_list.clear()
        if not self.SIGNATURES_DIR.is_dir():
            return
        for p in sorted(self.SIGNATURES_DIR.glob("*.png"), reverse=True):
            pix = QPixmap(str(p))
            if pix.isNull():
                continue
            item = QListWidgetItem(QIcon(pix), "")
            item.setData(Qt.ItemDataRole.UserRole, str(p))
            self.saved_list.addItem(item)

    def _select_saved_sig(self, item: QListWidgetItem) -> None:
        path = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if path and os.path.isfile(path):
            data = Path(path).read_bytes()
            pix = QPixmap(path)
            self._selected_saved_bytes = data
            self._selected_saved_aspect = pix.width() / max(1.0, float(pix.height()))

    def _use_saved_sig(self, item: QListWidgetItem) -> None:
        self._select_saved_sig(item)
        if self._selected_saved_bytes:
            self.result_png = self._selected_saved_bytes
            self.result_aspect = self._selected_saved_aspect
            self.accept()

    def _delete_saved_sig(self) -> None:
        item = self.saved_list.currentItem()
        if item is None:
            return
        path = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if path and os.path.isfile(path):
            try:
                os.unlink(path)
            except OSError:
                return
        self._selected_saved_bytes = None
        self._reload_saved_signatures()

    def _load_sig_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "İmza Resmi Seç", "", "Resimler (*.png *.jpg *.jpeg *.webp)"
        )
        if not path:
            return
        img = QImage(path)
        if img.isNull():
            return
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "PNG")
        self.result_png = bytes(buf.data())
        self.result_aspect = img.width() / max(1.0, float(img.height()))
        self.accept()

    def _apply_stamp_preset(self, text: str) -> None:
        self.stamp_title.setText(text)
        if text in ("ONAYLANDI", "ASLI GİBİDİR"):
            self.stamp_color_combo.setCurrentIndex(1 if text == "ASLI GİBİDİR" else 2)
        elif text in ("ÖNEMLİ", "GİZLİ"):
            self.stamp_color_combo.setCurrentIndex(0)

    def _render_stamp_image(self) -> QImage:
        title = self.stamp_title.text().strip() or "ONAYLANDI"
        sub = self.stamp_sub.text().strip()
        col = QColor(str(self.stamp_color_combo.currentData() or "#dc2626"))

        w, h = 520, 170 if sub else 130
        img = QImage(w, h, QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Çift çerçeve
        p.setPen(QPen(col, 6.0))
        p.drawRoundedRect(8, 8, w - 16, h - 16, 16, 16)
        p.setPen(QPen(col, 2.0))
        p.drawRoundedRect(16, 16, w - 32, h - 32, 10, 10)

        p.setPen(col)
        max_tw = w - 48
        title_pt = 28
        f_title = QFont("Noto Sans", title_pt, QFont.Weight.Bold)
        while title_pt > 11 and QFontMetrics(f_title).horizontalAdvance(title) > max_tw:
            title_pt -= 1
            f_title.setPointSize(title_pt)
        p.setFont(f_title)
        if sub:
            p.drawText(QRectF(20, 18, w - 40, h * 0.56), Qt.AlignmentFlag.AlignCenter, title)
            sub_pt = 15
            f_sub = QFont("Noto Sans", sub_pt, QFont.Weight.DemiBold)
            while sub_pt > 9 and QFontMetrics(f_sub).horizontalAdvance(sub) > max_tw:
                sub_pt -= 1
                f_sub.setPointSize(sub_pt)
            p.setFont(f_sub)
            p.drawText(QRectF(20, h * 0.58, w - 40, h * 0.30), Qt.AlignmentFlag.AlignCenter, sub)
        else:
            p.drawText(QRectF(20, 16, w - 40, h - 32), Qt.AlignmentFlag.AlignCenter, title)
        p.end()
        return img

    def _update_stamp_preview(self) -> None:
        img = self._render_stamp_image()
        pix = QPixmap.fromImage(img).scaled(
            280, 96, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
        self.stamp_preview.setPixmap(pix)

    def _accept_current(self) -> None:
        if self.tabs.currentIndex() == 0:
            res = self.pad.export_cropped_png()
            if res is not None:
                data, aspect = res
                if self.save_sig_cb.isChecked():
                    try:
                        self.SIGNATURES_DIR.mkdir(parents=True, exist_ok=True)
                        fname = f"imza_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                        (self.SIGNATURES_DIR / fname).write_bytes(data)
                    except Exception:
                        pass
                self.result_png = data
                self.result_aspect = aspect
                self.accept()
                return
            if self._selected_saved_bytes is not None:
                self.result_png = self._selected_saved_bytes
                self.result_aspect = self._selected_saved_aspect
                self.accept()
                return
            QMessageBox.information(self, "İmza Boş", "Lütfen imza çizin veya kayıtlı bir imza seçin.")
            return

        img = self._render_stamp_image()
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "PNG")
        self.result_png = bytes(buf.data())
        self.result_aspect = img.width() / max(1.0, float(img.height()))
        self.accept()


class WatermarkDialog(QDialog):
    """Belgeye vektörel filigran ekleme penceresi."""

    def __init__(self, total_pages: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Filigran Ekle")
        self.setMinimumWidth(400)
        self.total_pages = total_pages

        lay = QVBoxLayout(self)
        form = QFormLayout()

        self.text_edit = QLineEdit("ÖRNEKTİR")
        self.size_spin = QSpinBox()
        self.size_spin.setRange(16, 120)
        self.size_spin.setValue(48)
        self.size_spin.setSuffix(" pt")

        self.opacity_spin = QSpinBox()
        self.opacity_spin.setRange(8, 85)
        self.opacity_spin.setValue(22)
        self.opacity_spin.setSuffix(" %")

        self.angle_combo = QComboBox()
        self.angle_combo.addItem("Çapraz (45°)", 45.0)
        self.angle_combo.addItem("Ters Çapraz (-45°)", -45.0)
        self.angle_combo.addItem("Yatay (0°)", 0.0)

        self.color_combo = QComboBox()
        self.color_combo.addItem("Gri", (0.55, 0.58, 0.65))
        self.color_combo.addItem("Kırmızı", (0.85, 0.18, 0.18))
        self.color_combo.addItem("Mavi", (0.15, 0.35, 0.85))
        self.color_combo.addItem("Siyah", (0.10, 0.10, 0.10))

        form.addRow("Filigran Metni:", self.text_edit)
        form.addRow("Yazı Boyutu:", self.size_spin)
        form.addRow("Saydamlık:", self.opacity_spin)
        form.addRow("Yön / Açı:", self.angle_combo)
        form.addRow("Renk:", self.color_combo)
        lay.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Uygula")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("İptal")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)


class PageNumberDialog(QDialog):
    """Belge sayfalarına otomatik sayfa numarası ekleme penceresi."""

    def __init__(self, total_pages: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Sayfa Numarası Ekle")
        self.setMinimumWidth(380)

        lay = QVBoxLayout(self)
        form = QFormLayout()

        self.pos_combo = QComboBox()
        self.pos_combo.addItem("Alt Orta", "bottom_center")
        self.pos_combo.addItem("Alt Sağ", "bottom_right")
        self.pos_combo.addItem("Alt Sol", "bottom_left")
        self.pos_combo.addItem("Üst Sağ", "top_right")
        self.pos_combo.addItem("Üst Orta", "top_center")

        self.fmt_combo = QComboBox()
        self.fmt_combo.addItem("1 / " + str(total_pages), "{n} / {total}")
        self.fmt_combo.addItem("Sayfa 1", "Sayfa {n}")
        self.fmt_combo.addItem("- 1 -", "- {n} -")
        self.fmt_combo.addItem("1", "{n}")

        self.start_spin = QSpinBox()
        self.start_spin.setRange(1, 9999)
        self.start_spin.setValue(1)

        self.size_spin = QDoubleSpinBox()
        self.size_spin.setRange(7.0, 24.0)
        self.size_spin.setValue(10.5)
        self.size_spin.setSuffix(" pt")

        form.addRow("Konum:", self.pos_combo)
        form.addRow("Biçim:", self.fmt_combo)
        form.addRow("Başlangıç Numarası:", self.start_spin)
        form.addRow("Yazı Boyutu:", self.size_spin)
        lay.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Numaraları Ekle")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("İptal")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
