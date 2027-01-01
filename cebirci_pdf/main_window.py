"""Ana pencere, çoklu sekme yönetimi, araç çubukları, yazdırma ve sunum modu."""

from __future__ import annotations

import os
import re
import sys
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QPoint, QPointF, QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import (
    QAction,
    QColor,
    QDesktopServices,
    QGuiApplication,
    QIcon,
    QIntValidator,
    QKeySequence,
    QShortcut,
)
from PyQt6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QButtonGroup,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME, __version__
from .icons import get_icon, swatch_icon
from .state import StateManager
from .theme import build_palette, colors, get_stylesheet

if TYPE_CHECKING:
    from .canvas import PdfScrollArea
    from .dialogs import WelcomeWidget
    from .pdf_engine import PdfEngine, SearchHit
    from .sidebar import PdfSidebar
    from .updater import UpdateCheckWorker

_PRESET_COLORS: list[tuple[str, str]] = [
    ("Kırmızı", "#ef4444"),
    ("Turuncu", "#f97316"),
    ("Sarı", "#eab308"),
    ("Yeşil", "#22c55e"),
    ("Mavi", "#3b82f6"),
    ("Mor", "#8b5cf6"),
    ("Siyah", "#111827"),
]


class FindBar(QFrame):
    """Belge içi hızlı arama ve değiştirme çubuğu (Ctrl+F / Ctrl+H)."""

    search_requested = pyqtSignal(str)
    next_requested = pyqtSignal()
    prev_requested = pyqtSignal()
    replace_one_requested = pyqtSignal(str, str)
    replace_all_requested = pyqtSignal(str, str)
    closed = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("findBar")
        self.setFrameShape(QFrame.Shape.StyledPanel)

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 5, 8, 5)
        root.setSpacing(5)

        lay = QHBoxLayout()
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)

        self.input = QLineEdit()
        self.input.setPlaceholderText("Belgede ara...")
        self.input.setMinimumWidth(210)
        self.input.textChanged.connect(self.search_requested.emit)
        self.input.returnPressed.connect(self.next_requested.emit)
        lay.addWidget(self.input)

        self.count_label = QLabel("0/0")
        self.count_label.setObjectName("mutedLabel")
        self.count_label.setMinimumWidth(48)
        self.count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.count_label)

        self.prev_btn = QToolButton()
        self.prev_btn.setToolTip("Önceki eşleşme (Shift+F3)")
        self.prev_btn.setFixedSize(26, 26)
        self.prev_btn.clicked.connect(self.prev_requested.emit)
        lay.addWidget(self.prev_btn)

        self.next_btn = QToolButton()
        self.next_btn.setToolTip("Sonraki eşleşme (F3)")
        self.next_btn.setFixedSize(26, 26)
        self.next_btn.clicked.connect(self.next_requested.emit)
        lay.addWidget(self.next_btn)

        self.toggle_rep_btn = QToolButton()
        self.toggle_rep_btn.setToolTip("Bul ve Değiştir (Ctrl+H)")
        self.toggle_rep_btn.setCheckable(True)
        self.toggle_rep_btn.setFixedSize(26, 26)
        self.toggle_rep_btn.toggled.connect(self._on_toggle_replace)
        lay.addWidget(self.toggle_rep_btn)

        self.close_btn = QToolButton()
        self.close_btn.setToolTip("Kapat (Esc)")
        self.close_btn.setFixedSize(26, 26)
        self.close_btn.clicked.connect(self.closed.emit)
        lay.addWidget(self.close_btn)
        root.addLayout(lay)

        self.rep_row = QWidget()
        rep_lay = QHBoxLayout(self.rep_row)
        rep_lay.setContentsMargins(0, 0, 0, 0)
        rep_lay.setSpacing(4)
        self.replace_input = QLineEdit()
        self.replace_input.setPlaceholderText("Yeni metin...")
        self.replace_input.setMinimumWidth(190)
        self.replace_input.returnPressed.connect(
            lambda: self.replace_one_requested.emit(self.input.text(), self.replace_input.text())
        )
        rep_lay.addWidget(self.replace_input, 1)

        self.rep_one_btn = QToolButton()
        self.rep_one_btn.setText("Değiştir")
        self.rep_one_btn.clicked.connect(
            lambda: self.replace_one_requested.emit(self.input.text(), self.replace_input.text())
        )
        rep_lay.addWidget(self.rep_one_btn)

        self.rep_all_btn = QToolButton()
        self.rep_all_btn.setText("Tümü")
        self.rep_all_btn.setToolTip("Belgedeki tüm eşleşmeleri değiştir")
        self.rep_all_btn.clicked.connect(
            lambda: self.replace_all_requested.emit(self.input.text(), self.replace_input.text())
        )
        rep_lay.addWidget(self.rep_all_btn)

        self.rep_row.hide()
        root.addWidget(self.rep_row)

        self.apply_icon_color("#c3cad6")

    def _on_toggle_replace(self, checked: bool) -> None:
        self.rep_row.setVisible(checked)
        self.adjustSize()

    def apply_icon_color(self, color: str) -> None:
        self.prev_btn.setIcon(get_icon("chevron_up", color, 15))
        self.next_btn.setIcon(get_icon("chevron_down", color, 15))
        self.toggle_rep_btn.setIcon(get_icon("replace", color, 15))
        self.close_btn.setIcon(get_icon("close", color, 15))

    def set_counts(self, current: int, total: int) -> None:
        if total == 0:
            self.count_label.setText("0/0")
        else:
            self.count_label.setText(f"{current + 1}/{total}")

    def focus_input(self, with_replace: bool = False) -> None:
        self.toggle_rep_btn.setChecked(with_replace)
        self.rep_row.setVisible(with_replace)
        self.adjustSize()
        self.show()
        self.raise_()
        self.input.setFocus()
        self.input.selectAll()


