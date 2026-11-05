from PIL import Image
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QGridLayout, QInputDialog, QLabel, QMenu, 
    QMessageBox, QScrollArea, QVBoxLayout, QWidget
)
from backend.scanning.scanning_models import Batch, Page


def pil_to_pixmap(pil_image: Image.Image, max_size: int = 160) -> QPixmap:
    thumb = pil_image.copy()
    thumb.thumbnail((max_size, max_size), Image.LANCZOS)
    if thumb.mode != "RGB":
        thumb = thumb.convert('RGB')
    data = thumb.tobytes("raw", "RGB")
    return QPixmap.fromImage(QImage(data, thumb.width, thumb.height, QImage.Format_RGB888))


class ThumbnailWidget(QLabel):
    page_removed = Signal(object)
    page_moved = Signal(object, int)
    page_rotated = Signal(object, int)
    page_moved_to_doc = Signal(object, int)

    def __init__(self, page: Page, doc_index: int, batch: Batch, parent=None):
        super().__init__(parent)
        self.page, self.doc_index, self.batch = page, doc_index, batch
        
        self.setObjectName("scanThumbnail") # ID для QSS
        self.setFixedSize(140, 180) # Чуть шире и выше
        self.setAlignment(Qt.AlignCenter)
        self.setToolTip(f"Стр. {page.page_number}")
        
        self.update_thumbnail()

        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.show_context_menu)

    def update_thumbnail(self):
        pixmap = pil_to_pixmap(self.page.image)
        self.setPixmap(pixmap.scaled(130, 170, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def show_context_menu(self, pos):
        menu = QMenu(self)
        menu.setObjectName("customMenu")
        
        actions = [
            ("Переместить вверх", lambda: self.page_moved.emit(self, -1)),
            ("Переместить вниз", lambda: self.page_moved.emit(self, 1)),
            ("Переместить в другой документ...", self._move_to_another_document),
            (None, None),
            ("Повернуть на 90°", lambda: self.page_rotated.emit(self, 90)),
            ("Повернуть на 180°", lambda: self.page_rotated.emit(self, 180)),
            ("Повернуть на 270°", lambda: self.page_rotated.emit(self, 270)),
            (None, None),
            ("Удалить страницу", lambda: self.page_removed.emit(self))
        ]
        
        for text, callback in actions:
            if text is None:
                menu.addSeparator()
            else:
                menu.addAction(text).triggered.connect(callback)
                
        menu.exec_(self.mapToGlobal(pos))

    def _move_to_another_document(self):
        if len(self.batch.documents) <= 1:
            return QMessageBox.information(self, "Информация", "В Batch только один документ.")

        items = [f"{i+1}: Документ {i+1}" for i in range(len(self.batch.documents)) if i != self.doc_index]
        item, ok = QInputDialog.getItem(self, "Переместить страницу", "Выберите целевой документ:", items, 0, False)
        if ok and item:
            target_index = int(item.split(":")[0]) - 1
            self.page_moved_to_doc.emit(self, target_index)


class DocumentGroup(QWidget):
    def __init__(self, doc_index: int, batch: Batch, batch_preview, parent=None):
        super().__init__(parent)
        self.doc_index, self.batch, self.batch_preview = doc_index, batch, batch_preview
        self.thumbnails = []
        
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 10, 0, 10)
        self.main_layout.setSpacing(10)

        self.title_label = QLabel(f"Документ {doc_index + 1} (Стр: {len(batch.documents[doc_index].pages)})")
        self.title_label.setObjectName("scanDocTitle")
        self.main_layout.addWidget(self.title_label)

        self.grid_layout = QGridLayout()
        self.grid_layout.setSpacing(10)
        self.main_layout.addLayout(self.grid_layout)
        
        self._current_cols = 0
        self.update_display()

    def update_display(self):
        for thumb in self.thumbnails:
            self.grid_layout.removeWidget(thumb)
            thumb.deleteLater()
        self.thumbnails.clear()

        doc = self.batch.documents[self.doc_index]
        for i, page in enumerate(doc.pages):
            thumb = ThumbnailWidget(page, self.doc_index, self.batch)
            thumb.page_removed.connect(self._on_page_removed)
            thumb.page_moved.connect(self._on_page_moved)
            thumb.page_rotated.connect(self._on_page_rotated)
            thumb.page_moved_to_doc.connect(self._on_page_moved_to_doc)
            self.thumbnails.append(thumb)
        
        self._current_cols = 0
        self._relayout_grid()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._relayout_grid()

    def _relayout_grid(self):
        """Адаптивная сетка: пересчитывает колонки при изменении размера."""
        if not self.thumbnails: return
        
        available_width = self.width()
        cols = max(1, available_width // 150) 
        
        if cols == self._current_cols:
            return
            
        self._current_cols = cols
        
        for i, thumb in enumerate(self.thumbnails):
            self.grid_layout.addWidget(thumb, i // cols, i % cols)

    def _refresh(self):
        self._renumber_pages()
        self.batch_preview.rebuild_all()

    def _on_page_removed(self, thumb: ThumbnailWidget):
        if thumb.page in self.batch.documents[self.doc_index].pages:
            self.batch.documents[self.doc_index].pages.remove(thumb.page)
            self._refresh()

    def _on_page_moved(self, thumb: ThumbnailWidget, offset: int):
        pages = self.batch.documents[self.doc_index].pages
        try:
            idx = pages.index(thumb.page)
            new_idx = idx + offset
            if 0 <= new_idx < len(pages):
                pages[idx], pages[new_idx] = pages[new_idx], pages[idx]
                self._refresh()
        except ValueError:
            pass

    def _on_page_rotated(self, thumb: ThumbnailWidget, angle: int):
        thumb.page.image = thumb.page.image.rotate(angle, expand=True)
        thumb.update_thumbnail()

    def _on_page_moved_to_doc(self, thumb: ThumbnailWidget, target_doc_index: int):
        if target_doc_index == self.doc_index: return
        
        doc = self.batch.documents[self.doc_index]
        if thumb.page in doc.pages:
            doc.pages.remove(thumb.page)
            self.batch.documents[target_doc_index].pages.append(thumb.page)
            self._refresh()

    def _renumber_pages(self):
        for i, page in enumerate(self.batch.documents[self.doc_index].pages):
            page.page_number = i + 1


class BatchPreviewWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._batch = None
        self.setObjectName("batchPreviewWidget")

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(15, 15, 15, 15)
        
        self.batch_label = QLabel("Batch: Не загружен")
        self.batch_label.setObjectName("batchTitle")
        self.main_layout.addWidget(self.batch_label)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setObjectName("batchScrollArea")
        
        self.scroll_content = QWidget()
        self.scroll_content.setObjectName("batchScrollContent")
        self.scroll_layout = QVBoxLayout(self.scroll_content)
        self.scroll_layout.setContentsMargins(0, 0, 0, 0)
        self.scroll_layout.setAlignment(Qt.AlignTop)
        
        self.scroll_area.setWidget(self.scroll_content)
        self.main_layout.addWidget(self.scroll_area)

    def display_batch(self, batch: Batch):
        self._batch = batch
        self.rebuild_all()

    def rebuild_all(self):
        if self._batch is None:
            return

        for i in reversed(range(self.scroll_layout.count())):
            if widget := self.scroll_layout.itemAt(i).widget():
                widget.deleteLater()

        total_pages = sum(len(doc.pages) for doc in self._batch.documents)
        self.batch_label.setText(
            f"{self._batch.name}  •  Документов: {len(self._batch.documents)}  •  Страниц: {total_pages}"
        )

        for idx in range(len(self._batch.documents)):
            self.scroll_layout.addWidget(DocumentGroup(idx, self._batch, self))

        self.scroll_layout.addStretch()

    def get_batch(self) -> Batch:
        return self._batch