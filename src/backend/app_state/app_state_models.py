from enum import Enum
from pydantic import BaseModel, Field


class SourceType(str, Enum):
    FILE = "file"
    FOLDER = "folder"


class AppState(BaseModel):
    type: SourceType | None = Field(
        default=None, 
        description="Тип источника: файл или папка (None, если ничего не открыто)"
    )
    original_path: str | None = Field(
        default=None, 
        description="Исходный путь, который выбрал пользователь"
    )
    working_path: str | None = Field(
        default=None, 
        description="Текущий рабочий путь (в режиме чтения совпадает с original_path, в режиме индексации — путь к _hardlink)"
    )