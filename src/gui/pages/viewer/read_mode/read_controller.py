import os
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import QPushButton

from .read_tool import ReadTool
from .read_panel import ReadToolsPanel

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ICONS_DIR = os.path.abspath(os.path.join(CURRENT_DIR, "..", "..", "..", "..", "assets", "icons"))
ICON_MARKER = os.path.join(ICONS_DIR, "pdf_viewer/marker.svg")

class ReadModeController(QObject):
    marker_created = Signal(object)

    def __init__(self, viewer_widget):
        super().__init__()
        self.viewer = viewer_widget
        
        self.read_tool = ReadTool(self.viewer.view)
        self.panel = ReadToolsPanel()
        
        self.marker_button = None

        self._connect_internals()

    def _connect_internals(self):
        self.panel.clear_markers_requested.connect(self.read_tool.clear_markers)
        self.read_tool.marker_created.connect(self.marker_created.emit)

    def activate(self):
        self.viewer.view.set_tool(self.read_tool)
        self._setup_marker_button()
        
        if self.marker_button:
            self.viewer.btn_group.addButton(self.marker_button, 2)

    def deactivate(self):
        if self.marker_button:
            self.viewer.btn_group.removeButton(self.marker_button)
        self._clear_toolbar()
        self.read_tool.set_marker_mode(False)

    def _setup_marker_button(self):
        self.marker_button = QPushButton()
        self.marker_button.setIcon(QIcon(ICON_MARKER))
        self.marker_button.setFixedSize(28, 28)
        self.marker_button.setToolTip("Marker (M)")
        self.marker_button.setCheckable(True)
        
        self.shortcut_marker = QShortcut(QKeySequence("M"), self.viewer)
        self.shortcut_marker.activated.connect(self.marker_button.click)
        
        self.viewer.custom_tools_layout.addWidget(self.marker_button)

    def _clear_toolbar(self):
        if self.marker_button:
            self.viewer.custom_tools_layout.removeWidget(self.marker_button)
            self.marker_button.deleteLater()
            self.marker_button = None
        if hasattr(self, 'shortcut_marker'):
            self.shortcut_marker.deleteLater()

    def on_toolbar_mode_changed(self, button_id: int):
        is_active = (button_id == 2)
        self.read_tool.set_marker_mode(is_active)

    def get_panel(self):
        return self.panel