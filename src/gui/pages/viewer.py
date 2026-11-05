from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QMessageBox,
    QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

from backend.config import get_config_service
from backend.indexing.models import OCRSession, RecognizedZone, Region
from backend.indexing.indexing_service import IndexingService
from backend.structure import preview_structure, structure_pdfs
from gui.widgets.pdf_viewer import BasePDFViewer
from gui.widgets.viewer_controller import ViewerController

class OCRTask(QThread):
    finished = Signal(list)  # list[RecognizedZone]
    error = Signal(str)

    def __init__(self, indexing_service: IndexingService, pdf_path: str, regions: list[Region]):
        super().__init__()
        self.indexing_service = indexing_service
        self.pdf_path = pdf_path
        self.regions = regions

    def run(self):
        try:
            results = self.indexing_service.process_ocr(self.pdf_path, self.regions)
            self.finished.emit(results)
        except Exception as e:
            self.error.emit(str(e))


class ViewerPage(QWidget):
    path_changed = Signal(str)
    
    def __init__(self):
        super().__init__()
        self.current_path = ""
        self.session = OCRSession() 
        self._ocr_thread = None
        self.tools_panel = None

        self.indexing_service = IndexingService()
        self.config_service = get_config_service()

        self._build_ui()
        self._connect_signals()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        self.viewer = BasePDFViewer()       
        self.viewer_controller = ViewerController(self.viewer)
        
        layout.addWidget(self.viewer)

    def bind_tools_panel(self, panel):
        self.tools_panel = panel
        self.tools_panel.ocr_requested.connect(self._run_ocr)
        self.tools_panel.clear_requested.connect(self._undo_selection)
        self.tools_panel.apply_requested.connect(self._apply_action)
        self.tools_panel.template_changed.connect(self._on_template_changed)
        self.update_templates_combo()

    def set_mode(self, index: int):
        if index == 0:
            self.viewer_controller.set_mode("read")
        else:
            self.viewer_controller.set_mode("index")

    def _connect_signals(self):
        self.viewer_controller.index_tool.region_drawn.connect(self._on_rect_selected)
        self.viewer_controller.index_tool.lock_toggled.connect(self._on_lock_toggled)      
        self.viewer.view.page_changed.connect(self._update_view_rects)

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
    def open_file(self, file_path: str):
        if self.session.input_mode == "file" and self.session.pdf_path == file_path: return
        self.current_path = file_path
        self._on_path_changed(file_path)

    def open_folder(self, folder_path: str):
        if not folder_path:
            return

        if self.session.input_mode == "folder" and self.session.manifest_path:
            current_folder = str(Path(self.session.manifest_path).parent)
            if current_folder == folder_path:
                return

        try:
            self.session, normalized_path = self.indexing_service.open_folder(folder_path)
        except (RuntimeError, FileNotFoundError, ValueError) as e:
            QMessageBox.critical(self, "Ошибка", str(e))
            return

        self.current_path = normalized_path
        self.path_changed.emit(normalized_path)
        self._load_pdf(self.session.pdf_path)

    def _load_pdf(self, pdf_path):
        if not pdf_path: return
        if self.session.pdf_path == pdf_path and self.session.zones: return 
        self.session.pdf_path = pdf_path
        self.session.zones = []
        self.viewer.load_pdf(pdf_path)

        if self.tools_panel:
            self.tools_panel.set_zones_count(0)
            self.tools_panel.set_result_text(f"PDF загружен:\n{pdf_path}")
            self.tools_panel.set_filename(Path(pdf_path).stem)
            self.tools_panel.ocr_button.setEnabled(False)

        self._update_view_rects()

        if self.session.locked and self.session.locked_zones:
            self.session.zones.clear()
            current_page = self.viewer.current_page() + 1 
            for r in self.session.locked_zones:
                new_region = Region(page=current_page, x=r.x, y=r.y, w=r.w, h=r.h)
                self.session.zones.append(RecognizedZone(region=new_region))
            
            self._update_view_rects()
            if self.tools_panel:
                self.tools_panel.set_zones_count(len(self.session.zones))
            self._run_ocr()

    def _on_path_changed(self, path: str):
        if not path.strip(): return
        p = Path(path)

        if p.is_file():
            if self.session.input_mode == "file" and self.session.pdf_path == str(p): return
            self.session = self.indexing_service.open_file(path)

            if not self.session.record_id and self.tools_panel:
                self.tools_panel.set_result_text(
                    f"Запись для файла {p.name} не найдена в манифесте.\n"
                    "Переименование и обновление манифеста будут недоступны."
                )
            
            self._load_pdf(self.session.pdf_path)
            return

        if p.is_dir():
            self.open_folder(str(p))

    # ---------- Выделение областей ----------
    def _on_rect_selected(self, region: Region):
        self.session.zones.append(RecognizedZone(region=region))
        count = len(self.session.zones)
        
        if self.tools_panel:
            self.tools_panel.set_zones_count(count)
            self.tools_panel.append_result_text(f"zone{count-1}: {region}")
            
        self._update_view_rects()
        
        if self.tools_panel and self.tools_panel.is_auto_ocr_checked():
            self._run_ocr()

    def _undo_selection(self):
        if not self.session.zones: return
        self.viewer_controller.index_tool.remove_last_rect()
        self.session.zones.pop()
        
        if self.tools_panel:
            self.tools_panel.set_zones_count(len(self.session.zones))
        self._refresh_result_text()
        self._update_view_rects()
        
    def _on_lock_toggled(self, locked):
        self.session.locked = locked
        if locked:
            self.session.locked_zones = [z.region for z in self.session.zones]
        else:
            self.session.locked_zones = []
            self.viewer.view.setFocus()
            
    def _update_view_rects(self):
        if not hasattr(self, 'viewer') or not self.viewer: return
        current_page = self.viewer.current_page()
        filtered_regions = [z.region for z in self.session.zones if z.region.page == current_page + 1]
        self.viewer_controller.index_tool.set_rects(filtered_regions)

    def _refresh_result_text(self):
        if not self.tools_panel: return
        self.tools_panel.set_result_text("")
        for idx, zone in enumerate(self.session.zones):
            display_text = zone.text if zone.text else zone.region
            self.tools_panel.append_result_text(f"{{zone{idx}}} {display_text}")

    # ---------- OCR ----------
    def _run_ocr(self):
        if self._ocr_thread and self._ocr_thread.isRunning(): return
        if not self.session.pdf_path or not self.session.zones:
            QMessageBox.warning(self, "Ошибка", "Не выбран PDF или не выделена область.")
            return

        config = self.config_service.get_config()
        self.indexing_service.enable_storage(
            enabled=config.ocr_storage_enabled, 
            storage_path=Path("ocr_storage")
        )
        
        self.indexing_service.reload_ocr_config()
        
        regions = [z.region for z in self.session.zones]
        
        self._ocr_thread = OCRTask(self.indexing_service, self.session.pdf_path, regions)
        self._ocr_thread.finished.connect(self._on_ocr_finished)
        self._ocr_thread.error.connect(self._on_ocr_error)
        
        if self.tools_panel:
            self.tools_panel.set_ocr_running(True)
        
        self._ocr_thread.start()

    def _on_ocr_finished(self, results: list[RecognizedZone]):
        if self.tools_panel:
            self.tools_panel.set_ocr_running(False)
            
        if not results: return

        self.session.zones = results
        
        if self.tools_panel:
            self.tools_panel.set_result_text("")
            for idx, zone in enumerate(results):
                self.tools_panel.append_result_text(f"{{zone{idx}}} {zone.text}")
            self.tools_panel.set_zones_count(len(results))

    def _on_ocr_error(self, message):
        if self.tools_panel:
            self.tools_panel.set_ocr_running(False)
        QMessageBox.critical(self, "Ошибка OCR", message)

    # ---------- Применение и шаблоны ----------
    def update_templates_combo(self):
        self.config_service.reload()  
        templates = self.config_service.get_templates()
        selected_idx = self.config_service.get_selected_template_index()
        if self.tools_panel:
            self.tools_panel.update_templates(templates, selected_idx)

    def _on_template_changed(self, data_idx):
        self.config_service.set_selected_template_index(data_idx)

    def _apply_action(self):
        if not self.session.pdf_path or not self.tools_panel: 
            return

        if hasattr(self.viewer, 'close_document'):
            self.viewer.close_document()

        current_text = self.tools_panel.get_result_text()
        manual_name = self.tools_panel.get_filename()

        selected_idx = self.config_service.get_selected_template_index()
        pattern, structure_pattern = None, None
        if selected_idx >= 0:
            templates = self.config_service.get_templates()
            if selected_idx < len(templates):
                pattern = templates[selected_idx].pattern
                structure_pattern = templates[selected_idx].structure
            else:
                self.config_service.set_selected_template_index(-1)

        manifest_path = Path(self.session.manifest_path) if self.session.manifest_path else None

        try:
            next_pdf_path, is_finished = self.indexing_service.apply_action(
                session=self.session,
                current_text=current_text,
                manual_name=manual_name,
                template_pattern=pattern,
                structure_pattern=structure_pattern,
                manifest_path=manifest_path
            )
            
            self.path_changed.emit(self.session.pdf_path)
            
        except ValueError as e:
            QMessageBox.warning(self, "Внимание", str(e))
            return
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось применить изменения:\n{e}")
            return

        if self.session.input_mode == "folder":
            if not is_finished and next_pdf_path:
                self._load_pdf(str(next_pdf_path))
            else:
                self._finish_folder_processing()

    def _finish_folder_processing(self):
        folder_path = self.current_path.strip()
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
            tree = preview_structure(Path(folder_path))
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
                pending_ids = self.session.queue_ids
                res = structure_pdfs(Path(folder_path), pending_ids)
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
        self.session = OCRSession()
        self.current_path = ""
        self.path_changed.emit("")

        if hasattr(self.viewer, "close_document"): 
            self.viewer.close_document()

        self.viewer_controller.index_tool.clear_rects()
        
        if self.tools_panel:
            self.tools_panel.set_result_text("")
            self.tools_panel.set_zones_count(0)
            self.tools_panel.set_filename("")
            self.tools_panel.ocr_button.setEnabled(False)