from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QPushButton, QLabel

class ReadToolsPanel(QWidget):
    clear_markers_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("readToolsPanel")
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(15)

        layout.addWidget(QLabel("Marker"))
        
        layout.addSpacing(20)

        self.clear_btn = QPushButton("Clear all")
        self.clear_btn.setMinimumHeight(40)
        self.clear_btn.setCursor(Qt.PointingHandCursor)
        self.clear_btn.clicked.connect(self.clear_markers_requested.emit)
        layout.addWidget(self.clear_btn)

        layout.addStretch()