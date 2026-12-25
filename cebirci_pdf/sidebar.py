"""Sol kenar çubuğu: Sayfa küçük resimleri (sürükle-bırak sıralama), İçindekiler ve Yer İmleri."""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTabWidget,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .icons import get_icon
from .pdf_engine import PdfEngine

THUMB_W = 132
PIX_ROLE = Qt.ItemDataRole.UserRole + 1
SIZE_ROLE = Qt.ItemDataRole.UserRole + 2


class ThumbnailDelegate(QStyledItemDelegate):
    """Sayfa küçük resimlerini ortalayan, seçili sayfayı çerçeveleyen özel delegate."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._accent = QColor("#4c8dff")
        self._text = QColor("#e6e9ef")
        self._muted = QColor("#8b94a5")
        self._hover = QColor(230, 233, 239, 18)

    def set_colors(self, accent: QColor, text: QColor, muted: QColor, hover: QColor) -> None:
        self._accent = accent
        self._text = text
        self._muted = muted
        self._hover = hover

    def sizeHint(self, option: QStyleOptionViewItem, index: Any) -> QSize:
        sz = index.data(SIZE_ROLE)
        h = sz.height() if isinstance(sz, QSize) else 176
        w = max(option.rect.width(), 180)
        return QSize(w, h + 40)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: Any) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        rect = QRectF(option.rect)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)

        if hovered and not selected:
            path = QPainterPath()
            path.addRoundedRect(rect.adjusted(6, 2, -6, -2), 8, 8)
            painter.fillPath(path, self._hover)

        sz = index.data(SIZE_ROLE)
        pw = float(sz.width()) if isinstance(sz, QSize) else float(THUMB_W)
        ph = float(sz.height()) if isinstance(sz, QSize) else 176.0

        px = rect.left() + (rect.width() - pw) / 2.0
        py = rect.top() + 8.0
        page_rect = QRectF(px, py, pw, ph)

        # Sayfa gölgesi
        painter.fillRect(page_rect.translated(0, 2), QColor(0, 0, 0, 50))

        pix = index.data(PIX_ROLE)
        if isinstance(pix, QPixmap) and not pix.isNull():
            painter.drawPixmap(page_rect.topLeft(), pix)
        else:
            painter.fillRect(page_rect, QColor("#d1d5db"))

        if selected:
            painter.setPen(QPen(self._accent, 2.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(page_rect.adjusted(-3, -3, 3, 3), 4, 4)

        # Sayfa numarası
        label = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        fm = painter.fontMetrics()
        tw = fm.horizontalAdvance(label)
        num_y = page_rect.bottom() + 6.0
        num_h = 20.0
        if selected:
            pill_w = max(28.0, tw + 16.0)
            pill_rect = QRectF(
                rect.center().x() - pill_w / 2.0,
                num_y,
                pill_w,
                num_h,
            )
            pill_path = QPainterPath()
            pill_path.addRoundedRect(pill_rect, 10, 10)
            painter.fillPath(pill_path, self._accent)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, label)
        else:
            txt_rect = QRectF(rect.left(), num_y, rect.width(), num_h)
            painter.setPen(self._muted)
            painter.drawText(txt_rect, Qt.AlignmentFlag.AlignCenter, label)

        painter.restore()


class ThumbnailListWidget(QListWidget):
    """Sürükle-bırak ile sayfa sırası değiştirmeyi destekleyen küçük resim listesi."""

    page_moved = pyqtSignal(int, int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("thumbList")
        self.delegate = ThumbnailDelegate(self)
        self.setItemDelegate(self.delegate)
        self.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setMovement(QListWidget.Movement.Snap)
        self.setSpacing(2)
        self.setUniformItemSizes(False)
        self.setMouseTracking(True)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

    def dropEvent(self, event: Any) -> None:
        src_row = self.currentRow()
        super().dropEvent(event)
        dst_row = self.currentRow()
        if src_row >= 0 and dst_row >= 0 and src_row != dst_row:
            self.page_moved.emit(src_row, dst_row)


class PdfSidebar(QWidget):
    """Katlanabilir sol kenar çubuğu."""

    page_selected = pyqtSignal(int)
    rotate_page_requested = pyqtSignal(int, int)
    delete_page_requested = pyqtSignal(int)
    duplicate_page_requested = pyqtSignal(int)
    insert_blank_requested = pyqtSignal(int)
    export_page_image_requested = pyqtSignal(int)
    move_page_requested = pyqtSignal(int, int)
    bookmarks_changed = pyqtSignal(list)
    toggle_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("pdfSidebar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumWidth(230)
        self.setMaximumWidth(380)

        self._engine: PdfEngine | None = None
        self._bookmarks: list[dict[str, Any]] = []
        self._rendered_thumbs: set[int] = set()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("sidebarTabs")
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setObjectName("sidebarTabBar")
        self.tabs.tabBar().setExpanding(True)

        self.toggle_btn = QToolButton()
        self.toggle_btn.setObjectName("sidebarToggleBtn")
        self.toggle_btn.setAutoRaise(True)
        self.toggle_btn.setFixedSize(28, 28)
        self.toggle_btn.setIconSize(QSize(16, 16))
        self.toggle_btn.setToolTip("Kenar Çubuğunu Gizle (F9)")
        self.toggle_btn.clicked.connect(self.toggle_requested.emit)
        self.tabs.setCornerWidget(self.toggle_btn, Qt.Corner.TopRightCorner)

        lay.addWidget(self.tabs)

        # 1. Sayfalar sekmesi
        self.thumb_list = ThumbnailListWidget()
        self.thumb_list.currentRowChanged.connect(self._on_thumb_row_changed)
        self.thumb_list.page_moved.connect(self.move_page_requested.emit)
        self.thumb_list.customContextMenuRequested.connect(self._open_thumb_menu)
        self.thumb_list.verticalScrollBar().valueChanged.connect(self._lazy_load_visible_thumbs)
        self.tabs.addTab(self.thumb_list, "Sayfalar")

        # 2. İçindekiler sekmesi
        self.toc_tree = QTreeWidget()
        self.toc_tree.setHeaderHidden(True)
        self.toc_tree.itemClicked.connect(self._on_toc_clicked)
        self.tabs.addTab(self.toc_tree, "İçindekiler")

        # 3. Yer İmleri sekmesi
        bm_page = QWidget()
        bm_lay = QVBoxLayout(bm_page)
        bm_lay.setContentsMargins(8, 8, 8, 8)
        bm_lay.setSpacing(6)
        bm_btns = QHBoxLayout()
        bm_btns.setSpacing(6)
        self.add_bm_btn = QPushButton("Ekle")
        self.add_bm_btn.setToolTip("Geçerli sayfayı yer imlerine ekle")
        self.del_bm_btn = QPushButton("Sil")
        self.del_bm_btn.setToolTip("Seçili yer imini kaldır")
        bm_btns.addWidget(self.add_bm_btn, 1)
        bm_btns.addWidget(self.del_bm_btn)
        bm_lay.addLayout(bm_btns)

        self.bm_list = QListWidget()
        self.bm_list.itemClicked.connect(self._on_bm_clicked)
        bm_lay.addWidget(self.bm_list)
        self.tabs.addTab(bm_page, "Yer İmleri")

        self._current_page = 0
        self.add_bm_btn.clicked.connect(self._add_current_bookmark)
        self.del_bm_btn.clicked.connect(self._remove_selected_bookmark)

        self._thumb_timer = QTimer(self)
        self._thumb_timer.setInterval(40)
        self._thumb_timer.setSingleShot(True)
        self._thumb_timer.timeout.connect(self._lazy_load_visible_thumbs)

    def apply_theme(self, c: dict[str, str]) -> None:
        hover = QColor(c["text"])
        hover.setAlpha(18)
        self.thumb_list.delegate.set_colors(
            accent=QColor(c["accent"]),
            text=QColor(c["text"]),
            muted=QColor(c["text_muted"]),
            hover=hover,
        )
        self.add_bm_btn.setIcon(get_icon("plus", c["icon"], 16))
        self.del_bm_btn.setIcon(get_icon("trash", c["icon"], 16))
        self.toggle_btn.setIcon(get_icon("close", c["danger"], 16))
        self.thumb_list.viewport().update()

    def bind_engine(self, engine: PdfEngine | None, bookmarks: list[dict[str, Any]] | None = None) -> None:
        self._engine = engine
        self._bookmarks = list(bookmarks or [])
        self.reload_all()

    def reload_all(self) -> None:
        self._rendered_thumbs.clear()
        self.thumb_list.blockSignals(True)
        self.thumb_list.clear()
        self.toc_tree.clear()

        if self._engine is None:
            self.thumb_list.blockSignals(False)
            self._refresh_bookmarks_ui()
            return

        for idx in range(self._engine.page_count):
            pw, ph = self._engine.page_size(idx)
            sz = QSize(THUMB_W, max(40, int(THUMB_W * ph / max(pw, 1.0))))
            item = QListWidgetItem(str(idx + 1))
            item.setData(SIZE_ROLE, sz)
            item.setSizeHint(QSize(180, sz.height() + 40))
            self.thumb_list.addItem(item)

        self.thumb_list.blockSignals(False)
        self._load_toc()
        self._refresh_bookmarks_ui()
        self._thumb_timer.start()

    def _lazy_load_visible_thumbs(self) -> None:
        if self._engine is None:
            return
        count = self.thumb_list.count()
        if count == 0:
            return
        vp_rect = self.thumb_list.viewport().rect()
        top_item = self.thumb_list.itemAt(vp_rect.topLeft())
        bot_item = self.thumb_list.itemAt(vp_rect.bottomLeft())
        start = self.thumb_list.row(top_item) if top_item else 0
        end = self.thumb_list.row(bot_item) if bot_item else min(count - 1, start + 12)
        start = max(0, start - 3)
        end = min(count - 1, end + 4)

        dpr = max(1.0, self.devicePixelRatioF())
        for idx in range(start, end + 1):
            if idx in self._rendered_thumbs:
                continue
            try:
                qimg = self._engine.render_thumbnail(idx, int(round(THUMB_W * dpr)))
                pix = QPixmap.fromImage(qimg)
                pix.setDevicePixelRatio(dpr)
                item = self.thumb_list.item(idx)
                if item is not None:
                    logical_sz = pix.deviceIndependentSize().toSize()
                    item.setData(PIX_ROLE, pix)
                    item.setData(SIZE_ROLE, logical_sz)
                    item.setSizeHint(QSize(180, logical_sz.height() + 40))
                self._rendered_thumbs.add(idx)
            except Exception:
                pass

    def set_current_page(self, page_idx: int) -> None:
        self._current_page = page_idx
        if 0 <= page_idx < self.thumb_list.count():
            self.thumb_list.blockSignals(True)
            self.thumb_list.setCurrentRow(page_idx)
            item = self.thumb_list.item(page_idx)
            if item is not None:
                self.thumb_list.scrollToItem(item)
            self.thumb_list.blockSignals(False)
            self._thumb_timer.start()

    def _on_thumb_row_changed(self, row: int) -> None:
        if row >= 0:
            self._current_page = row
            self.page_selected.emit(row)

    def _open_thumb_menu(self, pos: Any) -> None:
        item = self.thumb_list.itemAt(pos)
        if item is None:
            return
        idx = self.thumb_list.row(item)
        menu = QMenu(self)

        act_rot_r = QAction("Sağa Döndür (+90°)", self)
        act_rot_r.triggered.connect(lambda: self.rotate_page_requested.emit(idx, 90))
        menu.addAction(act_rot_r)

        act_rot_l = QAction("Sola Döndür (-90°)", self)
        act_rot_l.triggered.connect(lambda: self.rotate_page_requested.emit(idx, -90))
        menu.addAction(act_rot_l)

        menu.addSeparator()

        act_dup = QAction("Sayfayı Çoğalt", self)
        act_dup.triggered.connect(lambda: self.duplicate_page_requested.emit(idx))
        menu.addAction(act_dup)

        act_blank = QAction("Sonrasına Boş Sayfa Ekle", self)
        act_blank.triggered.connect(lambda: self.insert_blank_requested.emit(idx))
        menu.addAction(act_blank)

        act_png = QAction("Sayfayı PNG Olarak Kaydet...", self)
        act_png.triggered.connect(lambda: self.export_page_image_requested.emit(idx))
        menu.addAction(act_png)

        menu.addSeparator()

        act_del = QAction("Sayfayı Sil", self)
        act_del.setEnabled(self._engine is not None and self._engine.page_count > 1)
        act_del.triggered.connect(lambda: self.delete_page_requested.emit(idx))
        menu.addAction(act_del)

        menu.exec(self.thumb_list.mapToGlobal(pos))

    def _load_toc(self) -> None:
        if self._engine is None:
            return
        toc = self._engine.get_toc()
        if not toc:
            empty = QTreeWidgetItem(["İçindekiler tablosu yok"])
            empty.setDisabled(True)
            self.toc_tree.addTopLevelItem(empty)
            return

        stack: list[tuple[int, QTreeWidgetItem]] = []
        for entry in toc:
            level, title, page_num = int(entry[0]), str(entry[1]), int(entry[2])
            node = QTreeWidgetItem([f"{title}  (s.{page_num})"])
            node.setData(0, Qt.ItemDataRole.UserRole, max(0, page_num - 1))

            while stack and stack[-1][0] >= level:
                stack.pop()
            if stack:
                stack[-1][1].addChild(node)
            else:
                self.toc_tree.addTopLevelItem(node)
            stack.append((level, node))
        self.toc_tree.expandToDepth(0)

    def _on_toc_clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        p = item.data(0, Qt.ItemDataRole.UserRole)
        if p is not None:
            self.page_selected.emit(int(p))

    def _refresh_bookmarks_ui(self) -> None:
        self.bm_list.clear()
        for bm in self._bookmarks:
            p = int(bm.get("page", 0))
            label = str(bm.get("label", f"Sayfa {p + 1}"))
            item = QListWidgetItem(f"★  {label}  (Sayfa {p + 1})")
            item.setData(Qt.ItemDataRole.UserRole, p)
            self.bm_list.addItem(item)

    def _add_current_bookmark(self) -> None:
        if self._engine is None:
            return
        default_lbl = f"Sayfa {self._current_page + 1}"
        text, ok = QInputDialog.getText(
            self, "Yer İmi Ekle", "Yer imi adı:", text=default_lbl
        )
        if not ok or not text.strip():
            return
        self._bookmarks.append({"page": self._current_page, "label": text.strip()})
        self._refresh_bookmarks_ui()
        self.bookmarks_changed.emit(list(self._bookmarks))

    def _remove_selected_bookmark(self) -> None:
        row = self.bm_list.currentRow()
        if 0 <= row < len(self._bookmarks):
            self._bookmarks.pop(row)
            self._refresh_bookmarks_ui()
            self.bookmarks_changed.emit(list(self._bookmarks))

    def _on_bm_clicked(self, item: QListWidgetItem) -> None:
        p = item.data(Qt.ItemDataRole.UserRole)
        if p is not None:
            self.page_selected.emit(int(p))
