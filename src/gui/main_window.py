import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QMainWindow, QMessageBox,
    QSplitter, QStackedWidget, QVBoxLayout, QWidget,
)

from .bars.activity_bar import ActivityBar
from .bars.primary_sidebar import PrimarySidebar
from .bars.right_sidebar import RightSidebar
from .bars.title_bar import TitleBar
from .pages import DashboardPage, ScanPage, SettingsPage, ViewerPage
from .dialogs.export import ExportDialog
from .dialogs.split import SplitDialog
from backend.search.search_service import SearchService, SearchResult
from backend.app_state import AppStateStore, AppState, SourceType

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint)
        self._left_sidebar_width = 250
        self._right_sidebar_width = 340
        self.search_service = SearchService()
        self.current_search_results = []
        self.app_state = AppStateStore()

        self._build_ui()
        self._connect_signals()
        self._update_sidebar_visibility(self.stack.currentIndex())
        self._on_tab_changed(0)

    def _connect_signals(self):
        self.app_state.state_changed.connect(self._on_state_changed)
        self.app_state.normalization_required.connect(self._on_normalization_required)
        self.title_bar.open_file_requested.connect(self._open_file_dialog)
        self.title_bar.open_folder_requested.connect(self._open_folder_dialog)
        self.title_bar.search_query.connect(self._on_search_query)
        self.title_bar.search_next_requested.connect(self._on_search_next)
        self.title_bar.search_prev_requested.connect(self._on_search_prev) 
        self.title_bar.export_requested.connect(self._open_export_dialog)
        self.title_bar.split_requested.connect(self._open_split_dialog) 
        self.primary_sidebar.file_double_clicked.connect(self._handle_global_path)
        self.right_sidebar.tab_changed.connect(self._on_tab_changed)
        self.settings_page.templates_changed.connect(self.viewer_page.update_templates_combo)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.title_bar = TitleBar(self)
        main_layout.addWidget(self.title_bar)

        bottom_widget = QWidget()
        bottom_layout = QHBoxLayout(bottom_widget)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.setSpacing(0)

        self.sidebar = ActivityBar()
        self.sidebar.setFixedWidth(64)
        bottom_layout.addWidget(self.sidebar)

        self.primary_sidebar = PrimarySidebar()
        self.stack = QStackedWidget()
        self.stack.setObjectName("mainContent")
        self.stack.setMinimumWidth(500) 

        self.viewer_page = ViewerPage()
        self.scan_page = ScanPage()
        self.dashboard_page = DashboardPage()
        self.settings_page = SettingsPage()

        self.stack.addWidget(self.viewer_page)      # 0
        self.stack.addWidget(self.scan_page)        # 1
        self.stack.addWidget(self.dashboard_page)   # 2
        self.stack.addWidget(self.settings_page)    # 3
        
        self.right_sidebar = RightSidebar()
       
        self.splitter = QSplitter(Qt.Horizontal)
        
        # 1. Левый второй сайдбар (Explorer)
        self.splitter.addWidget(self.primary_sidebar)
        
        # 2. Основной контент
        self.splitter.addWidget(self.stack)       
        
        # 3. Правый сайдбар (Tools)
        self.splitter.addWidget(self.right_sidebar)        

        self.splitter.setCollapsible(0, True)
        self.splitter.setCollapsible(2, True)
        self.splitter.setHandleWidth(3)
        
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)
        
        self.splitter.setSizes([self._left_sidebar_width, 9999, self._right_sidebar_width])
        
        self.splitter.splitterMoved.connect(self._on_splitter_moved)
        bottom_layout.addWidget(self.splitter, 1)
        main_layout.addWidget(bottom_widget, 1)

        self.sidebar.viewer_clicked.connect(lambda: self._switch_page(0))
        self.sidebar.scan_clicked.connect(lambda: self._switch_page(1))
        self.sidebar.dashboard_clicked.connect(lambda: self._switch_page(2))
        self.sidebar.settings_clicked.connect(lambda: self._switch_page(3))

    def _on_state_changed(self, state: AppState):
        if state.type == SourceType.FILE and state.working_path:
            self.viewer_page.load_pdf_from_state(state.working_path)

    def _open_file_dialog(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Open File", "", "All Files (*.*)")
        if file_path:
            self.app_state.open_file(file_path)

    def _open_folder_dialog(self):
        folder_path = QFileDialog.getExistingDirectory(self, "Open Folder")
        if folder_path:
            self.app_state.open_folder(folder_path)

    def _open_export_dialog(self):
        working_path = self.app_state.state.working_path
        if not working_path:
            QMessageBox.warning(self, "Нет файла", "Сначала откройте файл или папку.")
            return
            
        dialog = ExportDialog(working_path, self)
        dialog.exec()

    def _open_split_dialog(self):
        working_path = self.app_state.state.working_path
        if not working_path:
            QMessageBox.warning(self, "Нет файла", "Сначала откройте файл или папку.")
            return
            
        dialog = SplitDialog(working_path, self)
        dialog.exec()

    def _handle_global_path(self, path: str):
        if os.path.isfile(path): self.app_state.open_file(path)
        elif os.path.isdir(path): self.app_state.open_folder(path)

    def _on_splitter_moved(self, _, index: int):
        sizes = self.splitter.sizes()
        if index == 1: self._left_sidebar_width = sizes[0]
        elif index == 2: self._right_sidebar_width = sizes[2]
                
    def _update_sidebar_visibility(self, index: int):
        current_page = self.stack.widget(index)
        needs_sidebar = getattr(current_page, 'needs_sidebars', False)
        
        if needs_sidebar:
            self.primary_sidebar.show()
            self.right_sidebar.show()
            self.splitter.setHandleWidth(3)
            self.splitter.setSizes([self._left_sidebar_width, 9999, self._right_sidebar_width])
        else:
            self.primary_sidebar.hide()
            self.right_sidebar.hide()
            self.splitter.setHandleWidth(0)   
            self.splitter.setSizes([0, 9999, 0])

    def _switch_page(self, index: int):
        if self.stack.currentIndex() == index: return
        self.stack.setCurrentIndex(index)
        self.primary_sidebar.setCurrentIndex(index)
        self._update_sidebar_visibility(index)

    def _on_normalization_required(self, original_path: str):
        from backend.indexing.indexing_service import IndexingService
        from PySide6.QtCore import QThread, Signal

        class NormalizationTask(QThread):
            finished = Signal(str)  # normalized_path
            error = Signal(str)

            def __init__(self, folder_path):
                super().__init__()
                self.folder_path = folder_path
                self.service = IndexingService()

            def run(self):
                try:
                    normalized = self.service.open_folder(self.folder_path)
                    self.finished.emit(normalized)
                except Exception as e:
                    self.error.emit(str(e))

        task = NormalizationTask(original_path)
        task.finished.connect(self._on_normalization_finished)
        task.error.connect(self._on_normalization_error)
        task.start()
        self._normalization_task = task

    def _on_normalization_finished(self, normalized_path: str):
        self.app_state.set_normalized_path(normalized_path)

    def _on_normalization_error(self, error_msg: str):
        QMessageBox.critical(self, "Ошибка нормализации", error_msg)
        # Возвращаемся в режим READ
        self.app_state.set_mode("read")            

    def _on_tab_changed(self, index: int):
        mode = "read" if index == 0 else "index"
        self.app_state.set_mode(mode) 
        
        self.viewer_page.set_mode(index)
        panel = self.viewer_page.get_current_panel()
        self.right_sidebar.set_active_panel(panel)
        if index == 1: 
            self.viewer_page.update_templates_combo()
        
    def _on_search_query(self, query: str):
        if not query:
            self.current_search_results = []
            self.title_bar.update_search_results(0, 0)
            self.viewer_page.viewer.view.clear_search_highlights()
            return

        results = []
        current_doc = None

        if self.stack.currentWidget() == self.viewer_page:
            try: current_doc = self.viewer_page.viewer.view.service.doc
            except AttributeError: pass

        if current_doc:
            results.extend(self.search_service.search_in_document(current_doc, query))
        
        # 2. Глобальный поиск если локально ничего не нашли
        working_path = self.app_state.state.working_path
        if not results and working_path and os.path.isdir(working_path):
            folder_results = self.search_service.search_in_folder(working_path, query)
            for file_path, matches in folder_results.items():
                for page_num, bbox in matches:
                    results.append(SearchResult(
                        file_path=file_path,
                        page_num=page_num,
                        bbox=bbox,
                        snippet=f"{Path(file_path).name} (Стр. {page_num + 1})"
                    ))
        
        self.current_search_results = results
        self.current_search_index = 0
        
        if not results:
            self.title_bar.update_search_results(0, 0)
            self.viewer_page.viewer.view.clear_search_highlights()
            return

        self._update_search_highlight()

    def _on_search_next(self):
        if not self.current_search_results: return
        self.current_search_index = (self.current_search_index + 1) % len(self.current_search_results)
        self._update_search_highlight()

    def _on_search_prev(self):
        if not self.current_search_results: return
        self.current_search_index = (self.current_search_index - 1) % len(self.current_search_results)
        self._update_search_highlight()

    def _update_search_highlight(self):
        if not self.current_search_results: return
        res = self.current_search_results[self.current_search_index]
        
        current_doc_name = None
        if self.stack.currentWidget() == self.viewer_page:
            try: current_doc_name = self.viewer_page.viewer.view.service.doc.name
            except AttributeError: pass
            
        if res.file_path != current_doc_name:
            self._handle_global_path(res.file_path)

        if self.stack.currentWidget() == self.viewer_page:
            self.viewer_page.viewer.view.go_to_page(res.page_num)

        self.title_bar.update_search_results(len(self.current_search_results), self.current_search_index)
        self.viewer_page.viewer.view.highlight_page_search_results(self.current_search_results, self.current_search_index)