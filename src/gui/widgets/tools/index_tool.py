from PySide6.QtCore import QObject, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QGraphicsRectItem, QGraphicsView, QRubberBand
from .base_tool import BaseTool
from backend.indexing.models import Region

class IndexTool(BaseTool, QObject):
    region_drawn = Signal(Region)
    lock_toggled = Signal(bool)

    def __init__(self, view):
        BaseTool.__init__(self, view)
        QObject.__init__(self)
        self.origin = None
        self.drawn_items = []
        self.is_locked = False
        
        self.rubber_band = QRubberBand(QRubberBand.Shape.Rectangle, view.viewport())
        self.rubber_band.setStyleSheet("QRubberBand {border: 2px dashed red; background-color: rgba(255, 0, 0, 50);}")

    def activate(self):
        self.view.setDragMode(QGraphicsView.NoDrag)
        self.view.setCursor(Qt.CrossCursor)

    def deactivate(self):
        self.rubber_band.hide()
        self.origin = None

    def set_locked(self, locked: bool):
        self.is_locked = locked
        self.lock_toggled.emit(locked)
        if locked:
            self.view.setDragMode(QGraphicsView.ScrollHandDrag)
            self.view.setCursor(Qt.OpenHandCursor)
        else:
            self.view.setDragMode(QGraphicsView.NoDrag)
            self.view.setCursor(Qt.CrossCursor)

    def mouse_press(self, event):
        # Если включен Lock, мы не рисуем, а отдаем управление холсту (скролл)
        if self.is_locked:
            return False
            
        if event.button() == Qt.LeftButton:
            self.origin = event.pos()
            self.rubber_band.setGeometry(QRect(self.origin, QSize()))
            self.rubber_band.show()
            return True
        return False

    def mouse_move(self, event):
        if self.is_locked:
            return False

        if self.rubber_band.isVisible() and self.origin:
            rect = QRect(self.origin, event.pos()).normalized()
            self.rubber_band.setGeometry(rect)
            return True
        return False

    def mouse_release(self, event):
        if self.is_locked:
            return False

        if event.button() == Qt.LeftButton and self.rubber_band.isVisible():
            self.rubber_band.hide()
            widget_rect = self.rubber_band.geometry()
            
            if widget_rect.width() > 5 and widget_rect.height() > 5:
                scene_rect = self.view.mapToScene(widget_rect).boundingRect()
                self._draw_rect(scene_rect)

                scale = 72.0 / self.view.dpi
                region = Region(
                    page=self.view.current_page() + 1,
                    x=scene_rect.x() * scale,
                    y=scene_rect.y() * scale,
                    w=scene_rect.width() * scale,
                    h=scene_rect.height() * scale
                )
                self.region_drawn.emit(region)
            self.origin = None
            return True
        return False

    # --- Методы для работы с уже сохраненными рамками ---
    def set_rects(self, regions):
        self.clear_rects()
        scale = self.view.dpi / 72.0
        for r in regions:
            self._draw_rect(QRectF(r.x * scale, r.y * scale, r.w * scale, r.h * scale))

    def clear_rects(self):
        self.rubber_band.hide()
        for item in self.drawn_items:
            self.view.scene.removeItem(item)
        self.drawn_items.clear()
        self.origin = None

    def remove_last_rect(self):
        if self.drawn_items:
            item = self.drawn_items.pop()
            self.view.scene.removeItem(item)
            return True
        return False

    def get_selected_area(self):
        if self.rubber_band.isVisible():
            rect = self.rubber_band.geometry()
            return (rect.x(), rect.y(), rect.width(), rect.height())
        return None

    def _get_color(self, index):
        golden_ratio = 0.618033988749895
        hue = (index * golden_ratio + 0.5) % 1.0
        return QColor.fromHsvF(hue, 0.8, 0.9)

    def _draw_rect(self, rect: QRectF):
        color = self._get_color(len(self.drawn_items))
        rect_item = QGraphicsRectItem(rect)
        pen = QPen(color, 3)
        pen.setStyle(Qt.SolidLine)
        pen.setCosmetic(True)
        rect_item.setPen(pen)
        
        fill_color = QColor(color)
        fill_color.setAlpha(40)
        rect_item.setBrush(fill_color)

        self.view.scene.addItem(rect_item)
        self.drawn_items.append(rect_item)