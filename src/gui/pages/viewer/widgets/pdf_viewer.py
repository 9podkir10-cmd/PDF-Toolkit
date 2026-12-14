import os, sys

from PySide6.QtCore import Qt, Signal, QRectF, QPointF, QElapsedTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut, QPainter, QPixmap, QPen, QBrush, QColor
from PySide6.QtWidgets import (
    QWidget, QLabel, QPushButton, QSpinBox, QButtonGroup, QHBoxLayout, QVBoxLayout,
    QGraphicsView, QGraphicsScene, QGraphicsPixmapItem, QGraphicsRectItem, QApplication
)

from backend.pdf_viewer.pdf_service import PDFViewerService
from backend.constants import RENDER_DPI

def resource_path(relative_path):
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    else:
        base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
        return os.path.join(base_path, relative_path)

ICONS_DIR = resource_path("assets/icons")
ICON_LEFT = os.path.join(ICONS_DIR, "arrows", "left_arrow.svg")
ICON_RIGHT = os.path.join(ICONS_DIR, "arrows", "right_arrow.svg")
ICON_MINUS = os.path.join(ICONS_DIR, "pdf_viewer", "minus.svg")
ICON_PLUS = os.path.join(ICONS_DIR, "pdf_viewer", "plus.svg")
ICON_FIT = os.path.join(ICONS_DIR, "pdf_viewer", "page_fit.svg")
ICON_FIT_WIDTH = os.path.join(ICONS_DIR, "pdf_viewer", "fit_width.svg")
ICON_HAND = os.path.join(ICONS_DIR, "pdf_viewer", "hand.svg")
ICON_CURSOR = os.path.join(ICONS_DIR, "pdf_viewer", "cursor.svg")

