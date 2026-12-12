import os, re

from PySide6.QtCore import QSize, Qt, Signal, QPoint
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, 
    QWidget, QListWidget, QListWidgetItem, QStyle
)

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ICON_DIR = os.path.abspath(os.path.join(CURRENT_DIR, "..", "..", "assets", "icons", "title_bar"))
MAIN_ICON = "src/assets/icon.ico"
ICON_MINIMIZE = os.path.join(ICON_DIR, "Minimize.svg")
ICON_MAXIMIZE = os.path.join(ICON_DIR, "Maximize.svg")
ICON_RESTORE  = os.path.join(ICON_DIR, "Restore.svg")
ICON_CLOSE    = os.path.join(ICON_DIR, "Close.svg")

class TitleBar(QWidget):
    open_file_requested = Signal()
    open_folder_requested = Signal()
    mode_changed = Signal(int)
    search_query = Signal(str)
    search_next_requested = Signal()
    search_prev_requested = Signal()
    export_requested = Signal()
    split_requested = Signal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        self._drag_pos = None
        self.setObjectName("customTitleBar")
        self._build_ui()
        self._build_search_popup()

    def _build_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 0, 0)
        layout.setSpacing(0)

        # лого
        self.icon_label = QLabel()
        self.title_label = QLabel("PDF-Toolkit")
        self.icon_label.setPixmap(QIcon(MAIN_ICON).pixmap(14, 14))
        layout.addWidget(self.icon_label)
        layout.addSpacing(6)  
        layout.addWidget(self.title_label)
        layout.addSpacing(15)

        self.btn_file = QPushButton("File")
        self.file_menu = QMenu(self)
        
        self.file_menu.addAction("Open File", self.open_file_requested.emit)
        self.file_menu.addAction("Open Folder", self.open_folder_requested.emit)
        
        self.file_menu.addSeparator()
        
        self.file_menu.addAction("Split PDF...", self.split_requested.emit)
        self.file_menu.addAction("Export...", self.export_requested.emit)
        
        self.btn_file.setMenu(self.file_menu)
        layout.addWidget(self.btn_file)

        layout.addSpacing(6)

        self.btn_view = QPushButton("View")
        self.file_menu = QMenu(self)
        
        self.file_menu.addAction("Read",  lambda: self.mode_changed.emit(0))
        self.file_menu.addAction("Index",  lambda: self.mode_changed.emit(1))
        
        self.btn_view.setMenu(self.file_menu)
        layout.addWidget(self.btn_view)

        layout.addStretch(1) 

        # search
        self.search_edit = QLineEdit()
        self.search_edit.setObjectName("searchEdit")
        self.search_edit.setPlaceholderText("Search...")
        self.search_edit.setMinimumWidth(400)
        self.search_edit.returnPressed.connect(self._on_search_entered)
        self.search_edit.editingFinished.connect(self._on_search_entered)

        style = self.style()
        icon_up = style.standardIcon(QStyle.StandardPixmap.SP_ArrowUp)
        icon_down = style.standardIcon(QStyle.StandardPixmap.SP_ArrowDown)
        
        self.action_next = self.search_edit.addAction(icon_down, QLineEdit.TrailingPosition)
        self.action_prev = self.search_edit.addAction(icon_up, QLineEdit.TrailingPosition)
        self.action_prev.triggered.connect(lambda: self.search_prev_requested.emit())
        self.action_next.triggered.connect(lambda: self.search_next_requested.emit())
        
        self.action_prev.setVisible(False)
        self.action_next.setVisible(False)
        
        layout.addWidget(self.search_edit)
        layout.addStretch(1)

        self.btn_minimize = QPushButton()
        self.btn_minimize.setObjectName("btnMinimize")
        self.btn_minimize.setFlat(True)
        self.btn_minimize.setIcon(QIcon(ICON_MINIMIZE))
        self.btn_minimize.setIconSize(QSize(14, 14))
        self.btn_minimize.clicked.connect(self._minimize)

        self.btn_maximize = QPushButton()
        self.btn_maximize.setObjectName("btnMaximize")
        self.btn_maximize.setFlat(True)  
        self.btn_maximize.setIcon(QIcon(ICON_RESTORE))
        self.btn_maximize.setIconSize(QSize(14, 14))
        self.btn_maximize.clicked.connect(self._maximize_restore)

        self.btn_close = QPushButton()
        self.btn_close.setObjectName("btnClose")
        self.btn_close.setFlat(True)     
        self.btn_close.setIcon(QIcon(ICON_CLOSE))
        self.btn_close.setIconSize(QSize(14, 14))
        self.btn_close.clicked.connect(self._close)

        layout.addWidget(self.btn_minimize)
        layout.addWidget(self.btn_maximize)
        layout.addWidget(self.btn_close)

        self.setFixedHeight(32) 

    def _build_search_popup(self):
        self.search_popup = QListWidget(self)
        self.search_popup.setObjectName("searchPopup")
        self.search_popup.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.search_popup.hide()

    def _minimize(self):
        self.parent_window.showMinimized()

    def _maximize_restore(self):
        if self.parent_window.isMaximized():
            self.parent_window.showNormal()
            if os.path.exists(ICON_MAXIMIZE):
                self.btn_maximize.setIcon(QIcon(ICON_MAXIMIZE))
        else:
            self.parent_window.showMaximized()
            self.btn_maximize.setIcon(QIcon(ICON_RESTORE))

    def _close(self):
        self.parent_window.close()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.parent_window.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and self._drag_pos:
            if self.parent_window.isMaximized():
                self.parent_window.showNormal()
                if os.path.exists(ICON_MAXIMIZE):
                    self.btn_maximize.setIcon(QIcon(ICON_MAXIMIZE))
                else:
                    self.btn_maximize.setIcon(QIcon(ICON_RESTORE))
                
                self._drag_pos = event.globalPosition().toPoint() - self.parent_window.frameGeometry().topLeft()
                
            self.parent_window.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._maximize_restore()
            event.accept()
            
    def _on_search_entered(self):
        query = self.search_edit.text().strip()
        if getattr(self, '_last_query', None) == query: return
        self._last_query = query
        if len(query) <= 100 and not re.search(r'[\x00-\x1f\x7f]', query):
            self.search_query.emit(query)

    def update_search_results(self, total: int, current_index: int):
        self.search_popup.clear()
        self.action_prev.setVisible(total > 0)
        self.action_next.setVisible(total > 0)
        
        if total == 0:
            self.search_popup.hide()
            return

        item = QListWidgetItem(f"Найдено совпадений: {total} (Текущее: {current_index + 1})")
        item.setFlags(Qt.NoItemFlags)
        self.search_popup.addItem(item)

        pos = self.search_edit.mapToGlobal(QPoint(0, self.search_edit.height()))
        self.search_popup.move(pos)
        self.search_popup.setFixedWidth(self.search_edit.width())
        self.search_popup.setFixedHeight(30)
        self.search_popup.show()

    def focusOutEvent(self, event):
        self.search_popup.hide()
        super().focusOutEvent(event)