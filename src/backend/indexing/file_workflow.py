import re
from pathlib import Path

from backend.manifest import get_manifest_service
from backend.indexing.queue_service import PDFQueueService 


class RenameUpdateRecord:
    def __init__(self):
        pass

    def _render_template(self, template: str, zone_texts: list[str]) -> str:
        for i, text in enumerate(zone_texts):
            template = template.replace(f"{{zone{i}}}", text)
        return template

    def apply_rename(self, pdf_path: Path, zone_texts: list[str], template_pattern: str | None, manual_name: str) -> Path:
        if template_pattern is not None:
            placeholders = re.findall(r'\{zone(\d+)\}', template_pattern)
            if placeholders and not zone_texts:
                raise ValueError("Нет распознанных зон для подстановки в шаблон.")
            
            new_name = self._render_template(template_pattern, zone_texts)
        else:
            new_name = manual_name.strip() or pdf_path.stem

        if not new_name.lower().endswith(".pdf"):
            new_name += ".pdf"

        new_file = pdf_path.parent / new_name

        if new_file != pdf_path:
            try:
                pdf_path.rename(new_file)
            except Exception as e:
                raise RuntimeError(f"Не удалось переименовать файл:\n{e}") from e

        return new_file
    
    
    def process_apply_action(
        self,
        session,
        current_text: str,
        manual_name: str,
        template_pattern: str | None,
        structure_pattern: str | None,
        ocr_engine,
        manifest_path: Path | None
    ) -> tuple[Path, Path | None, bool]:
        
        # 1. Парсинг текста
        pattern_zone = re.compile(r'\{zone(\d+)\}\s*(.*)')
        updates = {}
        for line in current_text.splitlines():
            match = pattern_zone.match(line)
            if match:
                updates[int(match.group(1))] = match.group(2)

        for idx, new_txt in updates.items():
            if 0 <= idx < len(session.zones):
                if new_txt != session.zones[idx].text:
                    session.zones[idx].text = new_txt
                    if session.zones[idx].storage_id:
                        ocr_engine.update_zone_text(session.zones[idx].storage_id, new_txt)

        # 2. Переименование файла
        old_file = Path(session.pdf_path)
        zone_texts = [z.text for z in session.zones]
        
        new_file = self.apply_rename(
            pdf_path=old_file,
            zone_texts=zone_texts,
            template_pattern=template_pattern,
            manual_name=manual_name
        )
        session.pdf_path = str(new_file)

        # 3. Загружаем манифест
        manifest_service = None
        if manifest_path:
            manifest_service = get_manifest_service(str(manifest_path))
            manifest = manifest_service.load()
            
            if manifest is None:
                pass
            elif session.record_id:
                self.update_manifest_by_record_id(
                    service=manifest_service,
                    record_id=session.record_id,
                    template_pattern=template_pattern,
                    zone_texts=zone_texts,
                    structure_pattern=structure_pattern,
                    new_path=new_file
                )
                manifest_service.save()

        # 4. Поиск следующего файла
        next_pdf_path, is_finished = PDFQueueService.get_next_file(session, manifest_service)

        return next_pdf_path, is_finished

    def update_manifest_by_record_id(
        self, 
        service,
        record_id: str, 
        template_pattern: str | None,
        zone_texts: list[str], 
        structure_pattern: str | None = None, 
        new_path: Path | None = None
    ) -> None:
        record = service.get_record(record_id)
        if record is None:
            print(f"⚠️ Запись с ID {record_id} не найдена")
            return

        record.ocr.status = "completed" if zone_texts else "failed"
        record.ocr.is_recognized = bool(zone_texts)
        record.ocr.used_template = template_pattern
        record.structure.used_structure = structure_pattern
        record.ocr.zone_texts = zone_texts
        
        if new_path is not None:
            record.filename = new_path.name