class BasePDFGraphicsView(QGraphicsView):
    page_changed = Signal(int, int) 
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        
        self.service = PDFViewerService()
        self.dpi = RENDER_DPI
        self.current_page_num = 0
        
        self.pixmap_item = QGraphicsPixmapItem()
        self.scene.addItem(self.pixmap_item)
        
        self._words = []
        self._all_chars = []
        self._char_items = {}
        
        self._selection_start = None
        self._selection_end = None
        self._is_selecting = False
        
        self._double_click_timer = QElapsedTimer()

        self.set_mode("hand")
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setAlignment(Qt.AlignCenter)
        
        self.copy_shortcut = QShortcut(QKeySequence.Copy, self)
        self.copy_shortcut.activated.connect(self._copy_selection_to_clipboard)

    def load_pdf(self, pdf_path: str, page_num: int = 0):
        if not pdf_path: 
            return
        try:
            current_transform = self.transform()
            self.service.open_document(pdf_path)
            self.current_page_num = page_num
            
            img_data = self.service.render_page(page_num, self.dpi)
            pixmap = QPixmap()
            pixmap.loadFromData(img_data)
            
            for item in self.scene.items():
                if isinstance(item, QGraphicsRectItem):
                    self.scene.removeItem(item)
                elif item != self.pixmap_item:
                    self.scene.removeItem(item)
                    
            self.pixmap_item.setPixmap(pixmap)
            self.scene.setSceneRect(QRectF(0, 0, pixmap.width(), pixmap.height()))
            
            if self.pixmap_item.scene() is None:
                self.scene.addItem(self.pixmap_item)

            self._clear_selection()
            self._is_selecting = False
            
            self._words = self.service.extract_text(page_num, self.dpi)
            self._all_chars = []
            self._char_items = {}
            idx = 0
            for word in self._words:
                for char in word.chars:
                    rect = QGraphicsRectItem(char.bbox.x0, char.bbox.y0, char.bbox.width, char.bbox.height)
                    rect.setPen(QPen(Qt.transparent, 1))
                    rect.setBrush(QBrush(Qt.transparent))
                    rect.setZValue(1)
                    self.scene.addItem(rect)
                    self._all_chars.append((char, rect, word))
                    self._char_items[rect] = idx
                    idx += 1            
                    
            if not current_transform.isIdentity():
                self.setTransform(current_transform)
            else:
                self.fitInView(self.scene.sceneRect(), Qt.KeepAspectRatio)
                
            total = self.service.get_page_count()
            self.page_changed.emit(page_num + 1, total) 
            
        except Exception as e:
            print(f"Error loading PDF: {e}")
            import traceback
            traceback.print_exc()

    def _get_char_index_at(self, pos: QPointF) -> int | None: # поменять на строку/слово
        items = self.scene.items(pos)
        for item in items:
            if item in self._char_items:
                return self._char_items[item]
        return None

    def _update_highlight(self):
        if self._selection_start is None or self._selection_end is None:
            return

        start = min(self._selection_start, self._selection_end)
        end = max(self._selection_start, self._selection_end)

        highlight_color = QColor(0, 120, 215, 100)
        highlight_pen = QPen(highlight_color, 1)

        for i, (_, rect, _) in enumerate(self._all_chars):
            if start <= i <= end:
                rect.setBrush(QBrush(highlight_color))
                rect.setPen(highlight_pen)
            else:
                rect.setBrush(QBrush(Qt.transparent))
                rect.setPen(QPen(Qt.transparent, 1))

    def _clear_selection(self):
        self._selection_start = None
        self._selection_end = None
        for _, rect, _ in self._all_chars:
            rect.setBrush(QBrush(Qt.transparent))
            rect.setPen(QPen(Qt.transparent, 1))

    def get_selected_text(self) -> str:
        if self._selection_start is None or self._selection_end is None:
            return ""

        start = min(self._selection_start, self._selection_end)
        end = max(self._selection_start, self._selection_end)

        selected_text = ""
        prev_word = None

        for i in range(start, end + 1):
            char, _, word = self._all_chars[i]
            if prev_word and word != prev_word:
                selected_text += " "
            selected_text += char.char
            prev_word = word

        return selected_text.strip()

    def _copy_selection_to_clipboard(self):
        selected_text = self.get_selected_text()
        if selected_text:
            QApplication.clipboard().setText(selected_text)

    def current_page(self):
        return self.current_page_num
    
    def get_total_pages(self) -> int:
        return self.service.get_page_count()

    def go_to_page(self, page_num: int):
        if 0 <= page_num < self.get_total_pages():
            self.load_pdf(self.service.doc.name, page_num)

    def close_document(self):
        self.service.close_document()

    def highlight_page_search_results(self, results: list, current_index: int):
        self.clear_search_highlights()
        if not results: return

        current_path = self.service.doc.name if self.service and self.service.doc else ""
        scale = self.dpi / 72.0
        
        for i, res in enumerate(results):
            if res.file_path != current_path: continue
            if res.page_num != self.current_page_num: continue
                
            x0, y0, x1, y1 = res.bbox
        
            rect = QGraphicsRectItem(x0 * scale, y0 * scale, (x1-x0)*scale, (y1-y0)*scale)
            
            if i == current_index: 
                rect.setBrush(QBrush(QColor(255, 165, 0, 150))) # Оранжевый для текущего
            else: 
                rect.setBrush(QBrush(QColor(255, 255, 0, 100))) # Желтый для остальных
                            
            rect.setPen(QPen(Qt.transparent))
            rect.setZValue(10)
            self.scene.addItem(rect)

    def clear_search_highlights(self):
        for item in self.scene.items():
            if isinstance(item, QGraphicsRectItem) and item.zValue() == 10:
                self.scene.removeItem(item)

    def _zoom_limit(self, factor: float):
        current_scale = self.transform().m11()
        MIN_ZOOM = 0.1
        MAX_ZOOM = 10.0
        if factor > 1.0 and (current_scale * factor) > MAX_ZOOM:
            return
        if factor < 1.0 and (current_scale * factor) < MIN_ZOOM:
            return
        self.scale(factor, factor)

    def zoom_in(self):
        self._zoom_limit(1.25)

    def zoom_out(self):
        self._zoom_limit(0.8)

    def wheelEvent(self, event):
        if not event.modifiers() & Qt.ControlModifier:
            super().wheelEvent(event)
            return
        factor = 1.25 if event.angleDelta().y() > 0 else 0.8
        self._zoom_limit(factor)     
        event.accept()

    def set_tool(self, tool):
        if hasattr(self, 'current_tool') and self.current_tool:
            self.current_tool.deactivate()
        self.current_tool = tool
        self.current_tool.activate()

    def mouseDoubleClickEvent(self, event):
        if self.current_tool and self.current_tool.mouse_press(event):
            return

        if self.mode == "select" and event.button() == Qt.LeftButton:
            pos = self.mapToScene(event.pos())
            idx = self._get_char_index_at(pos)

            if idx is not None:
                self._double_click_timer.restart()
                self._select_word(idx)
            else:
                self._double_click_timer.invalidate()
                self._clear_selection()
                self._is_selecting = False

            event.accept()
            return

        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if self.current_tool and self.current_tool.mouse_press(event):
            return

        if self.mode == "select" and event.button() == Qt.LeftButton:
            pos = self.mapToScene(event.pos())
            idx = self._get_char_index_at(pos)

            if idx is not None:
                if (
                    self._double_click_timer.isValid()
                    and self._double_click_timer.elapsed() < QApplication.doubleClickInterval()
                ):
                    self._double_click_timer.invalidate()
                    self._select_line(idx)
                else:
                    self._double_click_timer.invalidate()
                    self._selection_start = idx
                    self._selection_end = idx
                    self._is_selecting = True
                    self._update_highlight()
            else:
                self._double_click_timer.invalidate()
                self._clear_selection()
                self._is_selecting = False

            event.accept()
            return

        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self.current_tool and self.current_tool.mouse_press(event):
            return

        if self.mode == "select" and event.button() == Qt.LeftButton:
            pos = self.mapToScene(event.pos())
            idx = self._get_char_index_at(pos)

            if idx is not None:
                self._double_click_timer.restart()
                self._select_word(idx)
            else:
                self._double_click_timer.invalidate()
                self._clear_selection()
                self._is_selecting = False

            event.accept()
            return

        super().mouseDoubleClickEvent(event)

    def _select_word(self, idx: int):
        word = self._all_chars[idx][2]
        start_idx = next(i for i, c in enumerate(self._all_chars) if c[0] == word.chars[0])
        end_idx = next(i for i, c in enumerate(self._all_chars) if c[0] == word.chars[-1])
        self._selection_start = start_idx
        self._selection_end = end_idx
        self._is_selecting = False
        self._update_highlight()

    def _select_line(self, idx: int):
        word = self._all_chars[idx][2]
        line_chars = [i for i, c in enumerate(self._all_chars) if c[2].line_id == word.line_id]
        self._selection_start = min(line_chars)
        self._selection_end = max(line_chars)
        self._is_selecting = False
        self._update_highlight()

    def mouseMoveEvent(self, event):
        if self.current_tool and self.current_tool.mouse_move(event):
            return

        if self.mode == "select":
            pos = self.mapToScene(event.pos())
            idx = self._get_char_index_at(pos)

            if idx is not None:
                self.viewport().setCursor(Qt.IBeamCursor)
            else:
                self.viewport().setCursor(Qt.ArrowCursor)

            if self._is_selecting and self._selection_start is not None:
                if idx is not None and idx != self._selection_end:
                    self._selection_end = idx
                    self._update_highlight()

            event.accept()
            return

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.current_tool and self.current_tool.mouse_release(event):
            return

        if self.mode == "select" and event.button() == Qt.LeftButton:
            self._is_selecting = False
            event.accept()
            return

        super().mouseReleaseEvent(event)

    def leaveEvent(self, event):
        self.viewport().unsetCursor()
        super().leaveEvent(event)

    def set_mode(self, mode: str):
        self.mode = mode
        if mode == "hand":
            self.setDragMode(QGraphicsView.ScrollHandDrag)
            self.viewport().unsetCursor()
            self._clear_selection()
            self._is_selecting = False
        else:
            self.setDragMode(QGraphicsView.NoDrag)
            self.viewport().setCursor(Qt.ArrowCursor)


