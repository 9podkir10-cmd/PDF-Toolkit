import sys, os
import re
from pathlib import Path

from PySide6.QtCore import Signal, Qt, QSize
from PySide6.QtGui import QIcon, QAction
from PySide6.QtWidgets import (
    QStackedWidget, QVBoxLayout, QWidget, QHBoxLayout, QLineEdit,
    QListWidget, QListWidgetItem, QLabel
)

def resource_path(relative_path):
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    return os.path.join(base_path, relative_path)

ICON_SEARCH = resource_path("assets/icons/right_sidebar/search.svg")
ICON_CLOSE = resource_path("assets/icons/title_bar/close.svg")

class RightSidebar(QWidget):
    search_query = Signal(str)
    result_selected = Signal(int)
    search_cleared = Signal()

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

        self.results_list = QListWidget()
        self.results_list.setObjectName("searchResultsList")
        self.results_list.setSpacing(0)
        self.results_list.itemClicked.connect(self._on_result_clicked)
        layout.addWidget(self.results_list, 1)
        self.results_list.hide()

        search_container = QWidget()
        search_layout = QHBoxLayout(search_container)
        search_layout.setContentsMargins(15, 5, 15, 5) 
        search_layout.setSpacing(0)
        
        self.search_input = QLineEdit()
        self.search_input.setObjectName("modernSearchInput")
        self.search_input.setPlaceholderText("Search ...")
        self.search_input.returnPressed.connect(self._on_search_triggered)
        
        self.search_action = QAction(QIcon(ICON_SEARCH), "", self.search_input)
        self.search_action.setEnabled(False)
        self.search_input.addAction(self.search_action, QLineEdit.LeadingPosition)

        self.clear_action = QAction(QIcon(ICON_CLOSE), "", self.search_input)
        self.clear_action.setVisible(False)
        self.clear_action.triggered.connect(self.clear_search)
        self.search_input.addAction(self.clear_action, QLineEdit.TrailingPosition)

        self.search_input.textChanged.connect(lambda text: self.clear_action.setVisible(bool(text)))

        search_layout.addWidget(self.search_input)
        layout.addWidget(search_container)

    def _on_search_triggered(self):
        query = self.search_input.text().strip()
        if query:
            self.search_query.emit(query)
        else:
            self.clear_search()

    def clear_search(self):
        self.search_input.clear()
        self.results_list.clear()
        self.results_list.hide()
        self.stack.show()
        self.search_cleared.emit()

    def _on_result_clicked(self, item):
        index = item.data(Qt.UserRole)
        if index is not None:
            self.result_selected.emit(index)

    def set_active_panel(self, panel):
        if not panel:
            return
        if self.stack.indexOf(panel) == -1:
            self.stack.addWidget(panel)
        self.stack.setCurrentWidget(panel)
        self.stack.show()
        self.results_list.hide()
        
        if self.search_input.text():
            self.clear_search()
            
    def focus_search(self, text: str = ""):
        self.search_input.setFocus()
        if text:
            self.search_input.setText(text)
            self._on_search_triggered()
        else:
            self.search_input.selectAll()

    def show_search_results(self, results: list, query: str = ""):
        self.results_list.clear()
        if not results:
            self.results_list.hide()
            self.stack.show()
            return

        self.stack.hide()
        self.results_list.show()

        width = self.results_list.viewport().width()
        if width <= 0:
            width = 320

        current_file = None

        for i, res in enumerate(results):
            if res.file_path != current_file:
                current_file = res.file_path
                filename = Path(res.file_path).name

                header_item = QListWidgetItem(self.results_list)
                header_item.setFlags(Qt.NoItemFlags)

                header_label = QLabel(filename)
                header_label.setObjectName("searchFileHeader")
                header_label.setWordWrap(True)
                header_label.setContentsMargins(10, 4, 10, 2)

                h_height = header_label.heightForWidth(width)
                if h_height <= 0:
                    h_height = header_label.sizeHint().height()
                header_item.setSizeHint(QSize(width, h_height))

                self.results_list.addItem(header_item)
                self.results_list.setItemWidget(header_item, header_label)

            item = QListWidgetItem(self.results_list)
            item.setData(Qt.UserRole, i)

            widget = SearchResultItem(res.snippet, query)
            
            widget.setFixedWidth(width)
            w_height = widget.heightForWidth(width)
            if w_height <= 0:
                w_height = widget.sizeHint().height()
            item.setSizeHint(QSize(width, w_height))

            self.results_list.addItem(item)
            self.results_list.setItemWidget(item, widget)


        self.results_list.show()
        self.stack.hide()
        
        
class SearchResultItem(QWidget):
    def __init__(self, snippet: str, query: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("searchResultCard")
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 4, 10, 4)
        layout.setSpacing(0)

        snippet_label = QLabel(snippet)
        snippet_label.setObjectName("searchSnippet")
        snippet_label.setWordWrap(True)
        snippet_label.setTextFormat(Qt.RichText)
        layout.addWidget(snippet_label)