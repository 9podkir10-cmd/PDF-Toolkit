from pathlib import Path

from backend.config import get_config_service
from backend.indexing.clear_path import DirectoryNormalizer
from backend.indexing.file_workflow import RenameUpdateRecord
from backend.indexing.indexing_models import OCRSession, RecognizedZone, Region
from backend.indexing.ocr_engine import OCREngine
from backend.indexing.queue_service import PDFQueueService
from backend.indexing.structure import preview_structure, structure_pdfs
from backend.manifest import find_manifest, get_manifest_service


class IndexingService:
    def __init__(self):
        self.ocr_engine = OCREngine()
        self.file_workflow = RenameUpdateRecord()
        self.config_service = get_config_service()
        self._session = OCRSession()

    def open_folder(self, folder_path: str) -> str:
        path = Path(folder_path)

        # 1. Если папка уже нормализована (заканчивается на _hardlink и есть манифест) —
        #    пропускаем нормализацию и просто загружаем сессию.
        if path.name.endswith("_hardlink") and (path / "manifest.json").exists():
            return self._load_existing_session(path)

        # 2. Иначе — запускаем нормализацию
        try:
            normalizer = DirectoryNormalizer(folder_path)
            normalizer.normalize_structure()
        except Exception as e:
            raise RuntimeError(f"Ошибка нормализации: {e}")

        # 3. Определяем путь к нормализованной папке
        normalized_path = path.with_name(path.name + "_hardlink")
        if not normalized_path.exists():
            normalized_path = path

        return self._load_existing_session(normalized_path)

    def _load_existing_session(self, normalized_path: Path) -> str:
        """Загружает сессию из уже нормализованной папки (без нормализации)."""
        manifest_path = normalized_path / "manifest.json"
        if not manifest_path.exists():
            raise FileNotFoundError(f"Манифест не найден: {manifest_path}")

        pending_ids = PDFQueueService.get_pending(normalized_path)
        if not pending_ids:
            raise ValueError("Все PDF уже распознаны или папка пуста.")

        first_id = pending_ids[0]
        service = get_manifest_service(str(manifest_path))
        manifest = service.load()

        if manifest is None:
            raise RuntimeError("Не удалось загрузить манифест")

        record = service.get_record(first_id)
        if record is None:
            raise RuntimeError(f"Запись с ID {first_id} не найдена.")

        pdf_path = normalized_path / record.filename
        if not pdf_path.exists():
            raise FileNotFoundError(f"Файл не найден: {pdf_path}")

        self._session = OCRSession(
            input_mode="folder",
            pdf_path=str(pdf_path),
            manifest_path=str(manifest_path),
            record_id=first_id,
            queue_ids=pending_ids,
            current_index=0,
        )
        return str(normalized_path)
    
    def get_structure_preview(self, folder_path: str) -> str:
        return preview_structure(Path(folder_path))

    def apply_structure(self, folder_path: str, pending_ids: list[str]) -> dict:
        return structure_pdfs(Path(folder_path), pending_ids)

    def open_file(self, file_path: str) -> str:
        p = Path(file_path)
        manifest_path = find_manifest(p)
        record_id = None
        manifest_path_str = None

        if manifest_path:
            service = get_manifest_service(str(manifest_path))
            manifest_data = service.load()
            if manifest_data is not None:
                for rec_id, rec in manifest_data.records.items():
                    if rec.filename == p.name:
                        record_id = rec_id
                        manifest_path_str = str(manifest_path)
                        break

        self._session = OCRSession(
            input_mode="file", pdf_path=str(p), manifest_path=manifest_path_str,
            record_id=record_id, queue_ids=[], current_index=-1
        )
        return str(p)


    def enable_storage(self, enabled: bool, storage_path: Path):
        self.ocr_engine.enable_storage(enabled, storage_path)

    def process_ocr(self) -> list[RecognizedZone]:
        if not self._session.pdf_path:
            return []
            
        regions = [z.region for z in self._session.zones]
        return self.ocr_engine.process_regions(self._session.pdf_path, regions)

    def reload_ocr_config(self):
        self.ocr_engine.recognizer.reload_from_config()

    def apply_action(self, current_text: str, manual_name: str, template_pattern: str | None, structure_pattern: str | None) -> tuple[Path | None, bool]:
        manifest_path = Path(self._session.manifest_path) if self._session.manifest_path else None
        
        next_pdf_path, is_finished = self.file_workflow.process_apply_action(
            session=self._session,
            current_text=current_text, manual_name=manual_name,
            template_pattern=template_pattern, structure_pattern=structure_pattern,
            ocr_engine=self.ocr_engine, manifest_path=manifest_path
        )
        return next_pdf_path, is_finished
        
    # ГЕТТЕРЫ 
    def get_session_pdf_path(self) -> str | None:
        return self._session.pdf_path

    def get_manifest_path(self) -> str | None:
        return self._session.manifest_path

    def is_folder_mode(self) -> bool:
        return self._session.input_mode == "folder"

    def get_queue_ids(self) -> list[str]:
        return self._session.queue_ids

    def get_zones_count(self) -> int:
        return len(self._session.zones)

    def get_zones_for_page(self, page_num: int) -> list[Region]:
        return [z.region for z in self._session.zones if z.region.page == page_num]

    def get_zones_text_for_ui(self) -> list[str]:
        return [f"{{zone{i}}} {z.text or z.region}" for i, z in enumerate(self._session.zones)]

    def get_ocr_regions(self) -> list[Region]:
        return [z.region for z in self._session.zones]

    def is_locked(self) -> bool:
        return self._session.locked

    def get_locked_zones(self) -> list[Region]:
        return self._session.locked_zones
    
    # УПРАВЛЕНИЕ СОСТОЯНИЕМ
    def reset(self):
        self._session = OCRSession()

    def add_zone(self, region: Region) -> int:
        self._session.zones.append(RecognizedZone(region=region))
        return len(self._session.zones)

    def remove_last_zone(self) -> int:
        if self._session.zones:
            self._session.zones.pop()
        return len(self._session.zones)

    def set_locked(self, locked: bool):
        self._session.locked = locked
        if locked:
            self._session.locked_zones = [z.region for z in self._session.zones]
        else:
            self._session.locked_zones = []

    def restore_locked_zones(self, current_page: int):
        self._session.zones.clear()
        for r in self._session.locked_zones:
            new_region = Region(page=current_page, x=r.x, y=r.y, w=r.w, h=r.h)
            self._session.zones.append(RecognizedZone(region=new_region))

    def apply_ocr_results(self, results: list[RecognizedZone]):
        self._session.zones = results

    def update_zone_text(self, idx: int, new_text: str):
        if 0 <= idx < len(self._session.zones):
            self._session.zones[idx].text = new_text
            if self._session.zones[idx].storage_id:
                self.ocr_engine.update_zone_text(self._session.zones[idx].storage_id, new_text)

    # settings
    def get_templates(self):
        self.config_service.reload()
        return self.config_service.get_templates()

    def get_selected_template_index(self) -> int:
        return self.config_service.get_selected_template_index()

    def set_selected_template_index(self, idx: int):
        self.config_service.set_selected_template_index(idx)

    def is_ocr_storage_enabled(self) -> bool:
        return self.config_service.get_config().ocr_storage_enabled