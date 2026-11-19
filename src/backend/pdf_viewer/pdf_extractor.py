import pymupdf

from .pdf_models import BBox, CharInfo, WordInfo

class PDFTextExtractor:
    def __init__(self, doc: pymupdf.Document):
        self.doc = doc

    def get_page_words(self, page_index: int, dpi: int) -> list[WordInfo]:
        if not self.doc or not (0 <= page_index < len(self.doc)):
            return []

        page = self.doc[page_index]
        scale = dpi / 72.0
        raw_dict = page.get_text("rawdict")
        words_result: list[WordInfo] = []
        
        line_id_counter = 0

        for block in raw_dict.get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    current_chars: list[CharInfo] = []
                    current_text = ""

                    for char in span.get("chars", []):
                        c = char["c"]
                        bbox_raw = char["bbox"]

                        bbox = BBox(
                            x0=bbox_raw[0] * scale, y0=bbox_raw[1] * scale,
                            x1=bbox_raw[2] * scale, y1=bbox_raw[3] * scale,
                        )
                        char_info = CharInfo(char=c, bbox=bbox)

                        if c.isspace():
                            if current_text:
                                word_bbox = self._merge_bboxes([ch.bbox for ch in current_chars])
                                words_result.append(WordInfo(
                                    text=current_text, bbox=word_bbox,
                                    chars=current_chars, line_id=line_id_counter
                                ))
                                current_text = ""
                                current_chars = []
                        else:
                            current_text += c
                            current_chars.append(char_info)

                    if current_text:
                        word_bbox = self._merge_bboxes([ch.bbox for ch in current_chars])
                        words_result.append(WordInfo(
                            text=current_text, bbox=word_bbox,
                            chars=current_chars, line_id=line_id_counter
                        ))
                line_id_counter += 1
                
        return words_result

    @staticmethod
    def _merge_bboxes(bboxes: list[BBox]) -> BBox:
        if not bboxes: return BBox(x0=0, y0=0, x1=0, y1=0)
        return BBox(
            x0=min(b.x0 for b in bboxes), y0=min(b.y0 for b in bboxes),
            x1=max(b.x1 for b in bboxes), y1=max(b.y1 for b in bboxes),
        )