import os, sys

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import QPushButton

from backend.indexing.indexing_service import IndexingService
from .index_panel import IndexToolsPanel
from .index_tool import IndexTool

def resource_path(relative_path):
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    else:
        base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
        return os.path.join(base_path, relative_path)

ICONS_DIR = resource_path("assets/icons")
ICON_LOCK = os.path.join(ICONS_DIR, "pdf_viewer", "lock.svg")
ICON_LOCK_OPEN = os.path.join(ICONS_DIR, "pdf_viewer", "lock_open.svg")

class IndexModeController(QObject):
    region_drawn = Signal(object)
    lock_toggled = Signal(bool)
    ocr_requested = Signal()
    clear_requested = Signal()
    apply_requested = Signal()
    template_changed = Signal(int)

    def __init__(self, viewer_widget):
        super().__init__()
        self.viewer = viewer_widget
        self.indexing_service = IndexingService() 
        
        self.index_tool = IndexTool(self.viewer.view)
        self.panel = IndexToolsPanel()
        
        self.lock_button = None

        self.index_tool.region_drawn.connect(self.region_drawn.emit)
        
        self.panel.ocr_requested.connect(self.ocr_requested.emit)
        self.panel.clear_requested.connect(self.clear_requested.emit)
        self.panel.apply_requested.connect(self.apply_requested.emit)
        self.panel.template_changed.connect(self.template_changed.emit)

    def activate(self):
        self.viewer.view.set_tool(self.index_tool)
        self._setup_lock_button()
        
        if self.lock_button:
            self.viewer.btn_group.addButton(self.lock_button, 2)

    def deactivate(self):
        if self.lock_button:
            self.viewer.btn_group.removeButton(self.lock_button)
        self._clear_toolbar()

    def _setup_lock_button(self):
        self.lock_button = QPushButton()
        self.lock_button.setIcon(QIcon(ICON_LOCK_OPEN))
        self.lock_button.setFixedSize(28, 28)
        self.lock_button.setToolTip("Lock (Ctrl+L)")
        self.lock_button.setCheckable(True)
        
        self.shortcut_lock = QShortcut(QKeySequence("Ctrl+L"), self.viewer)
        self.shortcut_lock.activated.connect(self.lock_button.click)
        
        self.viewer.custom_tools_layout.addWidget(self.lock_button)

    def _clear_toolbar(self):
        if self.lock_button:
            self.viewer.custom_tools_layout.removeWidget(self.lock_button)
            self.lock_button.deleteLater()
            self.lock_button = None
        if hasattr(self, 'shortcut_lock'):
            self.shortcut_lock.deleteLater()

    def on_toolbar_mode_changed(self, button_id: int):
        self.index_tool.is_locked = (button_id == 0 or button_id == 2)
        self.lock_toggled.emit(self.index_tool.is_locked)
        
        if button_id == 2:
            self.lock_button.setIcon(QIcon(ICON_LOCK))
            self.viewer.view.set_mode("hand")
        else:
            self.lock_button.setIcon(QIcon(ICON_LOCK_OPEN))

    def get_panel(self):
        return self.panel