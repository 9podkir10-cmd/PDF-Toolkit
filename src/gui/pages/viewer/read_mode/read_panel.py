from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class ReadToolsPanel(QWidget):

  def __init__(self, parent=None):
    super().__init__(parent)
    self.setObjectName("readToolsPanel")
    self._build_ui()

  def _build_ui(self):
    layout = QVBoxLayout(self)
    layout.setContentsMargins(15, 15, 15, 15)
    layout.setSpacing(15)

    marker_hint = QLabel("← Маркер")
    marker_hint.setObjectName("markerHint")
    marker_hint.setAlignment(
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
    )
    marker_hint.setStyleSheet("color: gray; font-size: 13px;")
    layout.addWidget(marker_hint)

    layout.addStretch()

    placeholder = QLabel(
        "Здесь будут инструменты для чтения, но пока тут только поиск (снизу) и маркер (сверху слева). Основной функционал в view - index"
    )
    placeholder.setObjectName("readToolsPlaceholder")
    placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
    placeholder.setWordWrap(True)
    placeholder.setStyleSheet("color: gray; font-size: 14px;")
    layout.addWidget(placeholder)

    layout.addStretch()

    search_hint = QLabel("Ctrl+F\n↓")
    search_hint.setObjectName("searchHint")
    search_hint.setAlignment(
        Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignBottom
    )
    search_hint.setStyleSheet("color: gray; font-size: 13px;")
    layout.addWidget(search_hint)