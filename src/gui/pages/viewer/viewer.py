from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel,
    QMessageBox, QPlainTextEdit,
    QPushButton, QVBoxLayout, QWidget,
)

from backend.barcodes import find_pdf_files
from backend.app_state import AppStateStore, AppState, SourceType
from gui.pages.viewer.widgets.pdf_viewer import BasePDFViewer

from .index_mode.index_controller import IndexModeController
from .read_mode.read_controller import ReadModeController


class OCRTask(QThread):
    finished = Signal(list)  # list[RecognizedZone]
    error = Signal(str)

    def __init__(self, indexing_service):
        super().__init__()
        self.indexing_service = indexing_service 

    def run(self):
        try:
            results = self.indexing_service.process_ocr()
            self.finished.emit(results)
        except Exception as e:
            self.error.emit(str(e))


class ViewerPage(QWidget):
    needs_sidebars = True
    
    def __init__(self):
        super().__init__()
        self._ocr_thread = None
        self.current_mode = None

        self.app_state = AppStateStore()
        self._build_ui()
        self._connect_signals()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        self.viewer = BasePDFViewer()       
        
        self.read_mode = ReadModeController(self.viewer)
        self.index_mode = IndexModeController(self.viewer)
        
        layout.addWidget(self.viewer)

    def set_mode(self, index: int):
        if self.current_mode:
            self.current_mode.deactivate()
            
        self.viewer.btn_select.setChecked(True)
        self.viewer.view.set_mode("select")

        if index == 0:
            self.current_mode = self.read_mode
        else:
            self.current_mode = self.index_mode
            
        self.current_mode.activate()

    def get_current_panel(self):
        if self.current_mode:
            return self.current_mode.get_panel()
        return None
    
    def _on_toolbar_mode_changed(self, button_id: int):
        if self.current_mode == self.index_mode:
            self.index_mode.on_toolbar_mode_changed(button_id)

        elif self.current_mode == self.read_mode:
            self.read_mode.on_toolbar_mode_changed(button_id)
    
    def _connect_signals(self):
        self.app_state.state_changed.connect(self._on_state_changed)
        self.index_mode.region_drawn.connect(self._on_rect_selected)
        self.index_mode.lock_toggled.connect(self._on_lock_toggled)
        self.index_mode.ocr_requested.connect(self._run_ocr)
        self.index_mode.clear_requested.connect(self._undo_selection)
        self.index_mode.apply_requested.connect(self._apply_action)
        self.index_mode.template_changed.connect(self._on_template_changed)
        
        self.viewer.view.page_changed.connect(self._update_view_rects)
        self.viewer.toolbar_mode_changed.connect(self._on_toolbar_mode_changed)

        self.apply_shortcut = QShortcut(QKeySequence("Return"), self)
        self.apply_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.apply_shortcut.activated.connect(self._apply_action)
        
        self.apply_shortcut_numpad = QShortcut(QKeySequence("Enter"), self)
        self.apply_shortcut_numpad.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.apply_shortcut_numpad.activated.connect(self._apply_action)
        
        self.clear_shortcut = QShortcut(QKeySequence("Esc"), self)
        self.clear_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.clear_shortcut.activated.connect(self._undo_selection)

    # ---------- Навигация и загрузка ----------
    def _on_state_changed(self, state: AppState):
        if not state.working_path:
            self._reset_state()
            return

        if state.type == SourceType.FILE:
            # Открытие отдельного файла
            if self.index_mode.indexing_service.get_session_pdf_path() != state.working_path:
                self.index_mode.indexing_service.open_file(state.working_path)
                self._load_pdf(self.index_mode.indexing_service.get_session_pdf_path())
        
        elif state.type == SourceType.FOLDER:
            # Если папка уже нормализована (режим Индексации)
            if state.working_path.endswith("_hardlink"):
                try:
                    self.index_mode.indexing_service.open_folder(state.working_path)
                    pdf_path = self.index_mode.indexing_service.get_session_pdf_path()
                    if pdf_path:
                        self._load_pdf(pdf_path)
                except Exception as e:
                    QMessageBox.critical(self, "Ошибка", str(e))
            else:
                # Если это сырая папка (режим Чтения) - просто открываем первый файл
                pdf_files = find_pdf_files(state.working_path)
                if pdf_files:
                    self._load_pdf(pdf_files[0])
                else:
                    self.viewer.close_document()
                    QMessageBox.information(self, "Нет файлов", "В выбранной папке нет PDF файлов.")

    def load_pdf_from_state(self, pdf_path: str):
        if self.index_mode.indexing_service.get_session_pdf_path() == pdf_path:
            return
        self._load_pdf(pdf_path)

    def _load_pdf(self, pdf_path):
        if not pdf_path: return

        self.index_mode.index_tool.clear_rects()
        self.viewer.load_pdf(pdf_path)

        if self.index_mode.panel:
            self.index_mode.panel.set_zones_count(0)
            self.index_mode.panel.set_result_text(f"PDF загружен:\n{pdf_path}")
            self.index_mode.panel.set_filename(Path(pdf_path).stem)
            self.index_mode.panel.ocr_button.setEnabled(False)

        if self.index_mode.indexing_service.is_locked() and self.index_mode.indexing_service.get_locked_zones():
            current_page = self.viewer.current_page() + 1
            self.index_mode.indexing_service.restore_locked_zones(current_page)
            self._update_view_rects()
            if self.index_mode.panel:
                self.index_mode.panel.set_zones_count(self.index_mode.indexing_service.get_zones_count())
            self._run_ocr()

    # ---------- Выделение областей ----------
    def _on_rect_selected(self, region):
        count = self.index_mode.indexing_service.add_zone(region)
        
        if self.index_mode.panel:
            self.index_mode.panel.set_zones_count(count)
            self.index_mode.panel.append_result_text(f"zone{count-1}: {region}")
            
        self._update_view_rects()
        
        if self.index_mode.panel and self.index_mode.panel.is_auto_ocr_checked():
            self._run_ocr()

    def _undo_selection(self):
        count = self.index_mode.indexing_service.remove_last_zone()
        if self.index_mode.panel:
            self.index_mode.panel.set_zones_count(count)
        self._refresh_result_text()
        self._update_view_rects()
        
    def _on_lock_toggled(self, locked):
        self.index_mode.indexing_service.set_locked(locked)
        if not locked:
            self.viewer.view.setFocus()
            
    def _update_view_rects(self):
        if not hasattr(self, 'viewer') or not self.viewer: return
        current_page = self.viewer.current_page() + 1
        regions = self.index_mode.indexing_service.get_zones_for_page(current_page)
        self.index_mode.index_tool.set_rects(regions)

    def _refresh_result_text(self):
        if not self.index_mode.panel: return
        self.index_mode.panel.set_result_text("")
        for text in self.index_mode.indexing_service.get_zones_text_for_ui():
            self.index_mode.panel.append_result_text(text)

    # ---------- OCR ----------
    def _run_ocr(self):
        if self._ocr_thread and self._ocr_thread.isRunning(): return
        if not self.index_mode.indexing_service.get_session_pdf_path() or self.index_mode.indexing_service.get_zones_count() == 0:
            QMessageBox.warning(self, "Ошибка", "Не выбран PDF или не выделена область.")
            return

        enabled = self.index_mode.indexing_service.is_ocr_storage_enabled()
        self.index_mode.indexing_service.enable_storage(enabled=enabled, storage_path=Path("ocr_storage"))
        self.index_mode.indexing_service.reload_ocr_config()
        
        self._ocr_thread = OCRTask(self.index_mode.indexing_service)
        self._ocr_thread.finished.connect(self._on_ocr_finished)
        self._ocr_thread.error.connect(self._on_ocr_error)
        
        if self.index_mode.panel:
            self.index_mode.panel.set_ocr_running(True)
        self._ocr_thread.start()

    def _on_ocr_finished(self, results):
        if self.index_mode.panel:
            self.index_mode.panel.set_ocr_running(False)
        if not results: return

        self.index_mode.indexing_service.apply_ocr_results(results)
        if self.index_mode.panel:
            self.index_mode.panel.set_result_text("")
            for text in self.index_mode.indexing_service.get_zones_text_for_ui():
                self.index_mode.panel.append_result_text(text)
            self.index_mode.panel.set_zones_count(self.index_mode.indexing_service.get_zones_count())

    def _on_ocr_error(self, message):
        if self.index_mode.panel:
            self.index_mode.panel.set_ocr_running(False)
        QMessageBox.critical(self, "Ошибка OCR", message)

    # ---------- Применение и шаблоны ----------
    def update_templates_combo(self):
        templates = self.index_mode.indexing_service.get_templates()
        selected_idx = self.index_mode.indexing_service.get_selected_template_index()
        if self.index_mode.panel:
            self.index_mode.panel.update_templates(templates, selected_idx)

    def _on_template_changed(self, data_idx):
        self.index_mode.indexing_service.set_selected_template_index(data_idx)

    def _apply_action(self):
        if not self.index_mode.indexing_service.get_session_pdf_path() or not self.index_mode.panel: 
            return

        if hasattr(self.viewer, 'close_document'):
            self.viewer.close_document()

        current_text = self.index_mode.panel.get_result_text()
        manual_name = self.index_mode.panel.get_filename()

        selected_idx = self.index_mode.indexing_service.get_selected_template_index()
        pattern, structure_pattern = None, None
        if selected_idx >= 0:
            templates = self.index_mode.indexing_service.get_templates()
            if selected_idx < len(templates):
                pattern = templates[selected_idx].pattern
                structure_pattern = templates[selected_idx].structure
            else:
                self.index_mode.indexing_service.set_selected_template_index(-1)

        try:
            next_pdf_path, is_finished = self.index_mode.indexing_service.apply_action(
                current_text=current_text,
                manual_name=manual_name,
                template_pattern=pattern,
                structure_pattern=structure_pattern
            )
        except ValueError as e:
            QMessageBox.warning(self, "Внимание", str(e))
            return
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось применить изменения:\n{e}")
            return

        if self.index_mode.indexing_service.is_folder_mode():
            if not is_finished and next_pdf_path:
                self._load_pdf(str(next_pdf_path))
            else:
                self._finish_folder_processing()

    def _finish_folder_processing(self):
        folder_path = self.app_state.state.original_path or ""
        if not folder_path or not Path(folder_path).exists():
            self._reset_state()
            QMessageBox.information(self, "Готово", "Все PDF обработаны")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Предпросмотр структуры")
        dialog.setMinimumSize(600, 400)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Будет создана следующая структура папок:"))
        text_edit = QPlainTextEdit()
        text_edit.setReadOnly(True)
        layout.addWidget(text_edit)

        try:
            tree = self.index_mode.indexing_service.get_structure_preview(folder_path)
            text_edit.setPlainText(tree)
        except Exception as e:
            text_edit.setPlainText(f"Ошибка получения структуры: {e!s}")

        btn_layout = QHBoxLayout()
        ok_btn = QPushButton("Структуризировать")
        cancel_btn = QPushButton("Пропустить")
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)
        ok_btn.clicked.connect(dialog.accept)
        cancel_btn.clicked.connect(dialog.reject)

        if dialog.exec() == QDialog.Accepted:
            try:
                pending_ids = self.index_mode.indexing_service.get_queue_ids() 
                res = self.index_mode.indexing_service.apply_structure(folder_path, pending_ids)
                if "error" in res:
                    QMessageBox.critical(self, "Ошибка структуризации", res["error"])
                else:
                    QMessageBox.information(
                        self, "Структуризация завершена",
                        f"Перемещено файлов: {res['moved']}\nОшибок: {res['errors']}"
                    )
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", str(e))
        else:
            QMessageBox.information(self, "Пропущено", "Структуризация не выполнена.")

        self._reset_state()
        QMessageBox.information(self, "Готово", "Все PDF обработаны")            

    def _reset_state(self):
        self.index_mode.indexing_service.reset()

        if hasattr(self.viewer, "close_document"): 
            self.viewer.close_document()

        self.index_mode.index_tool.clear_rects()
        
        if self.index_mode.panel:
            self.index_mode.panel.set_result_text("")
            self.index_mode.panel.set_zones_count(0)
            self.index_mode.panel.set_filename("")
            self.index_mode.panel.ocr_button.setEnabled(False)