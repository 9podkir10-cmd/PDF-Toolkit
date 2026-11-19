import pymupdf
from .pdf_models import PageInfo, WordInfo
from .pdf_extractor import PDFTextExtractor

class PDFViewerService:
    def __init__(self):
        self.doc: pymupdf.Document | None = None
        self._extractor: PDFTextExtractor | None = None
        self._page_infos: list[PageInfo] = []
        self._display_lists: dict[int, pymupdf.DisplayList] = {}

    def open_document(self, file_path: str):
        self.close_document()
        self.doc = pymupdf.open(file_path)
        self._extractor = PDFTextExtractor(self.doc)
        self._page_infos = []
        self._display_lists.clear()
        for i in range(len(self.doc)):
            page = self.doc[i]
            self._page_infos.append(PageInfo(
                index=i, width=page.rect.width, height=page.rect.height, rotation=page.rotation
            ))

    def close_document(self):
        if self.doc:
            self.doc.close()
            self.doc = None
            self._page_infos.clear()
            self._display_lists.clear()

    def get_page_count(self) -> int:
        return len(self.doc) if self.doc else 0

    def get_page_info(self, page_index: int) -> PageInfo | None:
        if 0 <= page_index < len(self._page_infos):
            return self._page_infos[page_index]
        return None

    def render_page(self, page_index: int, dpi: int) -> bytes:
        if not self.doc: return b""
        if page_index not in self._display_lists:
            self._display_lists[page_index] = self.doc[page_index].get_displaylist()
        matrix = pymupdf.Matrix(dpi / 72.0, dpi / 72.0)
        pix = self._display_lists[page_index].get_pixmap(matrix=matrix, alpha=False)
        return pix.tobytes("ppm")

    def extract_text(self, page_index: int, dpi: int) -> list[WordInfo]:
        """Извлекает слова и их координаты через выделенный экстрактор."""
        if not self._extractor:
            return []
        return self._extractor.get_page_words(page_index, dpi)