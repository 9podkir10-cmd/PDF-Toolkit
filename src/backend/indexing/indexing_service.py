from pathlib import Path

from backend.clear_path import DirectoryNormalizer
from backend.manifest import get_manifest_service
from backend.manifest.utils import find_manifest
from backend.indexing.models import OCRSession, Region, RecognizedZone
from backend.indexing.queue_service import PDFQueueService
from backend.indexing.ocr_engine import OCREngine
from backend.indexing.file_workflow import RenameUpdateRecord


class IndexingService:

    def __init__(self):
        self.ocr_engine = OCREngine()
        self.file_workflow = RenameUpdateRecord()

    def open_folder(self, folder_path: str) -> tuple[OCRSession, str]:
        try:
            normalizer = DirectoryNormalizer(folder_path)
            normalizer.normalize_structure()
        except Exception as e:
            raise RuntimeError(f"Ошибка нормализации: {e}")

        orig_path = Path(folder_path)
        normalized_path = orig_path.with_name(orig_path.name + "_hardlink")
        if not normalized_path.exists():
            normalized_path = orig_path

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

        session = OCRSession(
            input_mode="folder",
            pdf_path=str(pdf_path),
            manifest_path=str(manifest_path),
            record_id=first_id,
            queue_ids=pending_ids,
            current_index=0
        )
        
        return session, str(normalized_path)

    def open_file(self, file_path: str) -> OCRSession:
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

        return OCRSession(
            input_mode="file",
            pdf_path=str(p),
            manifest_path=manifest_path_str,
            record_id=record_id,
            queue_ids=[],
            current_index=-1
        )


    def enable_storage(self, enabled: bool, storage_path: Path):
        self.ocr_engine.enable_storage(enabled, storage_path)

    def process_ocr(self, pdf_path: str, regions: list[Region]) -> list[RecognizedZone]:
        return self.ocr_engine.process_regions(pdf_path, regions)

    def reload_ocr_config(self):
        self.ocr_engine.recognizer.reload_from_config()

    def apply_action(
        self,
        session: OCRSession,
        current_text: str,
        manual_name: str,
        template_pattern: str | None,
        structure_pattern: str | None,
        manifest_path: Path | None
    ) -> tuple[Path, Path | None, bool]:
        return self.file_workflow.process_apply_action(
            session=session,
            current_text=current_text,
            manual_name=manual_name,
            template_pattern=template_pattern,
            structure_pattern=structure_pattern,
            ocr_engine=self.ocr_engine,
            manifest_path=manifest_path
        )