from PySide6.QtGui import QMouseEvent


class BaseTool:
    def __init__(self, view):
        self.view = view

    def activate(self):
        pass

    def deactivate(self):
        pass

    def mouse_press(self, event: QMouseEvent) -> bool:
        return False

    def mouse_move(self, event: QMouseEvent) -> bool:
        return False

    def mouse_release(self, event: QMouseEvent) -> bool:
        return False