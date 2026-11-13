import shutil
from pathlib import Path

from PIL import Image

from .drivers.base import BaseScanner
from .drivers.folder import FolderScanner
from .drivers.twain import TwainScanner
from .exceptions import ScannerNotFoundError
from .scanning_models import Batch, Document, Page, ScannerInfo, ScanRequest


class ScanService:
    def __init__(self, scanner: BaseScanner | None = None):
        self._scanner = scanner
        self._temp_dirs: list[Path] = []

    @staticmethod
    def list_available_devices() -> list[ScannerInfo]:
        try:
            return TwainScanner().list_devices()
        except ScannerNotFoundError:
            return []

    @staticmethod
    def list_folder_devices() -> list[ScannerInfo]:
        return []

    @staticmethod
    def ensure_folder_exists(folder_path: str) -> None:
        Path(folder_path).mkdir(parents=True, exist_ok=True)

    @staticmethod
    def get_next_base_filename(output_folder: str) -> str:
        folder = Path(output_folder)
        max_num = -1
        try:
            for entry in folder.iterdir():
                if entry.stem.isdigit():
                    max_num = max(max_num, int(entry.stem))
        except OSError:
            pass
        return str(max_num + 1)

    def build_batch_from_files(self, files: list[Path]) -> Batch:
        groups: dict[str, list[Path]] = {}
        for f in files:
            groups.setdefault(str(f.parent), []).append(f)

        documents = []
        for folder in sorted(groups.keys()):
            paths = sorted(groups[folder])
            pages = []
            for idx, path in enumerate(paths, start=1):
                try:
                    img = Image.open(path)
                    img.load()
                    pages.append(Page(page_number=idx, image=img))
                except Exception as e:
                    print(f"[ScanService] Ошибка открытия {path}: {e}")
                    continue
            
            if pages:
                doc_name = Path(folder).name or "Документ"
                documents.append(Document(name=doc_name, pages=pages))

        batch_name = files[0].parent.parent.name if files else "scan"
        return Batch(name=batch_name, documents=documents)

    def execute_scan(self, scanner_name: str, request: ScanRequest):
        self.open_twain(scanner_name)
        try:
            files = self.scan(request)
            batch = self.build_batch_from_files(files) if files else None
            return files, batch
        finally:
            self.close()
            
    def execute_folder_scan(self, folder_path: Path, request: ScanRequest):
        self.open_folder(folder_path)
        try:
            files = self.scan(request)
            batch = self.build_batch_from_files(files) if files else None
            return files, batch
        finally:
            self.close()

    def open_twain(self, device_name: str | None = None) -> None:
        self._scanner = TwainScanner()
        self._scanner.open(device_name)

    def open_folder(self, folder: Path) -> None:
        self._scanner = FolderScanner(folder)
        self._scanner.open()

    def close(self) -> None:
        if self._scanner:
            self._scanner.close()
        for d in self._temp_dirs:
            shutil.rmtree(d, ignore_errors=True)
        self._temp_dirs.clear()

    def scan(self, request: ScanRequest) -> list[Path]:
        if not self._scanner or not self._scanner.is_open:
            raise RuntimeError("Сканер не открыт.")

        pages = list(self._scanner.acquire(show_ui=request.show_driver_ui, request=request))
        if not pages:
            return []

        images = [p.image for p in pages]
        output_dir = Path(request.output_folder) / f"scan_{request.base_filename}"
        output_dir.mkdir(parents=True, exist_ok=True)

        if request.split_by_count and request.split_by_count > 0:
            return self._save_chunks(images, output_dir, request)

        return self._save_single(images, output_dir, request)

    def _save_single(self, images: list[Image.Image], output_dir: Path, request: ScanRequest) -> list[Path]:
        result: list[Path] = []
        for idx, img in enumerate(images, start=1):
            target = output_dir / f"{idx:04d}.bmp"
            img.save(target, format="BMP")
            result.append(target)
        return result

    def _save_chunks(self, images: list[Image.Image], output_dir: Path, request: ScanRequest) -> list[Path]:
        chunk_size = request.split_by_count
        chunks = [images[i:i + chunk_size] for i in range(0, len(images), chunk_size)]
        result: list[Path] = []

        for idx, chunk in enumerate(chunks, start=1):
            part_dir = output_dir / f"part{idx:02d}"
            part_dir.mkdir(parents=True, exist_ok=True)
            for j, img in enumerate(chunk, start=1):
                target = part_dir / f"{j:04d}.bmp"
                img.save(target, format="BMP")
                result.append(target)
        return result