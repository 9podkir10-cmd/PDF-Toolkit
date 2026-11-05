from .base_tool import BaseTool
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGraphicsView

class ReadTool(BaseTool):
    def activate(self):
        self.view.setDragMode(QGraphicsView.ScrollHandDrag) # type: ignore
        self.view.setCursor(Qt.OpenHandCursor)

    def deactivate(self):
        self.view.setDragMode(QGraphicsView.NoDrag) # type: ignore
        self.view.setCursor(Qt.ArrowCursor)