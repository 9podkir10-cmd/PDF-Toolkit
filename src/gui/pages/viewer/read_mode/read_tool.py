from PySide6.QtCore import Qt, Signal, QObject, QTimer
from PySide6.QtGui import QPainterPath, QPen, QColor
from PySide6.QtWidgets import QGraphicsView, QGraphicsPathItem
from ..widgets.base_tool import BaseTool

class ReadTool(BaseTool, QObject):
    marker_created = Signal(object) 
    
    def __init__(self, view):
        BaseTool.__init__(self, view)
        QObject.__init__(self)
        
        self.is_drawing = False
        self.is_marker_active = False
        self.current_drawing_path = None
        self.current_marker = None

        self.marker_color = QColor(255, 0, 0, 150)
        self.pen_width = 12 

    def activate(self):
        self.view.setDragMode(QGraphicsView.NoDrag)
        self.view.setCursor(Qt.IBeamCursor)

    def deactivate(self):
        self._finish_drawing()
        self.view.setCursor(Qt.ArrowCursor)

    def set_marker_mode(self, active: bool):
        self.is_marker_active = active
        if active:
            self.view.setCursor(Qt.CrossCursor)
        else:
            self.view.setCursor(Qt.IBeamCursor)

    def mouse_press(self, event):
        if not self.is_marker_active:
            return False
            
        if event.button() == Qt.LeftButton:
            self.is_drawing = True
            scene_pos = self.view.mapToScene(event.pos())
            
            self.current_drawing_path = QPainterPath()
            self.current_drawing_path.moveTo(scene_pos)
            
            self.current_marker = QGraphicsPathItem()
            pen = QPen(self.marker_color, self.pen_width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            self.current_marker.setPen(pen)
            self.current_marker.setPath(self.current_drawing_path)
            
            self.view.scene.addItem(self.current_marker)
            return True
        return False

    def mouse_move(self, event):
        if not self.is_marker_active or not self.is_drawing:
            return False

        if self.current_marker and self.current_drawing_path:
            scene_pos = self.view.mapToScene(event.pos())
            self.current_drawing_path.lineTo(scene_pos)
            self.current_marker.setPath(self.current_drawing_path)
            return True
        return False

    def mouse_release(self, event):
        if not self.is_marker_active or not self.is_drawing:
            return False

        if event.button() == Qt.LeftButton:
            self.is_drawing = False
            
            if self.current_marker and self.current_drawing_path.length() > 5:
                marker_to_fade = self.current_marker
                QTimer.singleShot(1500, lambda: self._remove_temporary_marker(marker_to_fade))
                
            self.current_marker = None
            self.current_drawing_path = None
            return True
        return False

    def _remove_temporary_marker(self, marker):
        if marker and marker.scene():
            self.view.scene.removeItem(marker)

    def _finish_drawing(self):
        if self.current_marker and self.current_marker.scene():
            self.view.scene.removeItem(self.current_marker)
        self.current_marker = None
        self.current_drawing_path = None
        self.is_drawing = False