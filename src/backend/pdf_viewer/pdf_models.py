from pydantic import BaseModel, Field


class BBox(BaseModel):
    x0: float = Field(..., description="Левая координата (X)")
    y0: float = Field(..., description="Верхняя координата (Y)")
    x1: float = Field(..., description="Правая координата (X)")
    y1: float = Field(..., description="Нижняя координата (Y)")

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0


class CharInfo(BaseModel):
    char: str = Field(..., description="Сам символ")
    bbox: BBox = Field(..., description="Координаты символа")


class WordInfo(BaseModel):
    text: str = Field(..., description="Текст слова")
    bbox: BBox = Field(..., description="Координаты слова")
    chars: list[CharInfo] = Field(default_factory=list, description="Список символов внутри слова (опционально)")
    line_id: int = Field(default=0, description="ID строки, к которой принадлежит слово") 


class PageInfo(BaseModel):
    index: int = Field(..., ge=0, description="Индекс страницы (начиная с 0)")
    width: float = Field(..., gt=0, description="Ширина страницы в точках PDF (до масштабирования)")
    height: float = Field(..., gt=0, description="Высота страницы в точках PDF (до масштабирования)")
    rotation: int = Field(default=0, description="Угол поворота страницы (0, 90, 180, 270)")


class DocumentInfo(BaseModel):
    file_path: str = Field(..., description="Полный путь к PDF-файлу")
    page_count: int = Field(..., ge=0, description="Общее количество страниц")
    title: str | None = Field(default=None, description="Название документа из метаданных")
    author: str | None = Field(default=None, description="Автор документа из метаданных")