class PdfDocumentTab(QWidget):
    """Tek bir PDF dosyasını barındıran bağımsız sekme."""

    state_changed = pyqtSignal()
    title_changed = pyqtSignal(str)
    status_message = pyqtSignal(str)

    def __init__(self, engine: PdfEngine, state_mgr: StateManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.engine = engine
        self.state_mgr = state_mgr
        self._restoring = True

        self._hits: list[SearchHit] = []
        self._hit_idx: int = -1

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        lay.addWidget(self.splitter)

        from .canvas import PdfScrollArea
        from .sidebar import PdfSidebar

        self.sidebar = PdfSidebar()
        self.scroll_area = PdfScrollArea()
        self.canvas = self.scroll_area.canvas

        self.splitter.addWidget(self.sidebar)
        self.splitter.addWidget(self.scroll_area)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([250, 1000])

        self.find_bar = FindBar(self.scroll_area.viewport())
        self.find_bar.hide()

        self.page_indicator = QLabel(self.scroll_area.viewport())
        self.page_indicator.setObjectName("pageIndicator")
        self.page_indicator.hide()
        self._indicator_timer = QTimer(self)
        self._indicator_timer.setInterval(1200)
        self._indicator_timer.setSingleShot(True)
        self._indicator_timer.timeout.connect(self.page_indicator.hide)

        # Sinyaller
        self.sidebar.toggle_requested.connect(self.toggle_sidebar)
        self.sidebar.page_selected.connect(self.go_to_page)
        self.sidebar.rotate_page_requested.connect(self._rotate_page)
        self.sidebar.delete_page_requested.connect(self._delete_page)
        self.sidebar.duplicate_page_requested.connect(self._duplicate_page)
        self.sidebar.insert_blank_requested.connect(self._insert_blank_page)
        self.sidebar.export_page_image_requested.connect(self._export_page_png)
        self.sidebar.move_page_requested.connect(self._move_page)
        self.sidebar.bookmarks_changed.connect(self._save_bookmarks)

        self.scroll_area.zoom_step_requested.connect(self._on_wheel_zoom)
        self.scroll_area.verticalScrollBar().valueChanged.connect(self._on_scroll)

        self.canvas.document_modified.connect(self._on_doc_modified)
        self.canvas.current_page_changed.connect(self._on_canvas_page_changed)
        self.canvas.zoom_changed.connect(lambda _z: self.state_changed.emit())
        self.canvas.status_message.connect(self.status_message.emit)
        self.canvas.page_jump_requested.connect(self.go_to_page)
        self.canvas.rotate_page_requested.connect(self._rotate_page)
        self.canvas.delete_page_requested.connect(self._delete_page)
        self.canvas.duplicate_page_requested.connect(self._duplicate_page)
        self.canvas.insert_blank_requested.connect(self._insert_blank_page)

        self.find_bar.search_requested.connect(self._run_search)
        self.find_bar.next_requested.connect(lambda: self._step_search(1))
        self.find_bar.prev_requested.connect(lambda: self._step_search(-1))
        self.find_bar.replace_one_requested.connect(self._replace_one)
        self.find_bar.replace_all_requested.connect(self._replace_all)
        self.find_bar.closed.connect(self._close_find_bar)

        self._save_timer = QTimer(self)
        self._save_timer.setInterval(350)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self.persist_state)

        self._load_initial_state()

    def apply_theme(self, c: dict[str, str]) -> None:
        self.canvas.canvas_bg = QColor(c["canvas_bg"])
        self.canvas._icon_color = c["icon"]
        self.canvas.update()
        self.sidebar.apply_theme(c)
        self.find_bar.apply_icon_color(c["icon"])

    def set_sidebar_visible(self, visible: bool, save: bool = True) -> None:
        self.sidebar.setVisible(visible)
        if save:
            self.persist_state()
        self.state_changed.emit()

    def toggle_sidebar(self) -> None:
        self.set_sidebar_visible(not self.sidebar.isVisible())

    def _load_initial_state(self) -> None:
        st = self.state_mgr.get_doc_state(self.engine.path)
        self.canvas.zoom = float(st.get("zoom", 1.25))
        self.canvas.fit_mode = str(st.get("fit_mode", "fit_width"))
        self.canvas.view_mode = str(st.get("view_mode", "continuous"))
        self.canvas.reading_filter = str(st.get("reading_filter", "normal"))
        saved_page = max(0, min(int(st.get("page", 0)), max(0, self.engine.page_count - 1)))
        saved_scroll_y = float(st.get("scroll_y", 0.0))

        self.sidebar.setVisible(bool(st.get("sidebar_visible", True)))
        self.sidebar.tabs.setCurrentIndex(int(st.get("sidebar_tab", 0)))

        self.sidebar.bind_engine(self.engine, st.get("bookmarks", []))
        self.canvas.bind_engine(self.engine)
        self.canvas.current_page = saved_page

        def _restore_pos() -> None:
            self.canvas.relayout()
            if saved_scroll_y > 0.0 and self.canvas.view_mode == "continuous":
                self.canvas.scroll_to_page(saved_page, ratio_y=saved_scroll_y)
            else:
                self.canvas.scroll_to_page(saved_page)
            self.sidebar.set_current_page(saved_page)
            self._restoring = False
            self.state_changed.emit()

        QTimer.singleShot(0, _restore_pos)

    def persist_state(self) -> None:
        if self._restoring or self.engine.doc.is_closed:
            return
        vbar = self.scroll_area.verticalScrollBar()
        max_v = max(1, vbar.maximum())
        ratio = float(vbar.value()) / float(max_v) if vbar.maximum() > 0 else 0.0
        self.state_mgr.update_doc_state(
            self.engine.path,
            page=self.canvas.current_page,
            scroll_y=round(ratio, 5),
            zoom=round(self.canvas.zoom, 4),
            fit_mode=self.canvas.fit_mode,
            view_mode=self.canvas.view_mode,
            reading_filter=self.canvas.reading_filter,
            sidebar_visible=self.sidebar.isVisible(),
            sidebar_tab=self.sidebar.tabs.currentIndex(),
            total_pages=self.engine.page_count,
        )
        self.state_mgr.save()

    def _save_bookmarks(self, bookmarks: list[dict[str, Any]]) -> None:
        self.state_mgr.update_doc_state(self.engine.path, bookmarks=bookmarks)
        self.state_mgr.save()

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        if self.canvas.fit_mode in ("fit_width", "fit_page"):
            self.canvas.relayout()
        self._position_find_bar()
        self._position_page_indicator()

    def _position_find_bar(self) -> None:
        vp = self.scroll_area.viewport()
        self.find_bar.adjustSize()
        self.find_bar.move(max(8, vp.width() - self.find_bar.width() - 16), 12)

    def _position_page_indicator(self) -> None:
        if not self.page_indicator.isVisible():
            return
        vp = self.scroll_area.viewport()
        self.page_indicator.adjustSize()
        x = max(8, (vp.width() - self.page_indicator.width()) // 2)
        y = max(8, vp.height() - self.page_indicator.height() - 18)
        self.page_indicator.move(x, y)

    def _show_page_indicator(self) -> None:
        if self.engine.page_count <= 1:
            return
        self.page_indicator.setText(f"{self.canvas.current_page + 1} / {self.engine.page_count}")
        self.page_indicator.adjustSize()
        self.page_indicator.show()
        self.page_indicator.raise_()
        self._position_page_indicator()
        self._indicator_timer.start()

    def show_find_bar(self, with_replace: bool = False) -> None:
        self.find_bar.focus_input(with_replace=with_replace)
        self._position_find_bar()

    def _close_find_bar(self) -> None:
        self.find_bar.hide()
        self._hits.clear()
        self._hit_idx = -1
        self.canvas.set_search_results([], -1)
        self.canvas.setFocus()

    def _run_search(self, query: str) -> None:
        self._hits = self.engine.search_all(query)
        self._hit_idx = 0 if self._hits else -1
        self.find_bar.set_counts(self._hit_idx, len(self._hits))
        self.canvas.set_search_results(self._hits, self._hit_idx)
        if self._hit_idx >= 0:
            hit = self._hits[self._hit_idx]
            self.canvas.scroll_to_rect(hit.page_idx, hit.rect)

    def _step_search(self, delta: int) -> None:
        if not self._hits:
            return
        self._hit_idx = (self._hit_idx + delta) % len(self._hits)
        self.find_bar.set_counts(self._hit_idx, len(self._hits))
        self.canvas.set_search_results(self._hits, self._hit_idx)
        hit = self._hits[self._hit_idx]
        self.canvas.scroll_to_rect(hit.page_idx, hit.rect)

    def _replace_one(self, old_query: str, new_text: str) -> None:
        if not old_query.strip():
            return
        if not self._hits or self._hit_idx < 0:
            self._run_search(old_query)
            return
        hit = self._hits[self._hit_idx]
        try:
            if self.engine.replace_text_hit(hit, old_query, new_text):
                self.canvas.invalidate_overlays()
                self._on_doc_modified()
                self._run_search(old_query)
                self.status_message.emit("Eşleşen metin değiştirildi.")
        except Exception as exc:
            QMessageBox.warning(self, "Değiştirme Hatası", f"Metin değiştirilemedi:\n{exc}")

    def _replace_all(self, old_query: str, new_text: str) -> None:
        if not old_query.strip():
            return
        try:
            count = self.engine.replace_all_text(old_query, new_text)
            if count > 0:
                self.canvas.invalidate_overlays()
                self._on_doc_modified()
                self._run_search(old_query)
                self.status_message.emit(f"{count} adet metin değiştirildi.")
            else:
                self.status_message.emit("Değiştirilecek eşleşme bulunamadı.")
        except Exception as exc:
            QMessageBox.warning(self, "Değiştirme Hatası", f"Metinler değiştirilemedi:\n{exc}")

    def go_to_page(self, page_idx: int) -> None:
        self.canvas.scroll_to_page(page_idx)
        self.sidebar.set_current_page(self.canvas.current_page)
        self._show_page_indicator()
        self.state_changed.emit()
        self._save_timer.start()

    def _on_scroll(self) -> None:
        if self._restoring:
            return
        vis_page = self.canvas.detect_visible_page()
        if vis_page != self.canvas.current_page:
            self.canvas.current_page = vis_page
            self.sidebar.set_current_page(vis_page)
            self._show_page_indicator()
            self.state_changed.emit()
        self._save_timer.start()

    def _on_canvas_page_changed(self, page_idx: int) -> None:
        self.sidebar.set_current_page(page_idx)
        self.state_changed.emit()
        self._save_timer.start()

    def _on_wheel_zoom(self, factor: float, cursor_pos: QPointF) -> None:
        hbar = self.scroll_area.horizontalScrollBar()
        vbar = self.scroll_area.verticalScrollBar()
        pt = QPointF(cursor_pos.x() + hbar.value(), cursor_pos.y() + vbar.value())
        hit = self.canvas._hit_test_page(pt)
        self.set_zoom(self.canvas.zoom * factor, fit_mode="manual")
        if hit is not None:
            lay_old, pdf_pt = hit
            lay = self.canvas.layout_for_page(lay_old.page_idx)
            if lay is not None:
                hbar.setValue(int(lay.rect.left() + pdf_pt.x * lay.scale - cursor_pos.x()))
                vbar.setValue(int(lay.rect.top() + pdf_pt.y * lay.scale - cursor_pos.y()))

    def set_zoom(self, new_zoom: float, fit_mode: str = "manual") -> None:
        self.canvas.fit_mode = fit_mode
        if fit_mode == "manual":
            self.canvas.zoom = max(0.25, min(4.0, new_zoom))
        self.canvas.relayout()
        self.state_changed.emit()
        self._save_timer.start()

    def set_view_mode(self, mode: str) -> None:
        self.canvas.view_mode = mode
        self.canvas.relayout()
        self.canvas.scroll_to_page(self.canvas.current_page)
        self.state_changed.emit()
        self._save_timer.start()

    def set_reading_filter(self, flt: str) -> None:
        self.canvas.reading_filter = flt
        self.canvas.update()
        self.state_changed.emit()
        self._save_timer.start()

    def _on_doc_modified(self) -> None:
        self.sidebar.reload_all()
        self.sidebar.set_current_page(self.canvas.current_page)
        self.update_tab_title()
        self.state_changed.emit()

    def update_tab_title(self) -> None:
        name = os.path.basename(self.engine.path)
        prefix = "* " if self.engine.dirty else ""
        self.title_changed.emit(f"{prefix}{name}")

    # Sayfa işlemleri
    def _rotate_page(self, page_idx: int, delta: int) -> None:
        try:
            self.engine.rotate_page(page_idx, delta)
            self.canvas.invalidate_overlays()
            self.canvas.relayout()
            self._on_doc_modified()
        except Exception as exc:
            QMessageBox.warning(self, "Sayfa Hatası", f"Sayfa döndürülemedi:\n{exc}")

    def _delete_page(self, page_idx: int) -> None:
        if self.engine.page_count <= 1:
            QMessageBox.information(self, "Bilgi", "Belgedeki son sayfa silinemez.")
            return
        ans = QMessageBox.question(
            self,
            "Sayfayı Sil",
            f"Sayfa {page_idx + 1} silinecek. Devam edilsin mi?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        try:
            if not self.engine.delete_page(page_idx):
                QMessageBox.information(self, "Bilgi", "Belgedeki son sayfa silinemez.")
                return
            self.canvas.current_page = min(page_idx, self.engine.page_count - 1)
            self.canvas.invalidate_overlays()
            self.canvas.relayout()
            self._on_doc_modified()
        except Exception as exc:
            QMessageBox.warning(self, "Sayfa Hatası", f"Sayfa silinemedi:\n{exc}")

    def _duplicate_page(self, page_idx: int) -> None:
        try:
            self.engine.duplicate_page(page_idx)
            self.canvas.invalidate_overlays()
            self.canvas.relayout()
            self._on_doc_modified()
        except Exception as exc:
            QMessageBox.warning(self, "Sayfa Hatası", f"Sayfa çoğaltılamadı:\n{exc}")

    def _insert_blank_page(self, page_idx: int) -> None:
        try:
            pos = self.engine.insert_blank_page(page_idx, after=True)
            self.canvas.invalidate_overlays()
            self.canvas.relayout()
            self._on_doc_modified()
            self.go_to_page(pos)
        except Exception as exc:
            QMessageBox.warning(self, "Sayfa Hatası", f"Boş sayfa eklenemedi:\n{exc}")

    def _move_page(self, src_idx: int, dst_idx: int) -> None:
        try:
            self.engine.move_page(src_idx, dst_idx)
            self.canvas.invalidate_overlays()
            self.canvas.relayout()
            self._on_doc_modified()
            self.go_to_page(dst_idx)
        except Exception as exc:
            QMessageBox.warning(self, "Sayfa Hatası", f"Sayfa taşınamadı:\n{exc}")

    def _export_page_png(self, page_idx: int) -> None:
        default_name = f"{os.path.splitext(os.path.basename(self.engine.path))[0]}_sayfa_{page_idx + 1}.png"
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Sayfayı PNG Olarak Kaydet", default_name, "PNG Resmi (*.png)"
        )
        if not out_path:
            return
        if not out_path.lower().endswith(".png"):
            out_path += ".png"
        try:
            self.engine.export_page_image(page_idx, out_path, dpi=200)
            self.status_message.emit(f"Sayfa {page_idx + 1} PNG olarak kaydedildi.")
        except Exception as exc:
            QMessageBox.critical(self, "Dışa Aktarma Hatası", f"PNG kaydedilemedi:\n{exc}")


class MainWindow(QMainWindow):
    """Cebirci PDF ana uygulama penceresi."""

    def __init__(self, initial_files: list[str] | None = None, icon: QIcon | None = None) -> None:
        super().__init__()
        self.state_mgr = StateManager()
        self.setWindowTitle(APP_NAME)
        if icon is not None:
            self.setWindowIcon(icon)
        self.setAcceptDrops(True)

        self._tool_color: tuple[float, float, float] = (0.23, 0.51, 0.96)
        self._stroke_width: float = 2.5
        self._fill_shape: bool = False
        self._active_edit_tool: str = "select_edit"
        self._edit_bar: QWidget | None = None
        self._edit_icon_buttons: list[tuple[QAbstractButton, str, int]] = []
        self._more_menu_built: bool = False
        self.act_sidebar: QAction | None = None
        self.welcome: WelcomeWidget | None = None
        self._presentation: dict[str, Any] | None = None
        self._update_worker: UpdateCheckWorker | None = None

        self._restore_window_geometry()
        self._build_ui()
        self._apply_theme(self.state_mgr.ui_theme)
        self._bind_shortcuts()

        valid_files = [p for p in (initial_files or []) if os.path.isfile(p)]
        if valid_files:
            self.stack.setCurrentWidget(self.tabs)
            QTimer.singleShot(0, lambda fs=valid_files: [self.open_pdf(p) for p in fs])
        else:
            self._ensure_welcome()
            self._refresh_welcome()

        self._sync_toolbar_from_tab()

        if (
            os.environ.get("QT_QPA_PLATFORM") != "offscreen"
            and os.environ.get("CEBIRCI_PDF_NO_UPDATE") != "1"
        ):
            QTimer.singleShot(3000, lambda: self._start_update_check(manual=False))

    def _restore_window_geometry(self) -> None:
        geom = self.state_mgr.get_window_geometry()
        if geom:
            w = max(900, int(geom.get("w", 1240)))
            h = max(600, int(geom.get("h", 820)))
            x = int(geom.get("x", 80))
            y = int(geom.get("y", 60))
            self.resize(w, h)
            if QGuiApplication.screenAt(QPoint(x + 40, y + 40)) is not None:
                self.move(x, y)
            if geom.get("maximized"):
                self.setWindowState(Qt.WindowState.WindowMaximized)
        else:
            self.resize(1260, 840)

    def _build_ui(self) -> None:
        self._icon_buttons: list[tuple[QAbstractButton, str, int]] = []

        # Ana Üst Araç Çubuğu
        self.main_tb = QToolBar("Ana Araç Çubuğu")
        self.main_tb.setObjectName("mainToolbar")
        self.main_tb.setMovable(False)
        self.main_tb.setIconSize(QSize(18, 18))
        self.addToolBar(self.main_tb)

        def _make_btn(icon_name: str, tip: str, slot: Any, checkable: bool = False) -> QToolButton:
            btn = QToolButton()
            btn.setToolTip(tip)
            btn.setCheckable(checkable)
            btn.setAutoRaise(True)
            btn.setIconSize(QSize(18, 18))
            btn.setFixedSize(34, 32)
            btn.clicked.connect(slot)
            self._icon_buttons.append((btn, icon_name, 18))
            return btn

        def _group(*widgets: QWidget) -> QWidget:
            box = QWidget()
            box.setObjectName("toolGroup")
            hl = QHBoxLayout(box)
            hl.setContentsMargins(3, 2, 3, 2)
            hl.setSpacing(2)
            for w in widgets:
                hl.addWidget(w)
            return box

        # Sol grup: dosya + geçmiş
        self.open_btn = _make_btn("open", "PDF Aç (Ctrl+O)", self._open_file_dialog)
        self.save_btn = _make_btn("save", "Kaydet (Ctrl+S)", self._save_current)

        self.export_btn = QToolButton()
        self.export_btn.setToolTip("Dışa Aktar ve Farklı Kaydet")
        self.export_btn.setAutoRaise(True)
        self.export_btn.setIconSize(QSize(18, 18))
        self.export_btn.setFixedSize(34, 32)
        self.export_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        export_menu = QMenu(self.export_btn)
        act_exp_save_as = QAction("Farklı Kaydet... (Ctrl+Shift+S)", self)
        act_exp_save_as.triggered.connect(self._save_as)
        export_menu.addAction(act_exp_save_as)
        export_menu.addSeparator()
        act_exp_docx = QAction("Word Olarak Dışa Aktar (.docx)...", self)
        act_exp_docx.triggered.connect(self._export_docx)
        export_menu.addAction(act_exp_docx)
        act_exp_xlsx = QAction("Excel Olarak Dışa Aktar (.xlsx)...", self)
        act_exp_xlsx.triggered.connect(self._export_xlsx)
        export_menu.addAction(act_exp_xlsx)
        export_menu.addSeparator()
        act_exp_png = QAction("Geçerli Sayfayı PNG Aktar...", self)
        act_exp_png.triggered.connect(self._export_current_png)
        export_menu.addAction(act_exp_png)
        self.export_btn.setMenu(export_menu)
        self._icon_buttons.append((self.export_btn, "export", 18))

        self.print_btn = _make_btn("print", "Yazdır (Ctrl+P)", self._print_current)
        self.main_tb.addWidget(_group(self.open_btn, self.save_btn, self.export_btn, self.print_btn))

        self.undo_btn = _make_btn("undo", "Geri Al (Ctrl+Z)", self._undo)
        self.redo_btn = _make_btn("redo", "Yinele (Ctrl+Y)", self._redo)
        self.main_tb.addWidget(_group(self.undo_btn, self.redo_btn))

        spacer_l = QWidget()
        spacer_l.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.main_tb.addWidget(spacer_l)

        # Orta grup: sayfa gezinme + yakınlaştırma
        self.prev_page_btn = _make_btn("prev_page", "Önceki Sayfa", lambda: self._step_page(-1))
        self.page_input = QLineEdit("0")
        self.page_input.setObjectName("pageInput")
        self.page_input.setFixedWidth(46)
        self.page_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.page_input.setValidator(QIntValidator(1, 999999, self))
        self.page_input.returnPressed.connect(self._jump_to_input_page)

        self.page_total_lbl = QLabel("/ 0")
        self.page_total_lbl.setObjectName("mutedLabel")
        self.page_total_lbl.setContentsMargins(2, 0, 4, 0)
        self.next_page_btn = _make_btn("next_page", "Sonraki Sayfa", lambda: self._step_page(1))
        self.main_tb.addWidget(_group(self.prev_page_btn, self.page_input, self.page_total_lbl, self.next_page_btn))

        self.zoom_out_btn = _make_btn("zoom_out", "Uzaklaştır (Ctrl+-)", lambda: self._step_zoom(1.0 / 1.15))
        self.zoom_combo = QComboBox()
        self.zoom_combo.setObjectName("toolbarCombo")
        self.zoom_combo.setEditable(True)
        self.zoom_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.zoom_combo.setFixedWidth(96)
        self.zoom_combo.setToolTip("Yakınlaştırma Oranı (yüzde yazabilirsiniz)")
        if self.zoom_combo.lineEdit() is not None:
            self.zoom_combo.lineEdit().setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.zoom_combo.lineEdit().editingFinished.connect(self._on_zoom_edited)
        for pct in (50, 75, 100, 125, 150, 200, 300):
            self.zoom_combo.addItem(f"{pct}%", pct / 100.0)
        self.zoom_combo.addItem("Genişlik", "fit_width")
        self.zoom_combo.addItem("Sayfa", "fit_page")
        self.zoom_combo.setCurrentIndex(3)
        self.zoom_combo.activated.connect(self._on_zoom_combo_activated)

        self.zoom_in_btn = _make_btn("zoom_in", "Yakınlaştır (Ctrl++)", lambda: self._step_zoom(1.15))
        self.fit_w_btn = _make_btn("fit_width", "Genişliğe Sığdır (Ctrl+0)", lambda: self._set_fit("fit_width"), checkable=True)
        self.fit_p_btn = _make_btn("fit_page", "Sayfaya Sığdır", lambda: self._set_fit("fit_page"), checkable=True)
        self.main_tb.addWidget(_group(self.zoom_out_btn, self.zoom_combo, self.zoom_in_btn, self.fit_w_btn, self.fit_p_btn))

        spacer_r = QWidget()
        spacer_r.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.main_tb.addWidget(spacer_r)

        # Sağ grup: metin seç/ekran görüntüsü/el/döndür + arama + okuma/düzen + tema + düzenle + menü
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.cursor_btn = _make_btn(
            "text_select",
            "Metin Seçme Aracı — Sürükleyip metin seçin, sağ tıkla kopyalayın",
            lambda: self._set_read_mode("text_select"),
            checkable=True,
        )
        self.cursor_btn.setChecked(True)
        self.snapshot_btn = _make_btn(
            "snapshot",
            "Ekran Görüntüsü Al — Sürükleyip seçilen alanı panoya kopyala / PNG kaydet",
            lambda: self._set_read_mode("snapshot"),
            checkable=True,
        )
        self.hand_btn = _make_btn(
            "hand",
            "El (Kaydırma) Aracı",
            lambda: self._set_read_mode("hand"),
            checkable=True,
        )
        self.nav_group.addButton(self.cursor_btn)
        self.nav_group.addButton(self.snapshot_btn)
        self.nav_group.addButton(self.hand_btn)
        self.rot_btn = _make_btn("rotate", "Geçerli Sayfayı Sağa Döndür (+90°)", self._rotate_current_page)
        self.main_tb.addWidget(_group(self.cursor_btn, self.snapshot_btn, self.hand_btn, self.rot_btn))

        self.find_btn = _make_btn("search", "Belgede Ara (Ctrl+F)", self._open_find)
        self.main_tb.addWidget(self.find_btn)

        self.filter_combo = QComboBox()
        self.filter_combo.setObjectName("toolbarCombo")
        self.filter_combo.addItem("Normal", "normal")
        self.filter_combo.addItem("Sepya", "sepia")
        self.filter_combo.addItem("Gece", "dark")
        self.filter_combo.setToolTip("Okuma Filtresi")
        self.filter_combo.currentIndexChanged.connect(self._on_filter_changed)
        self.main_tb.addWidget(self.filter_combo)

        self.view_combo = QComboBox()
        self.view_combo.setObjectName("toolbarCombo")
        self.view_combo.addItem("Sürekli", "continuous")
        self.view_combo.addItem("Tek Sayfa", "single")
        self.view_combo.addItem("Çift Sayfa", "two_page")
        self.view_combo.setToolTip("Sayfa Düzeni")
        self.view_combo.currentIndexChanged.connect(self._on_view_mode_changed)
        self.main_tb.addWidget(self.view_combo)

        self.theme_btn = _make_btn("sun", "Açık / Koyu Tema Değiştir", self._toggle_ui_theme)
        self.theme_btn.setObjectName("themeBtn")
        self.main_tb.addWidget(self.theme_btn)

        # Belirgin Düzenle Düğmesi
        self.edit_toggle_btn = QToolButton()
        self.edit_toggle_btn.setObjectName("editToggleBtn")
        self.edit_toggle_btn.setText("Düzenle")
        self.edit_toggle_btn.setIconSize(QSize(18, 18))
        self.edit_toggle_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.edit_toggle_btn.setCheckable(True)
        self.edit_toggle_btn.setToolTip("Metin ve Resim Düzenleme Modunu Aç/Kapat (Ctrl+E)")
        self.edit_toggle_btn.toggled.connect(self._on_edit_mode_toggled)
        self._icon_buttons.append((self.edit_toggle_btn, "edit", 18))
        self.main_tb.addWidget(self.edit_toggle_btn)

        self.menu_btn = QToolButton()
        self.menu_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.menu_btn.setIconSize(QSize(18, 18))
        self.menu_btn.setFixedSize(34, 32)
        self.menu_btn.setToolTip("Diğer İşlemler")
        self._more_menu = QMenu(self)
        self._more_menu.aboutToShow.connect(self._prepare_more_menu)
        self.menu_btn.setMenu(self._more_menu)
        self._icon_buttons.append((self.menu_btn, "more", 18))
        self.main_tb.addWidget(self.menu_btn)

        # Merkezi Alan: Düzenle Çubuğu (tembel) + (WelcomeWidget [tembel] | TabWidget)
        central = QWidget()
        self._central_layout = QVBoxLayout(central)
        self._central_layout.setContentsMargins(0, 0, 0, 0)
        self._central_layout.setSpacing(0)

        self.stack = QStackedWidget()

        self.tabs = QTabWidget()
        self.tabs.setObjectName("docTabs")
        self.tabs.tabBar().setObjectName("docTabBar")
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.setElideMode(Qt.TextElideMode.ElideRight)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.tabCloseRequested.connect(self._close_tab)
        self.tabs.currentChanged.connect(self._on_tab_changed)

        # Sekmeler çubuğunun en sol başında sabit yan panel aç/kapa düğmesi
        self.tab_sidebar_btn = QToolButton()
        self.tab_sidebar_btn.setObjectName("tabSidebarToggleBtn")
        self.tab_sidebar_btn.setCheckable(True)
        self.tab_sidebar_btn.setAutoRaise(False)
        self.tab_sidebar_btn.setFixedSize(40, 34)
        self.tab_sidebar_btn.setIconSize(QSize(20, 20))
        self.tab_sidebar_btn.setToolTip("Kenar Çubuğunu Aç / Kapat (F9)")
        self.tab_sidebar_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tab_sidebar_btn.clicked.connect(self._toggle_sidebar)
        self._icon_buttons.append((self.tab_sidebar_btn, "sidebar", 20))
        self.tabs.setCornerWidget(self.tab_sidebar_btn, Qt.Corner.TopLeftCorner)

        self.stack.addWidget(self.tabs)
        self._central_layout.addWidget(self.stack, 1)

        self.setCentralWidget(central)
        self.statusBar().showMessage(f"{APP_NAME} v{__version__} hazır.")

    def _ensure_welcome(self) -> WelcomeWidget:
        if self.welcome is None:
            from .dialogs import WelcomeWidget

            self.welcome = WelcomeWidget(icon=self.windowIcon())
            self.welcome.open_requested.connect(self._open_file_dialog)
            self.welcome.file_selected.connect(self.open_pdf)
            self.welcome.remove_recent_requested.connect(self._remove_recent)
            self.welcome.clear_recent_requested.connect(self._clear_recent)
            self.welcome.apply_theme(colors(self.state_mgr.ui_theme))
            self.stack.insertWidget(0, self.welcome)
        return self.welcome

    def _ensure_edit_bar(self) -> QWidget:
        if self._edit_bar is None:
            self._edit_bar = self._build_edit_toolbar()
            self._edit_bar.hide()
            self._central_layout.insertWidget(0, self._edit_bar)
            self._apply_edit_bar_icons(colors(self.state_mgr.ui_theme))
        return self._edit_bar

    def _apply_edit_bar_icons(self, c: dict[str, str]) -> None:
        for btn, name, size in self._edit_icon_buttons:
            btn.setIcon(
                get_icon(
                    name,
                    color=c["icon"],
                    size=size,
                    on_color=c["icon_on"],
                    disabled_color=c["icon_disabled"],
                )
            )

    def _build_edit_toolbar(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setObjectName("editToolbar")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setFixedHeight(44)
        scroll.setMinimumWidth(0)

        bar = QWidget()
        bar.setObjectName("editToolbar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(10, 4, 10, 4)
        lay.setSpacing(4)

        self.tool_group = QButtonGroup(self)
        self.tool_group.setExclusive(True)

        tools = [
            ("select_edit", "Seç", "Yazıya tıkla düzenle • Resme/şekle tıkla taşı/boyutlandır/sil"),
            ("add_text", "Metin", "Sayfaya yeni metin kutusu ekle"),
            ("add_image", "Resim", "Sayfaya yeni resim ekle"),
            ("stamp", "İmza", "Islak imza veya Türkçe kaşe/damga yerleştir"),
            ("highlight", "Vurgula", "Fosforlu vurgu çiz"),
            ("pen", "Kalem", "Serbest çizim"),
            ("rect", "Kutu", "Dikdörtgen çiz"),
            ("ellipse", "Daire", "Elips/Daire çiz"),
            ("arrow", "Ok", "Ok çiz"),
            ("note", "Not", "Yapışkan not ekle"),
            ("whiteout", "Beyazlat", "İstenmeyen alanı kağıt rengiyle tertemiz kapat"),
            ("eraser", "Silgi", "Çizimleri, şekilleri ve vurguları sil"),
            ("redact", "Karart", "Seçili alanı kalıcı olarak karart"),
            ("crop", "Kırp", "Sayfayı seçilen alana kırp"),
        ]
        for tid, label, tip in tools:
            btn = QToolButton()
            btn.setText(label)
            btn.setProperty("tool_id", tid)
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            btn.setIconSize(QSize(15, 15))
            btn.setToolTip(tip)
            btn.setCheckable(True)
            if tid == "select_edit":
                btn.setChecked(True)
            btn.clicked.connect(lambda _c=False, t=tid: self._select_edit_tool(t))
            self.tool_group.addButton(btn)
            self._edit_icon_buttons.append((btn, tid, 15))
            lay.addWidget(btn)

        lay.addStretch()

        self.fill_shape_btn = QToolButton()
        self.fill_shape_btn.setText("Dolgu")
        self.fill_shape_btn.setToolTip("Kutu / Daire çizerken yarı saydam iç dolgu kullan")
        self.fill_shape_btn.setCheckable(True)
        self.fill_shape_btn.toggled.connect(self._on_fill_shape_toggled)
        lay.addWidget(self.fill_shape_btn)

        self.color_pick_btn = QToolButton()
        self.color_pick_btn.setText("Renk")
        self.color_pick_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.color_pick_btn.setIconSize(QSize(16, 16))
        self.color_pick_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.color_pick_btn.setToolTip("Çizim Rengini Seç")

        color_menu = QMenu(self.color_pick_btn)
        for cname, hex_c in _PRESET_COLORS:
            act = QAction(swatch_icon(hex_c, 16), cname, self)
            act.triggered.connect(lambda _c=False, hx=hex_c: self._set_tool_color(QColor(hx)))
            color_menu.addAction(act)
        color_menu.addSeparator()
        act_custom = QAction("Özel Renk...", self)
        act_custom.triggered.connect(self._pick_tool_color)
        color_menu.addAction(act_custom)
        self.color_pick_btn.setMenu(color_menu)
        self.color_pick_btn.setIcon(swatch_icon("#3b82f6", 16))
        lay.addWidget(self.color_pick_btn)

        self.width_spin = QDoubleSpinBox()
        self.width_spin.setRange(1.0, 16.0)
        self.width_spin.setDecimals(1)
        self.width_spin.setValue(2.5)
        self.width_spin.setSuffix(" pt")
        self.width_spin.setToolTip("Çizgi kalınlığı")
        self.width_spin.valueChanged.connect(self._on_stroke_width_changed)
        lay.addWidget(self.width_spin)

        scroll.setWidget(bar)
        return scroll

    def _prepare_more_menu(self) -> None:
        if not self._more_menu_built:
            self._populate_more_menu(self._more_menu)
            self._more_menu_built = True
        if self.act_sidebar is not None:
            tab = self.current_tab()
            self.act_sidebar.setEnabled(tab is not None)
            self.act_sidebar.setChecked(tab.sidebar.isVisible() if tab is not None else False)

    def _populate_more_menu(self, menu: QMenu) -> None:

        act_save_as = QAction("Farklı Kaydet... (Ctrl+Shift+S)", self)
        act_save_as.triggered.connect(self._save_as)
        menu.addAction(act_save_as)

        act_print = QAction("Yazdır... (Ctrl+P)", self)
        act_print.triggered.connect(self._print_current)
        menu.addAction(act_print)

        menu.addSeparator()

        act_merge = QAction("PDF Birleştir...", self)
        act_merge.triggered.connect(self._merge_pdf)
        menu.addAction(act_merge)

        act_split = QAction("Sayfa Ayır / Dışa Aktar...", self)
        act_split.triggered.connect(self._split_pdf)
        menu.addAction(act_split)

        act_replace = QAction("Bul ve Değiştir... (Ctrl+H)", self)
        act_replace.triggered.connect(self._open_replace)
        menu.addAction(act_replace)

        act_wm = QAction("Filigran Ekle...", self)
        act_wm.triggered.connect(self._add_watermark)
        menu.addAction(act_wm)

        act_pn = QAction("Sayfa Numarası Ekle...", self)
        act_pn.triggered.connect(self._add_page_numbers)
        menu.addAction(act_pn)

        export_sub = menu.addMenu("Dışa Aktar")
        act_docx = QAction("Word Olarak Dışa Aktar (.docx)...", self)
        act_docx.triggered.connect(self._export_docx)
        export_sub.addAction(act_docx)
        act_xlsx = QAction("Excel Olarak Dışa Aktar (.xlsx)...", self)
        act_xlsx.triggered.connect(self._export_xlsx)
        export_sub.addAction(act_xlsx)
        act_png = QAction("Geçerli Sayfayı PNG Aktar...", self)
        act_png.triggered.connect(self._export_current_png)
        export_sub.addAction(act_png)

        menu.addSeparator()

        act_props = QAction("Belge Özellikleri...", self)
        act_props.triggered.connect(self._show_properties)
        menu.addAction(act_props)

        act_pw = QAction("Parola ile Şifreli Kaydet...", self)
        act_pw.triggered.connect(self._save_with_password)
        menu.addAction(act_pw)

        menu.addSeparator()

        self.act_sidebar = QAction("Kenar Çubuğunu Göster / Gizle (F9)", self)
        self.act_sidebar.setCheckable(True)
        self.act_sidebar.triggered.connect(self._toggle_sidebar)
        menu.addAction(self.act_sidebar)

        self.act_theme = QAction("Açık / Koyu Tema Değiştir", self)
        self.act_theme.triggered.connect(self._toggle_ui_theme)
        menu.addAction(self.act_theme)

        act_pres = QAction("Sunum Modu (F5)", self)
        act_pres.triggered.connect(self._toggle_presentation)
        menu.addAction(act_pres)

        act_fs = QAction("Tam Ekran (F11)", self)
        act_fs.triggered.connect(self._toggle_fullscreen)
        menu.addAction(act_fs)

        act_help = QAction("Klavye Kısayolları (F1)", self)
        act_help.triggered.connect(self._show_shortcuts)
        menu.addAction(act_help)

        act_update = QAction("Güncellemeleri Denetle...", self)
        act_update.triggered.connect(lambda: self._start_update_check(manual=True))
        menu.addAction(act_update)

    def _show_shortcuts(self) -> None:
        from .dialogs import ShortcutsDialog

        ShortcutsDialog(self).exec()

    def _bind_shortcuts(self) -> None:
        bindings = [
            ("Ctrl+O", self._open_file_dialog),
            ("Ctrl+S", self._save_current),
            ("Ctrl+Shift+S", self._save_as),
            ("Ctrl+W", self._close_current_tab),
            ("Ctrl+Tab", lambda: self._cycle_tab(1)),
            ("Ctrl+Shift+Tab", lambda: self._cycle_tab(-1)),
            ("Ctrl+E", lambda: self.edit_toggle_btn.toggle()),
            ("Ctrl+Z", self._undo),
            ("Ctrl+Y", self._redo),
            ("Ctrl+F", self._open_find),
            ("Ctrl+H", self._open_replace),
            ("Ctrl+V", self._paste_image_from_clipboard),
            ("Ctrl+D", self._duplicate_selected_image),
            ("F3", lambda: self._step_find(1)),
            ("Shift+F3", lambda: self._step_find(-1)),
            ("Ctrl+P", self._print_current),
            ("Ctrl+0", lambda: self._set_fit("fit_width")),
            ("Ctrl+1", lambda: self._set_zoom_exact(1.0)),
            ("Ctrl++", lambda: self._step_zoom(1.15)),
            ("Ctrl+=", lambda: self._step_zoom(1.15)),
            ("Ctrl+-", lambda: self._step_zoom(1.0 / 1.15)),
            ("F5", self._toggle_presentation),
            ("F9", self._toggle_sidebar),
            ("F11", self._toggle_fullscreen),
            ("Escape", self._on_escape),
            ("F1", self._show_shortcuts),
        ]
        for seq, fn in bindings:
            sc = QShortcut(QKeySequence(seq), self)
            sc.activated.connect(fn)

    # ------------------------------------------------------------------
    # Sekme & Dosya Yönetimi
    # ------------------------------------------------------------------
    def current_tab(self) -> PdfDocumentTab | None:
        w = self.tabs.currentWidget()
        return w if isinstance(w, PdfDocumentTab) else None

    def _apply_tool_settings(self, tab: PdfDocumentTab) -> None:
        if self.snapshot_btn.isChecked():
            tab.canvas.read_mode = "snapshot"
        elif self.hand_btn.isChecked():
            tab.canvas.read_mode = "hand"
        else:
            tab.canvas.read_mode = "text_select"
        tab.canvas.tool_color = self._tool_color
        if self._edit_bar is not None:
            tab.canvas.stroke_width = float(self.width_spin.value())
            tab.canvas.fill_shape = self.fill_shape_btn.isChecked()
            checked_btn = self.tool_group.checkedButton()
            tool_id = str(checked_btn.property("tool_id")) if checked_btn else self._active_edit_tool
        else:
            tab.canvas.stroke_width = self._stroke_width
            tab.canvas.fill_shape = self._fill_shape
            tool_id = self._active_edit_tool
        tab.canvas.set_active_tool(tool_id)
        tab.canvas.set_edit_mode(self.edit_toggle_btn.isChecked())

    def open_pdf(self, path: str) -> None:
        real = os.path.realpath(path)
        if not os.path.isfile(real):
            QMessageBox.warning(self, "Dosya Bulunamadı", f"Dosya mevcut değil:\n{real}")
            return

        # Zaten açıksa o sekmeye geç
        for idx in range(self.tabs.count()):
            tab = self.tabs.widget(idx)
            if isinstance(tab, PdfDocumentTab) and tab.engine.path == real:
                self.tabs.setCurrentIndex(idx)
                return

        from .pdf_engine import PdfEngine

        pw: str | None = None
        while True:
            try:
                engine = PdfEngine(real, password=pw)
                break
            except PermissionError:
                entered, ok = QInputDialog.getText(
                    self,
                    "Parola Gerekli",
                    f"{os.path.basename(real)} parola korumalı.\nParolayı girin:",
                    QLineEdit.EchoMode.Password,
                )
                if not ok:
                    return
                pw = entered
            except Exception as exc:
                QMessageBox.critical(self, "Açma Hatası", f"PDF açılamadı:\n{exc}")
                return

        tab = PdfDocumentTab(engine, self.state_mgr)
        tab.apply_theme(colors(self.state_mgr.ui_theme))
        self._apply_tool_settings(tab)
        tab.state_changed.connect(self._sync_toolbar_from_tab)
        tab.status_message.connect(lambda m: self.statusBar().showMessage(m, 5000))

        idx = self.tabs.addTab(tab, os.path.basename(real))
        self.tabs.setTabToolTip(idx, real)
        tab.title_changed.connect(lambda t, w=tab: self._set_tab_title(w, t))
        self.tabs.setCurrentIndex(idx)
        self.stack.setCurrentWidget(self.tabs)
        self._sync_toolbar_from_tab()
        self.statusBar().showMessage(f"Açıldı: {os.path.basename(real)}", 4000)

    def _set_tab_title(self, tab: PdfDocumentTab, title: str) -> None:
        idx = self.tabs.indexOf(tab)
        if idx >= 0:
            self.tabs.setTabText(idx, title)
            self.tabs.setTabToolTip(idx, tab.engine.path)

    def _open_file_dialog(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "PDF Aç", "", "PDF Dosyaları (*.pdf)")
        for f in files:
            self.open_pdf(f)

    def _remove_recent(self, path: str) -> None:
        self.state_mgr.remove_recent_file(path)
        self._refresh_welcome()

    def _clear_recent(self) -> None:
        self.state_mgr.clear_recent_files()
        self._refresh_welcome()

    def _refresh_welcome(self) -> None:
        if self.tabs.count() == 0:
            welcome = self._ensure_welcome()
            welcome.refresh_recent(self.state_mgr.get_recent_files())
            self.stack.setCurrentWidget(welcome)
        elif self.welcome is not None:
            self.welcome.refresh_recent(self.state_mgr.get_recent_files())

    def _close_current_tab(self) -> None:
        idx = self.tabs.currentIndex()
        if idx >= 0:
            self._close_tab(idx)

    def _cycle_tab(self, delta: int) -> None:
        count = self.tabs.count()
        if count > 1:
            self.tabs.setCurrentIndex((self.tabs.currentIndex() + delta) % count)

    def _close_tab(self, idx: int) -> None:
        tab = self.tabs.widget(idx)
        if not isinstance(tab, PdfDocumentTab):
            return
        if tab.engine.dirty:
            res = QMessageBox.question(
                self,
                "Kaydedilmemiş Değişiklikler",
                f"{os.path.basename(tab.engine.path)} üzerinde kaydedilmemiş değişiklikler var.\nKaydetmek istiyor musunuz?",
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
            )
            if res == QMessageBox.StandardButton.Cancel:
                return
            if res == QMessageBox.StandardButton.Save:
                try:
                    tab.engine.save()
                except Exception as exc:
                    QMessageBox.critical(self, "Kayıt Hatası", f"Dosya kaydedilemedi:\n{exc}")
                    return
        tab._save_timer.stop()
        tab._indicator_timer.stop()
        tab.sidebar._thumb_timer.stop()
        tab.persist_state()
        tab.engine.close()
        self.tabs.removeTab(idx)
        tab.deleteLater()
        if self.tabs.count() == 0:
            if self._presentation is not None:
                self._toggle_presentation()
            self.edit_toggle_btn.setChecked(False)
            self._refresh_welcome()
        self._sync_toolbar_from_tab()

    def _on_tab_changed(self, _idx: int) -> None:
        tab = self.current_tab()
        if tab is not None:
            self._apply_tool_settings(tab)
        self._sync_toolbar_from_tab()

    def _sync_toolbar_from_tab(self) -> None:
        tab = self.current_tab()
        has_doc = tab is not None
        for w in (
            self.save_btn,
            self.export_btn,
            self.print_btn,
            self.undo_btn,
            self.redo_btn,
            self.prev_page_btn,
            self.page_input,
            self.next_page_btn,
            self.cursor_btn,
            self.snapshot_btn,
            self.hand_btn,
            self.zoom_out_btn,
            self.zoom_in_btn,
            self.zoom_combo,
            self.fit_w_btn,
            self.fit_p_btn,
            self.rot_btn,
            self.edit_toggle_btn,
            self.find_btn,
            self.filter_combo,
            self.view_combo,
        ):
            w.setEnabled(has_doc)

        self.tab_sidebar_btn.setEnabled(has_doc)
        if self.act_sidebar is not None:
            self.act_sidebar.setEnabled(has_doc)
        if not tab:
            self.tab_sidebar_btn.setChecked(False)
            self.tab_sidebar_btn.setToolTip("Kenar Çubuğunu Aç / Kapat (F9)")
            if self.act_sidebar is not None:
                self.act_sidebar.setChecked(False)
            self.page_input.setText("0")
            self.page_total_lbl.setText("/ 0")
            self.setWindowTitle(APP_NAME)
            return

        self.setWindowTitle(f"{os.path.basename(tab.engine.path)} — {APP_NAME}")
        sb_vis = tab.sidebar.isVisible()
        self.tab_sidebar_btn.setChecked(sb_vis)
        self.tab_sidebar_btn.setToolTip("Kenar Çubuğunu Gizle (F9)" if sb_vis else "Kenar Çubuğunu Göster (F9)")
        if self.act_sidebar is not None:
            self.act_sidebar.setChecked(sb_vis)
        self.save_btn.setEnabled(tab.engine.dirty)
        self.undo_btn.setEnabled(tab.engine.can_undo)
        self.redo_btn.setEnabled(tab.engine.can_redo)

        self.page_input.setText(str(tab.canvas.current_page + 1))
        self.page_total_lbl.setText(f"/ {tab.engine.page_count}")

        pct_str = f"{int(round(tab.canvas.zoom * 100))}%"
        self.zoom_combo.blockSignals(True)
        idx_z = self.zoom_combo.findText(pct_str)
        if idx_z >= 0:
            self.zoom_combo.setCurrentIndex(idx_z)
        self.zoom_combo.setEditText(pct_str)
        self.zoom_combo.blockSignals(False)

        self.fit_w_btn.setChecked(tab.canvas.fit_mode == "fit_width")
        self.fit_p_btn.setChecked(tab.canvas.fit_mode == "fit_page")
        self.hand_btn.setChecked(tab.canvas.read_mode == "hand")
        self.snapshot_btn.setChecked(tab.canvas.read_mode == "snapshot")
        self.cursor_btn.setChecked(tab.canvas.read_mode == "text_select")

        self.filter_combo.blockSignals(True)
        idx_f = self.filter_combo.findData(tab.canvas.reading_filter)
        if idx_f >= 0:
            self.filter_combo.setCurrentIndex(idx_f)
        self.filter_combo.blockSignals(False)

        self.view_combo.blockSignals(True)
        idx_v = self.view_combo.findData(tab.canvas.view_mode)
        if idx_v >= 0:
            self.view_combo.setCurrentIndex(idx_v)
        self.view_combo.blockSignals(False)

    # ------------------------------------------------------------------
    # Araç Çubuğu Eylemleri
    # ------------------------------------------------------------------
    def _toggle_sidebar(self) -> None:
        tab = self.current_tab()
        if tab:
            tab.toggle_sidebar()

    def _step_page(self, delta: int) -> None:
        tab = self.current_tab()
        if tab:
            tab.go_to_page(tab.canvas.current_page + delta)

    def _jump_to_input_page(self) -> None:
        tab = self.current_tab()
        if not tab:
            return
        try:
            p = int(self.page_input.text().strip()) - 1
            tab.go_to_page(p)
        except ValueError:
            self._sync_toolbar_from_tab()

    def _step_zoom(self, factor: float) -> None:
        tab = self.current_tab()
        if tab:
            tab.set_zoom(tab.canvas.zoom * factor, fit_mode="manual")

    def _set_zoom_exact(self, zoom: float) -> None:
        tab = self.current_tab()
        if tab:
            tab.set_zoom(zoom, fit_mode="manual")

    def _set_read_mode(self, mode: str) -> None:
        if self.edit_toggle_btn.isChecked():
            self.edit_toggle_btn.setChecked(False)
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, PdfDocumentTab):
                w.canvas.read_mode = mode
                if mode != "snapshot":
                    w.canvas._snap_rect = None
                    w.canvas._snap_page = None
                    if mode == "hand":
                        w.canvas.clear_read_selection()
                w.canvas.update()
        if mode == "snapshot":
            self.statusBar().showMessage("Ekran görüntüsü almak istediğiniz alanı fareyle seçin.", 5000)
        elif mode == "text_select":
            self.statusBar().showMessage("Metin seçme aracı etkin: sürükleyip seçin ve kopyalayın.", 4000)
        else:
            self.statusBar().clearMessage()

    def _set_hand_mode(self, enabled: bool) -> None:
        self._set_read_mode("hand" if enabled else "text_select")

    def _on_zoom_combo_activated(self, idx: int) -> None:
        data = self.zoom_combo.itemData(idx)
        if data in ("fit_width", "fit_page"):
            self._set_fit(str(data))
        elif isinstance(data, (int, float)):
            self._set_zoom_exact(float(data))

    def _on_zoom_edited(self) -> None:
        tab = self.current_tab()
        if not tab:
            return
        txt = self.zoom_combo.currentText().strip()
        m = re.search(r"(\d+)", txt)
        if not m:
            self._sync_toolbar_from_tab()
            return
        val = max(10, min(400, int(m.group(1))))
        self._set_zoom_exact(val / 100.0)

    def _set_fit(self, mode: str) -> None:
        tab = self.current_tab()
        if tab:
            tab.set_zoom(tab.canvas.zoom, fit_mode=mode)

    def _rotate_current_page(self) -> None:
        tab = self.current_tab()
        if tab:
            tab._rotate_page(tab.canvas.current_page, 90)

    def _on_edit_mode_toggled(self, checked: bool) -> None:
        if checked:
            self._ensure_edit_bar()
        if self._edit_bar is not None:
            self._edit_bar.setVisible(checked)
        tab = self.current_tab()
        if tab:
            tab.canvas.set_edit_mode(checked)
        if checked:
            self.statusBar().showMessage(
                "Düzenle Modu: Yazıya tıklayıp değiştirin veya resme tıklayıp boyutlandırın/silin.",
                6000,
            )
        else:
            self.statusBar().clearMessage()

    def _select_edit_tool(self, tool_id: str) -> None:
        self._active_edit_tool = tool_id
        if tool_id == "stamp":
            tab = self.current_tab()
            if tab is None:
                return
            from .dialogs import SignatureStampDialog

            dlg = SignatureStampDialog(self)
            if dlg.exec() == dlg.DialogCode.Accepted and dlg.result_png:
                for i in range(self.tabs.count()):
                    w = self.tabs.widget(i)
                    if isinstance(w, PdfDocumentTab):
                        w.canvas.pending_stamp = (dlg.result_png, dlg.result_aspect)
                        w.canvas.set_active_tool("stamp")
                self.statusBar().showMessage("İmza/Damgayı yerleştirmek için sayfada istediğiniz yere tıklayın.", 6000)
            else:
                self._active_edit_tool = "select_edit"
                if self._edit_bar is not None:
                    for btn in self.tool_group.buttons():
                        if str(btn.property("tool_id")) == "select_edit":
                            btn.setChecked(True)
                            break
                for i in range(self.tabs.count()):
                    w = self.tabs.widget(i)
                    if isinstance(w, PdfDocumentTab):
                        w.canvas.set_active_tool("select_edit")
            return

        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, PdfDocumentTab):
                w.canvas.set_active_tool(tool_id)

    def _on_fill_shape_toggled(self, checked: bool) -> None:
        self._fill_shape = checked
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, PdfDocumentTab):
                w.canvas.fill_shape = checked

    def _set_tool_color(self, chosen: QColor) -> None:
        if not chosen.isValid():
            return
        rgb = (chosen.redF(), chosen.greenF(), chosen.blueF())
        self._tool_color = rgb
        if self._edit_bar is not None:
            self.color_pick_btn.setIcon(swatch_icon(chosen.name(), 16))
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, PdfDocumentTab):
                w.canvas.tool_color = rgb

    def _pick_tool_color(self) -> None:
        r, g, b = [int(c * 255) for c in self._tool_color]
        chosen = QColorDialog.getColor(QColor(r, g, b), self, "Çizim Rengi")
        if chosen.isValid():
            self._set_tool_color(chosen)

    def _on_stroke_width_changed(self, val: float) -> None:
        self._stroke_width = val
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, PdfDocumentTab):
                w.canvas.stroke_width = val

    def _on_filter_changed(self) -> None:
        tab = self.current_tab()
        if tab:
            tab.set_reading_filter(str(self.filter_combo.currentData()))

    def _on_view_mode_changed(self) -> None:
        tab = self.current_tab()
        if tab:
            tab.set_view_mode(str(self.view_combo.currentData()))

    def _open_find(self) -> None:
        tab = self.current_tab()
        if tab:
            tab.show_find_bar(with_replace=False)

    def _open_replace(self) -> None:
        tab = self.current_tab()
        if tab:
            tab.show_find_bar(with_replace=True)

    def _paste_image_from_clipboard(self) -> None:
        tab = self.current_tab()
        if not tab or tab.canvas.inline_editor.isVisible():
            return
        if not self.edit_toggle_btn.isChecked():
            self.edit_toggle_btn.setChecked(True)
        tab.canvas.paste_clipboard_image()

    def _duplicate_selected_image(self) -> None:
        tab = self.current_tab()
        if not tab or not self.edit_toggle_btn.isChecked():
            return
        tab.canvas.duplicate_selected_image()

    def _add_watermark(self) -> None:
        tab = self.current_tab()
        if not tab:
            return
        from .dialogs import WatermarkDialog

        dlg = WatermarkDialog(tab.engine.page_count, self)
        if dlg.exec() != dlg.DialogCode.Accepted:
            return
        txt = dlg.text_edit.text().strip()
        if not txt:
            return
        try:
            n = tab.engine.add_watermark(
                txt,
                font_size=float(dlg.size_spin.value()),
                color_rgb=tuple(dlg.color_combo.currentData()),
                opacity=float(dlg.opacity_spin.value()) / 100.0,
                angle=float(dlg.angle_combo.currentData()),
            )
            tab.canvas.invalidate_overlays()
            tab._on_doc_modified()
            self.statusBar().showMessage(f"{n} sayfaya filigran eklendi.", 4000)
        except Exception as exc:
            QMessageBox.warning(self, "Filigran Hatası", f"Filigran eklenemedi:\n{exc}")

    def _add_page_numbers(self) -> None:
        tab = self.current_tab()
        if not tab:
            return
        from .dialogs import PageNumberDialog

        dlg = PageNumberDialog(tab.engine.page_count, self)
        if dlg.exec() != dlg.DialogCode.Accepted:
            return
        try:
            n = tab.engine.add_page_numbers(
                position=str(dlg.pos_combo.currentData()),
                fmt=str(dlg.fmt_combo.currentData()),
                start_num=int(dlg.start_spin.value()),
                font_size=float(dlg.size_spin.value()),
            )
            tab.canvas.invalidate_overlays()
            tab._on_doc_modified()
            self.statusBar().showMessage(f"{n} sayfaya sayfa numarası eklendi.", 4000)
        except Exception as exc:
            QMessageBox.warning(self, "Sayfa Numarası Hatası", f"Sayfa numarası eklenemedi:\n{exc}")

    def _step_find(self, delta: int) -> None:
        tab = self.current_tab()
        if tab:
            tab._step_search(delta)

    def _on_escape(self) -> None:
        tab = self.current_tab()
        if tab is not None:
            if tab.canvas.inline_editor.isVisible():
                tab.canvas._close_inline_editor()
                return
            if tab.find_bar.isVisible():
                tab._close_find_bar()
                return
        if self._presentation is not None:
            self._toggle_presentation()
            return
        if self.isFullScreen():
            self.showNormal()
            return
        if tab is not None and (
            tab.canvas.has_text_selection()
            or tab.canvas._snap_rect is not None
            or tab.canvas.selection_bar.isVisible()
        ):
            tab.canvas.clear_read_selection()

    def _undo(self) -> None:
        tab = self.current_tab()
        if not tab:
            return
        try:
            if tab.engine.undo():
                tab.canvas.invalidate_overlays()
                tab.canvas.relayout()
                tab._on_doc_modified()
                self.statusBar().showMessage("Son işlem geri alındı.", 3000)
        except Exception as exc:
            QMessageBox.warning(self, "Geri Al Hatası", f"İşlem geri alınamadı:\n{exc}")

    def _redo(self) -> None:
        tab = self.current_tab()
        if not tab:
            return
        try:
            if tab.engine.redo():
                tab.canvas.invalidate_overlays()
                tab.canvas.relayout()
                tab._on_doc_modified()
                self.statusBar().showMessage("İşlem yinelendi.", 3000)
        except Exception as exc:
            QMessageBox.warning(self, "Yinele Hatası", f"İşlem yinelenemedi:\n{exc}")

    def _save_current(self) -> None:
        tab = self.current_tab()
        if not tab:
            return
        try:
            tab.engine.save()
            tab.update_tab_title()
            self._sync_toolbar_from_tab()
            self.statusBar().showMessage(f"Kaydedildi: {tab.engine.path}", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "Kayıt Hatası", f"Dosya kaydedilemedi:\n{exc}")

    def _is_path_open_in_other_tab(self, target_path: str, current_tab: PdfDocumentTab) -> bool:
        real = os.path.realpath(target_path)
        for idx in range(self.tabs.count()):
            w = self.tabs.widget(idx)
            if isinstance(w, PdfDocumentTab) and w is not current_tab and w.engine.path == real:
                return True
        return False

    def _save_as(self) -> None:
        tab = self.current_tab()
        if not tab:
            return
        out_path, _ = QFileDialog.getSaveFileName(
            self, "PDF Farklı Kaydet", tab.engine.path, "PDF Dosyaları (*.pdf)"
        )
        if not out_path:
            return
        if not out_path.lower().endswith(".pdf"):
            out_path += ".pdf"
        if self._is_path_open_in_other_tab(out_path, tab):
            QMessageBox.warning(
                self,
                "Dosya Açık",
                "Hedef dosya başka bir sekmede açık. Lütfen önce o sekmeyi kapatın.",
            )
            return
        try:
            tab.engine.save(out_path)
            tab.persist_state()
            self._refresh_welcome()
            tab.update_tab_title()
            self._sync_toolbar_from_tab()
            self.statusBar().showMessage(f"Farklı kaydedildi: {out_path}", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "Kayıt Hatası", f"Dosya kaydedilemedi:\n{exc}")

    def _save_with_password(self) -> None:
        tab = self.current_tab()
        if not tab:
            return
        from .dialogs import PasswordDialog

        dlg = PasswordDialog(self)
        if dlg.exec() != dlg.DialogCode.Accepted:
            return
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Şifreli PDF Kaydet", tab.engine.path, "PDF Dosyaları (*.pdf)"
        )
        if not out_path:
            return
        if not out_path.lower().endswith(".pdf"):
            out_path += ".pdf"
        if self._is_path_open_in_other_tab(out_path, tab):
            QMessageBox.warning(
                self,
                "Dosya Açık",
                "Hedef dosya başka bir sekmede açık. Lütfen önce o sekmeyi kapatın.",
            )
            return
        try:
            tab.engine.save(out_path, password=dlg.password())
            tab.persist_state()
            self._refresh_welcome()
            tab.update_tab_title()
            self._sync_toolbar_from_tab()
            self.statusBar().showMessage("PDF AES-256 parola ile şifrelenerek kaydedildi.", 5000)
        except Exception as exc:
            QMessageBox.critical(self, "Kayıt Hatası", f"Şifreli PDF kaydedilemedi:\n{exc}")

    def _print_current(self) -> None:
        tab = self.current_tab()
        if not tab:
            return
        from .print_dialog import CustomPrintDialog

        dlg = CustomPrintDialog(
            engine=tab.engine,
            current_page=tab.canvas.current_page,
            state_mgr=self.state_mgr,
            theme_name=self.state_mgr.ui_theme,
            parent=self,
        )
        if dlg.exec() == dlg.DialogCode.Accepted and dlg.printed_ok and dlg.status_result:
            self.statusBar().showMessage(dlg.status_result, 5000)

    def _merge_pdf(self) -> None:
        tab = self.current_tab()
        if not tab:
            return
        from .dialogs import MergeDialog

        dlg = MergeDialog(tab.canvas.current_page, tab.engine.page_count, self)
        if dlg.exec() != dlg.DialogCode.Accepted or not dlg.selected_files:
            return
        pos = dlg.insert_index()
        total_added = 0
        for f in dlg.selected_files:
            pw: str | None = None
            while True:
                try:
                    added = tab.engine.merge_pdf(f, insert_at=pos + total_added, password=pw)
                    total_added += added
                    break
                except PermissionError:
                    entered, ok = QInputDialog.getText(
                        self,
                        "Parola Gerekli",
                        f"{os.path.basename(f)} parola korumalı.\nParolayı girin:",
                        QLineEdit.EchoMode.Password,
                    )
                    if not ok:
                        break
                    pw = entered
                except Exception as exc:
                    QMessageBox.warning(
                        self,
                        "Birleştirme Hatası",
                        f"{os.path.basename(f)} eklenemedi:\n{exc}",
                    )
                    break
        if total_added > 0:
            tab.canvas.invalidate_overlays()
            tab.canvas.relayout()
            tab._on_doc_modified()
            self.statusBar().showMessage(f"{total_added} sayfa birleştirildi.", 4000)

    def _split_pdf(self) -> None:
        tab = self.current_tab()
        if not tab:
            return
        from .dialogs import SplitDialog

        dlg = SplitDialog(tab.canvas.current_page, tab.engine.page_count, self)
        if dlg.exec() != dlg.DialogCode.Accepted:
            return
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Ayrılan Sayfaları Kaydet", "", "PDF Dosyaları (*.pdf)"
        )
        if not out_path:
            return
        if not out_path.lower().endswith(".pdf"):
            out_path += ".pdf"
        try:
            tab.engine.extract_pages(dlg.parsed_indices, out_path)
            self.statusBar().showMessage(f"{len(dlg.parsed_indices)} sayfa dışa aktarıldı.", 4000)
        except Exception as exc:
            QMessageBox.critical(self, "Ayırma Hatası", f"Sayfalar dışa aktarılamadı:\n{exc}")

    def _export_current_png(self) -> None:
        tab = self.current_tab()
        if tab:
            tab._export_page_png(tab.canvas.current_page)

    def _export_docx(self) -> None:
        tab = self.current_tab()
        if not tab:
            return
        from .dialogs import DocxExportDialog

        dlg = DocxExportDialog(tab.engine.page_count, tab.canvas.current_page, self)
        if dlg.exec() != dlg.DialogCode.Accepted:
            return
        default_name = f"{os.path.splitext(tab.engine.path)[0]}.docx"
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Word Olarak Dışa Aktar", default_name, "Word Belgesi (*.docx)"
        )
        if not out_path:
            return
        if not out_path.lower().endswith(".docx"):
            out_path += ".docx"
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            tab.engine.export_to_docx(
                out_path,
                mode=dlg.selected_mode,
                page_indices=dlg.selected_pages,
            )
            mode_lbl = "birebir görünümle" if dlg.selected_mode == "exact" else "akıcı düzende"
            self.statusBar().showMessage(f"Word belgesi {mode_lbl} oluşturuldu: {out_path}", 5000)
        except Exception as exc:
            QMessageBox.critical(self, "Dışa Aktarma Hatası", f"Word dışa aktarılamadı:\n{exc}")
        finally:
            QApplication.restoreOverrideCursor()

    def _export_xlsx(self) -> None:
        tab = self.current_tab()
        if not tab:
            return
        default_name = f"{os.path.splitext(tab.engine.path)[0]}.xlsx"
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Excel Olarak Dışa Aktar", default_name, "Excel Çalışma Kitabı (*.xlsx)"
        )
        if not out_path:
            return
        if not out_path.lower().endswith(".xlsx"):
            out_path += ".xlsx"
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            tab.engine.export_to_xlsx(out_path)
            self.statusBar().showMessage(f"Excel dosyası oluşturuldu: {out_path}", 5000)
        except Exception as exc:
            QMessageBox.critical(self, "Dışa Aktarma Hatası", f"Excel dışa aktarılamadı:\n{exc}")
        finally:
            QApplication.restoreOverrideCursor()

    def _show_properties(self) -> None:
        tab = self.current_tab()
        if not tab:
            return
        from .dialogs import PropertiesDialog

        dlg = PropertiesDialog(
            tab.engine.path,
            tab.engine.page_count,
            tab.engine.get_metadata(),
            self,
        )
        if dlg.exec() == dlg.DialogCode.Accepted:
            tab.engine.set_metadata(dlg.get_updated_meta())
            tab.update_tab_title()
            self._sync_toolbar_from_tab()
            self.statusBar().showMessage("Belge bilgileri güncellendi.", 3500)

    def _apply_theme(self, theme: str) -> None:
        c = colors(theme)
        app = QApplication.instance()
        if app is not None:
            app.setPalette(build_palette(theme))
        self.setStyleSheet(get_stylesheet(theme))

        for btn, name, size in getattr(self, "_icon_buttons", []):
            on_col = c["edit"] if btn is self.edit_toggle_btn else c["icon_on"]
            ico_name = ("sun" if theme == "dark" else "moon") if btn is self.theme_btn else name
            btn.setIcon(
                get_icon(
                    ico_name,
                    color=c["icon"],
                    size=size,
                    on_color=on_col,
                    disabled_color=c["icon_disabled"],
                )
            )

        self._apply_edit_bar_icons(c)

        if self.welcome is not None:
            self.welcome.apply_theme(c)
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, PdfDocumentTab):
                w.apply_theme(c)

        if sys.platform == "win32":
            try:
                import ctypes

                hwnd = int(self.winId())
                dark_val = ctypes.c_int(1 if theme == "dark" else 0)
                dwm = ctypes.windll.dwmapi
                if dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark_val), ctypes.sizeof(dark_val)) != 0:
                    dwm.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(dark_val), ctypes.sizeof(dark_val))
            except Exception:
                pass

    def _toggle_ui_theme(self) -> None:
        new_theme = "light" if self.state_mgr.ui_theme == "dark" else "dark"
        self.state_mgr.ui_theme = new_theme
        self.state_mgr.save()
        self._apply_theme(new_theme)

    def _toggle_fullscreen(self) -> None:
        if self._presentation is not None:
            self._toggle_presentation()
            return
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _toggle_presentation(self) -> None:
        tab = self.current_tab()
        if self._presentation is None:
            if not tab:
                return
            self._presentation = {
                "tab": tab,
                "view_mode": tab.canvas.view_mode,
                "fit_mode": tab.canvas.fit_mode,
                "zoom": tab.canvas.zoom,
                "sidebar": tab.sidebar.isVisible(),
                "maximized": self.isMaximized(),
            }
            tab.sidebar.hide()
            tab.find_bar.hide()
            self.main_tb.hide()
            if self._edit_bar is not None:
                self._edit_bar.hide()
            self.statusBar().hide()
            self.tabs.tabBar().hide()
            tab.set_view_mode("single")
            tab.set_zoom(tab.canvas.zoom, fit_mode="fit_page")
            self.showFullScreen()
            tab.canvas.setFocus()
        else:
            prev = self._presentation
            self._presentation = None
            if prev.get("maximized"):
                self.showMaximized()
            else:
                self.showNormal()
            self.main_tb.show()
            self.statusBar().show()
            self.tabs.tabBar().show()
            if self._edit_bar is not None:
                self._edit_bar.setVisible(self.edit_toggle_btn.isChecked())
            ptab = prev["tab"]
            if self.tabs.indexOf(ptab) >= 0:
                ptab.sidebar.setVisible(bool(prev["sidebar"]))
                ptab.set_view_mode(str(prev["view_mode"]))
                ptab.set_zoom(float(prev["zoom"]), fit_mode=str(prev["fit_mode"]))
            self._sync_toolbar_from_tab()

    # Sürükle-Bırak
    def dragEnterEvent(self, event: Any) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.toLocalFile().lower().endswith(".pdf"):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event: Any) -> None:
        for url in event.mimeData().urls():
            local = url.toLocalFile()
            if local.lower().endswith(".pdf") and os.path.isfile(local):
                self.open_pdf(local)
                event.acceptProposedAction()

    def closeEvent(self, event: Any) -> None:
        for idx in range(self.tabs.count()):
            tab = self.tabs.widget(idx)
            if isinstance(tab, PdfDocumentTab):
                if tab.engine.dirty:
                    self.tabs.setCurrentIndex(idx)
                    res = QMessageBox.question(
                        self,
                        "Kaydedilmemiş Değişiklikler",
                        f"{os.path.basename(tab.engine.path)} kaydedilmedi.\nÇıkmadan önce kaydedilsin mi?",
                        QMessageBox.StandardButton.Save
                        | QMessageBox.StandardButton.Discard
                        | QMessageBox.StandardButton.Cancel,
                    )
                    if res == QMessageBox.StandardButton.Cancel:
                        event.ignore()
                        return
                    if res == QMessageBox.StandardButton.Save:
                        try:
                            tab.engine.save()
                        except Exception as exc:
                            QMessageBox.critical(self, "Kayıt Hatası", f"Dosya kaydedilemedi:\n{exc}")
                            event.ignore()
                            return
                tab.persist_state()
                tab.engine.close()

        g = self.geometry()
        self.state_mgr.set_window_geometry(
            g.x(), g.y(), g.width(), g.height(), self.isMaximized()
        )
        self.state_mgr.save()
        if self._update_worker is not None:
            try:
                if self._update_worker.isRunning():
                    self._update_worker.setParent(None)
                    self._update_worker.quit()
                    self._update_worker.wait(300)
            except RuntimeError:
                pass
            self._update_worker = None
        event.accept()

    def _start_update_check(self, manual: bool = False) -> None:
        from .updater import UpdateCheckWorker, is_windows_store_app

        if is_windows_store_app():
            if manual:
                QMessageBox.information(
                    self,
                    "Microsoft Store Sürümü",
                    f"Cebirci PDF (v{__version__}) Microsoft Store sürümüdür.\n\n"
                    "Güncellemeler Microsoft Store tarafından otomatik olarak yönetilir.",
                )
            return

        if self._update_worker is not None:
            try:
                if self._update_worker.isRunning():
                    return
            except RuntimeError:
                self._update_worker = None

        worker = UpdateCheckWorker(self)
        self._update_worker = worker
        worker.update_available.connect(self._on_update_available)
        if manual:
            worker.up_to_date.connect(
                lambda v: QMessageBox.information(
                    self,
                    "Güncel Sürüm",
                    f"Cebirci PDF güncel (v{v}).",
                )
            )
            worker.check_failed.connect(
                lambda err: QMessageBox.warning(
                    self,
                    "Güncelleme Kontrolü",
                    f"Güncellemeler denetlenemedi:\n{err}",
                )
            )

        def _cleanup(w: UpdateCheckWorker = worker) -> None:
            if self._update_worker is w:
                self._update_worker = None
            w.deleteLater()

        worker.finished.connect(_cleanup)
        worker.start()

    def _on_update_available(self, info: dict[str, Any]) -> None:
        from .updater import RELEASES_LATEST_URL

        new_ver = str(info.get("version") or "").strip()
        msg = str(info.get("message") or "").strip()
        if sys.platform == "win32":
            dl_url = str(info.get("downloadWindows") or info.get("releasePage") or RELEASES_LATEST_URL)
        else:
            dl_url = str(info.get("releasePage") or info.get("downloadLinux") or RELEASES_LATEST_URL)

        body = f"Cebirci PDF v{new_ver} yayımlandı (mevcut: v{__version__})."
        if msg:
            body += f"\n\nYenilikler:\n{msg}"
        body += "\n\nİndirme sayfasını açmak ister misiniz?"

        res = QMessageBox.question(
            self,
            "Yeni Güncelleme Mevcut",
            body,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if res == QMessageBox.StandardButton.Yes:
            QDesktopServices.openUrl(QUrl(dl_url))