class BasePDFViewer(QWidget):
    toolbar_mode_changed = Signal(int)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.view = BasePDFGraphicsView(self)

        self._build_ui()
        self._connect_signals()
        self.setup_shortcuts()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        def _btn(icon_path, tooltip="", checkable=False):
            btn = QPushButton()
            btn.setIcon(QIcon(icon_path))
            btn.setFixedSize(28, 28)
            if tooltip: btn.setToolTip(tooltip)
            if checkable: btn.setCheckable(True)
            return btn

        self.top_toolbar = QWidget()
        self.top_toolbar.setObjectName("pdfTopToolbar")
        toolbar_layout = QHBoxLayout(self.top_toolbar)
        toolbar_layout.setContentsMargins(15, 5, 15, 5)
        toolbar_layout.setSpacing(8)

        self.btn_prev_page = _btn(ICON_LEFT, "Go Back (LeftArrow)")
        self.page_spin = QSpinBox()
        self.page_spin.setButtonSymbols(QSpinBox.NoButtons)
        self.page_spin.setFixedWidth(40)
        self.page_spin.setAlignment(Qt.AlignCenter)
        self.lbl_total_pages = QLabel("/ 0")
        self.lbl_total_pages.setAlignment(Qt.AlignCenter)
        self.lbl_total_pages.setFixedWidth(30)
        self.btn_next_page = _btn(ICON_RIGHT, "Go Forward (RightArrow)")

        toolbar_layout.addWidget(self.btn_prev_page)
        toolbar_layout.addWidget(self.page_spin)
        toolbar_layout.addWidget(self.lbl_total_pages)
        toolbar_layout.addWidget(self.btn_next_page)
        toolbar_layout.addStretch(1)

        self.btn_zoom_out = _btn(ICON_MINUS, "Zoom Out")
        self.btn_zoom_in = _btn(ICON_PLUS, "Zoom In")
        self.btn_fit_page = _btn(ICON_FIT, "Fit Page (F)")
        self.btn_fit_width_page = _btn(ICON_FIT_WIDTH, "Width Page (W)")

        toolbar_layout.addWidget(self.btn_zoom_out)
        toolbar_layout.addWidget(self.btn_zoom_in)
        toolbar_layout.addWidget(self.btn_fit_page)
        toolbar_layout.addWidget(self.btn_fit_width_page)
        toolbar_layout.addStretch(1)

        self.btn_hand = _btn(ICON_HAND, "Hand (H)", checkable=True)
        self.btn_select = _btn(ICON_CURSOR, "Select (S)", checkable=True)

        self.btn_group = QButtonGroup(self)
        self.btn_group.addButton(self.btn_hand, 0)
        self.btn_group.addButton(self.btn_select, 1)
        
        toolbar_layout.addWidget(self.btn_hand)
        toolbar_layout.addWidget(self.btn_select)

        self.custom_tools_layout = QHBoxLayout()
        self.custom_tools_layout.setContentsMargins(0, 0, 0, 0)
        toolbar_layout.addLayout(self.custom_tools_layout)

        layout.addWidget(self.top_toolbar)
        layout.addWidget(self.view, 1)

    def _connect_signals(self):
        self.btn_prev_page.clicked.connect(self._prev_page)
        self.btn_next_page.clicked.connect(self._next_page)
        self.page_spin.valueChanged.connect(self._page_changed)
        
        self.btn_zoom_in.clicked.connect(self.view.zoom_in)
        self.btn_zoom_out.clicked.connect(self.view.zoom_out)
        self.btn_fit_page.clicked.connect(self._fit_page)
        self.btn_fit_width_page.clicked.connect(self._fit_width_page)
        
        self.btn_group.idClicked.connect(self._on_toolbar_button_clicked)
        self.view.page_changed.connect(self._on_view_page_changed)

    def _prev_page(self):
        current = self.view.current_page()
        if current > 0:
            self.view.go_to_page(current - 1)

    def _next_page(self):
        current = self.view.current_page()
        if current < self.view.get_total_pages() - 1:
            self.view.go_to_page(current + 1)

    def _page_changed(self, value):
        self.view.go_to_page(value - 1)

    def _on_view_page_changed(self, current: int, total: int):
        self.page_spin.blockSignals(True)
        self.page_spin.setMaximum(total if total > 0 else 1)
        self.page_spin.setValue(current)
        self.page_spin.blockSignals(False)
        
        self.lbl_total_pages.setText(f"/ {total}")
        self.btn_prev_page.setEnabled(current > 1)
        self.btn_next_page.setEnabled(current < total)

    def _fit_page(self):
        self.view.fitInView(self.view.scene.sceneRect(), Qt.KeepAspectRatio)
        
    def _fit_width_page(self):
        self.view.fitInView(self.view.scene.sceneRect(), Qt.KeepAspectRatioByExpanding)

    def _on_toolbar_button_clicked(self, button_id: int):
        self.view.set_mode("hand" if button_id == 0 else "select")
        self.toolbar_mode_changed.emit(button_id)

    def setup_shortcuts(self):
        def _shortcut(key, target, slot, context=Qt.ShortcutContext.WindowShortcut):
            sc = QShortcut(QKeySequence(key), target)
            sc.setContext(context)
            sc.activated.connect(slot)
            return sc

        _shortcut("F", self, lambda: self.btn_fit_page.click())
        _shortcut("W", self, lambda: self.btn_fit_width_page.click())
        _shortcut("H", self, lambda: self.btn_hand.click())
        _shortcut("S", self, lambda: self.btn_select.click())
        _shortcut(Qt.Key.Key_Left, self.view, self._prev_page, Qt.ShortcutContext.WidgetShortcut)
        _shortcut(Qt.Key.Key_Right, self.view, self._next_page, Qt.ShortcutContext.WidgetShortcut)

    # Прокси-методы
    def load_pdf(self, pdf_path: str, page_num: int = 0):
        self.view.load_pdf(pdf_path, page_num)

    def get_total_pages(self) -> int:
        return self.view.get_total_pages()

    def go_to_page(self, page_num: int):
        self.view.go_to_page(page_num)

    def close_document(self):
        self.view.close_document()

    def current_page(self):
        return self.view.current_page()