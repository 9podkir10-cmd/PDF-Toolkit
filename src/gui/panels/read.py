from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget


class ReadToolsPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("readToolsPanel")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(20)

        layout.addWidget(QLabel("Раздел в разработке"))
        
        layout.addStretch()