import pymupdf
from pathlib import Path
from dataclasses import dataclass

@dataclass
class SearchResult:
    file_path: str
    page_num: int
    bbox: tuple[float, float, float, float]
    snippet: str

class SearchService:
    def search_in_document(self, doc: pymupdf.Document | None, query: str) -> list[SearchResult]:
        """Поиск по переданному документу. Если doc=None или закрыт, вернет []."""
        if not doc or not query.strip():
            return []

        # Проверка, что документ не закрыт
        if not doc.is_pdf or doc.is_closed:
            return []

        results = []
        try:
            for page_num in range(len(doc)):
                page = doc[page_num]
                for rect in page.search_for(query):
                    results.append(SearchResult(
                        file_path=doc.name,
                        page_num=page_num,
                        bbox=(rect.x0, rect.y0, rect.x1, rect.y1),
                        snippet=f"Стр. {page_num + 1}: {query}"
                    ))
        except Exception as e:
            print(f"Ошибка поиска в документе: {e}")
            return []
            
        return results

    def search_in_folder(self, folder_path: str, query: str) -> dict:
        """Рекурсивный поиск по всем PDF в папке (без изменений)."""
        if not query.strip() or not Path(folder_path).is_dir():
            return {}

        results_by_file = {}
        for pdf_file in Path(folder_path).rglob("*.pdf"):
            try:
                doc = pymupdf.open(pdf_file)
                page_matches = []
                for page_num in range(len(doc)):
                    page = doc[page_num]
                    for rect in page.search_for(query):
                        page_matches.append((page_num, (rect.x0, rect.y0, rect.x1, rect.y1)))
                doc.close()
                if page_matches:
                    results_by_file[str(pdf_file)] = page_matches
            except Exception:
                continue
        return results_by_file