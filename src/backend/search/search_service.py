import html
import pymupdf
from pathlib import Path
from dataclasses import dataclass

@dataclass
class SearchResult:
    file_path: str
    page_num: int
    bbox: tuple[float, float, float, float]
    snippet: str

def _clean_word(w: str) -> str:
    return w.lower().strip('.,!?"\'«»—–()[]{} ')

class SearchService:
    def _build_snippet(self, words_info: list, match_start: int, match_len: int) -> str:
        start_idx = max(0, match_start - 3)
        end_idx = min(len(words_info), match_start + match_len + 6)

        before_raw = " ".join(words_info[k][4] for k in range(start_idx, match_start))
        matched_raw = " ".join(words_info[k][4] for k in range(match_start, match_start + match_len))
        after_raw = " ".join(words_info[k][4] for k in range(match_start + match_len, end_idx))

        before_html = html.escape(before_raw, quote=False)
        matched_html = html.escape(matched_raw, quote=False)
        after_html = html.escape(after_raw, quote=False)

        parts = []
        if before_html:
            parts.append(before_html)
        parts.append(f"<b style='color: #007acc;'>{matched_html}</b>")
        if after_html:
            parts.append(after_html)

        return " ".join(parts)

    def _find_matches_on_page(
        self, 
        page: pymupdf.Page, 
        query_words: list[str], 
        include_snippet: bool = True
    ) -> list[tuple[tuple[float, float, float, float], str]]:
        if not page.get_text().strip():
            return []

        words_info = page.get_text("words")
        if not words_info:
            return []

        texts = [_clean_word(w[4]) for w in words_info]
        bboxes = [(w[0], w[1], w[2], w[3]) for w in words_info]
        n = len(query_words)
        matches = []

        i = 0
        while i <= len(texts) - n:
            if texts[i:i+n] == query_words:
                x0 = min(bboxes[k][0] for k in range(i, i+n))
                y0 = min(bboxes[k][1] for k in range(i, i+n))
                x1 = max(bboxes[k][2] for k in range(i, i+n))
                y1 = max(bboxes[k][3] for k in range(i, i+n))
                bbox = (x0, y0, x1, y1)

                snippet = self._build_snippet(words_info, i, n) if include_snippet else ""
                matches.append((bbox, snippet))
                i += n
            else:
                i += 1

        return matches

    def search_in_document(self, doc: pymupdf.Document | None, query: str) -> list[SearchResult]:
        if not doc or not query.strip() or not doc.is_pdf or doc.is_closed:
            return []

        query_words = [_clean_word(w) for w in query.strip().split() if _clean_word(w)]
        if not query_words:
            return []

        results = []
        try:
            for page_num in range(len(doc)):
                page_matches = self._find_matches_on_page(doc[page_num], query_words, include_snippet=True)
                for bbox, snippet in page_matches:
                    results.append(SearchResult(
                        file_path=doc.name,
                        page_num=page_num,
                        bbox=bbox,
                        snippet=snippet
                    ))
        except Exception as e:
            print(f"Ошибка поиска в документе: {e}")
            return []
        return results