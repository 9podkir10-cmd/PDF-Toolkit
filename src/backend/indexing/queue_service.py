from pathlib import Path

from backend.manifest import get_manifest_service


class PDFQueueService:
    @staticmethod
    def get_pending(folder: Path) -> list[str]:
        """Возвращает список record_id файлов, которые ещё не распознаны."""
        base = Path(folder)
        manifest_path = base / "manifest.json"
        service = get_manifest_service(str(manifest_path))
        manifest = service.load()
        if manifest is None:
            return []

        pending_ids = []
        for record_id, record in manifest.records.items():
            if record.deduplication.is_duplicate:
                continue
            if not record.ocr.is_recognized:
                file_path = base / record.filename
                if file_path.exists():
                    pending_ids.append(record_id)
        return pending_ids

    @staticmethod
    def get_next_file(session, manifest_service) -> tuple[Path | None, bool]:
        """Ищет следующий файл в очереди. Возвращает (путь_к_следующему_файлу, is_finished).
        Обновляет session.current_index и session.record_id.
        """
        if session.input_mode != "folder" or not manifest_service:
            return None, True

        session.current_index += 1
        
        if session.current_index >= len(session.queue_ids):
            return None, True

        next_id = session.queue_ids[session.current_index]
        session.record_id = next_id

        record = manifest_service.get_record(next_id)
        if record:
            next_pdf_path = Path(session.manifest_path).parent / record.filename
            
            session.pdf_path = str(next_pdf_path)
            session.zones = []  
            
            return next_pdf_path, False
        else:
            print(f"⚠️ Запись с ID {next_id} не найдена в манифесте")
            return None, True