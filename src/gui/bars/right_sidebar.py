from PySide6.QtWidgets import QStackedWidget, QVBoxLayout, QWidget

class RightSidebar(QWidget):   
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMaximumWidth(600)
        self.setObjectName("rightSidebar")
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)

    def set_active_panel(self, panel):
        if not panel:
            return
            
        if self.stack.indexOf(panel) == -1:
            self.stack.addWidget(panel)
            
        self.stack.setCurrentWidget(panel)