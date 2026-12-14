import os
import sys

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QMenu, QPushButton, QWidget
)

def resource_path(relative_path):
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    else:
        base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        return os.path.join(base_path, relative_path)

MAIN_ICON = resource_path("assets/icon.ico")
ICON_MINIMIZE = resource_path("assets/icons/title_bar/Minimize.svg")
ICON_MAXIMIZE = resource_path("assets/icons/title_bar/Maximize.svg")
ICON_RESTORE  = resource_path("assets/icons/title_bar/Restore.svg")
ICON_CLOSE    = resource_path("assets/icons/title_bar/Close.svg")

class TitleBar(QWidget):
    open_file_requested = Signal()
    open_folder_requested = Signal()
    mode_changed = Signal(int)
    export_requested = Signal()
    split_requested = Signal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        self._drag_pos = None
        self.setObjectName("customTitleBar")
        self._build_ui()

    def _build_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 0, 0)
        layout.setSpacing(0)

        # Лого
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
        self.view_menu = QMenu(self)
        self.view_menu.addAction("Read",  lambda: self.mode_changed.emit(0))
        self.view_menu.addAction("Index",  lambda: self.mode_changed.emit(1))
        self.btn_view.setMenu(self.view_menu)
        layout.addWidget(self.btn_view)

        layout.addStretch(1) 

        self.palette_placeholder = QWidget()
        self.palette_placeholder.setFixedWidth(400)
        self.palette_placeholder.setStyleSheet("""
            QWidget {
                background-color: #242424;
                border-radius: 6px;
                border: 1px solid #2e2e2e;
            }
        """)

        ph_layout = QHBoxLayout(self.palette_placeholder)
        ph_layout.setContentsMargins(10, 0, 10, 0)

        ph_label = QLabel("command palette...")
        ph_label.setStyleSheet("""
            QLabel {
                background: transparent;
                border: none;
                color: #5a5a5a;
                font-style: normal;
                font-size: 12px;
            }
        """)
        ph_label.setAlignment(Qt.AlignCenter)

        ph_layout.addWidget(ph_label)
        layout.addWidget(self.palette_placeholder)

        layout.addStretch(1)

        # Кнопки управления окном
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