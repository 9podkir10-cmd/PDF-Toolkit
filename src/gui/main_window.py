import os
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QMainWindow, QMessageBox,
    QSplitter, QStackedWidget, QVBoxLayout, QWidget, QApplication
)

from .bars.activity_bar import ActivityBar
from .bars.primary_sidebar import PrimarySidebar
from .bars.right_sidebar import RightSidebar
from .bars.title_bar import TitleBar
from .pages import DashboardPage, ScanPage, SettingsPage, ViewerPage
from .dialogs.export import ExportDialog
from .dialogs.split import SplitDialog
from backend.search.search_service import SearchService, SearchResult
from backend.search.semantic_search_service import SemanticSearchService
from backend.app_state import AppStateStore, AppState, SourceType

class IndexingWorker(QThread):
    indexing_done = Signal()
    error = Signal(str)

    def __init__(self, semantic_service, pdf_path):
        super().__init__()
        self.semantic_service = semantic_service
        self.pdf_path = pdf_path

    def run(self):
        try:
            self.semantic_service.index_document(self.pdf_path)
            self.finished.emit()
        except Exception as e:
            self.error.emit(str(e))

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint)
        self._left_sidebar_width = 250
        self._right_sidebar_width = 340
        self.search_service = SearchService()
        self.current_search_results = []
        self.app_state = AppStateStore()

        self.semantic_service = None
        try: self.semantic_service = SemanticSearchService()
        except RuntimeError as e: print(f"{e}")

        self._build_ui()
        self._connect_signals()
        self._update_sidebar_visibility(self.stack.currentIndex())
        self._on_mode_changed(0)

    def _connect_signals(self):
        self.app_state.state_changed.connect(self._on_state_changed)
        self.app_state.normalization_required.connect(self._on_normalization_required)
        self.title_bar.open_file_requested.connect(self._open_file_dialog)
        self.title_bar.open_folder_requested.connect(self._open_folder_dialog)
        self.title_bar.export_requested.connect(self._open_export_dialog)
        self.title_bar.split_requested.connect(self._open_split_dialog) 
        self.right_sidebar.search_query.connect(self._on_search_query)
        self.right_sidebar.result_selected.connect(self._on_result_selected)
        self.right_sidebar.search_cleared.connect(self._on_search_cleared) 
        self.primary_sidebar.file_double_clicked.connect(self._handle_global_path)
        self.title_bar.mode_changed.connect(self._on_mode_changed)
        self.settings_page.templates_changed.connect(self.viewer_page.update_templates_combo)
        self.find_shortcut = QShortcut(QKeySequence.Find, self)
        self.find_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self.find_shortcut.activated.connect(self._on_find_shortcut)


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
            if self.semantic_service:
                self._start_indexing(state.working_path)

    def _start_indexing(self, pdf_path: str):
        if hasattr(self, '_indexing_worker') and self._indexing_worker.isRunning():
            if self._indexing_worker.pdf_path == pdf_path:
                return
            self._indexing_worker.wait()
        self._indexing_worker = IndexingWorker(self.semantic_service, pdf_path)
        self._indexing_worker.indexing_done.connect(lambda: print("Индексация завершена"))
        self._indexing_worker.error.connect(lambda e: print(f"Ошибка индексации: {e}"))
        self._indexing_worker.start()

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
        self.app_state.set_mode("read")            

    def _on_mode_changed(self, index: int):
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
            self.right_sidebar.show_search_results([])
            self.viewer_page.viewer.view.clear_search_highlights()
            return

        QApplication.setOverrideCursor(Qt.WaitCursor) 
        try:
            working_path = self.app_state.state.working_path
            exact_results = []
            semantic_results = []

            current_doc = None
            if self.stack.currentWidget() == self.viewer_page:
                try:
                    current_doc = self.viewer_page.viewer.view.service.doc
                except AttributeError:
                    pass
            if current_doc:
                exact_results = self.search_service.search_in_document(current_doc, query)

            if self.semantic_service and working_path:
                try:
                    sem_chunks = self.semantic_service.search(query, pdf_path=working_path)
                    for chunk in sem_chunks:
                        semantic_results.append(SearchResult(
                            file_path=chunk["file_path"],
                            page_num=chunk["page"] - 1,
                            bbox=chunk.get("bbox") or (0, 0, 1, 1),
                            snippet=chunk["text"][:200].replace("\n", " "),
                        ))
                except RuntimeError: pass
                except Exception as e: print(f"{e}")

            fused = self._rrf_fuse_weighted(
                exact_results, semantic_results, w_exact=0.9, w_sem=0.1, exact_match_boost=2
            )
            self.current_search_results = fused
            self.current_search_index = 0

            if not fused:
                self.right_sidebar.show_search_results([])
                self.viewer_page.viewer.view.clear_search_highlights()
                return

            self.right_sidebar.show_search_results(fused, query)
            self._update_search_highlight()
            
        finally:
            QApplication.restoreOverrideCursor()

    def _rrf_fuse_weighted(
        self,
        exact: list[SearchResult],
        semantic: list[SearchResult],
        w_exact: float,   # вес для точного поиска
        w_sem: float,     # вес для семантики
        k: int = 60,
        exact_match_boost: float = 2.0
    ) -> list[SearchResult]:
        scores = {}
        items = {}

        for rank, res in enumerate(exact, start=1):
            key = (res.file_path, res.page_num, res.bbox)
            rrf_score = w_exact / (k + rank)
            scores[key] = scores.get(key, 0.0) + rrf_score * exact_match_boost
            items[key] = res

        for rank, res in enumerate(semantic, start=1):
            key = (res.file_path, res.page_num, res.bbox)
            rrf_score = w_sem / (k + rank)
            scores[key] = scores.get(key, 0.0) + rrf_score
            items[key] = res

        sorted_keys = sorted(scores, key=scores.get, reverse=True)
        return [items[key] for key in sorted_keys]

    def _on_search_cleared(self):
        self.current_search_results = []
        if self.stack.currentWidget() == self.viewer_page:
            self.viewer_page.viewer.view.clear_search_highlights()

    def _on_result_selected(self, index: int):
        if 0 <= index < len(self.current_search_results):
            self.current_search_index = index
            self._update_search_highlight()

    def _update_search_highlight(self):
        if not self.current_search_results:
            return
        res = self.current_search_results[self.current_search_index]

        current_doc_name = None
        if self.stack.currentWidget() == self.viewer_page:
            try:
                current_doc_name = self.viewer_page.viewer.view.service.doc.name
            except AttributeError:
                pass

        if res.file_path != current_doc_name:
            self._handle_global_path(res.file_path)

        if self.stack.currentWidget() == self.viewer_page:
            self.viewer_page.viewer.view.go_to_page(res.page_num)

        self.viewer_page.viewer.view.highlight_page_search_results(
            self.current_search_results, self.current_search_index
        )
        
    def _on_find_shortcut(self):
        if not self.right_sidebar.isVisible():
            return

        selected_text = ""
        if self.stack.currentWidget() == self.viewer_page:
            raw_text = self.viewer_page.viewer.view.get_selected_text()
            selected_text = " ".join(raw_text.split())

        self.right_sidebar.focus_search(selected_text)
