from abc import ABC, abstractmethod
from collections.abc import Iterator

from ..scanning_models import ScannedPage, ScannerInfo, ScanRequest


class BaseScanner(ABC):

    @abstractmethod
    def list_devices(self) -> list[ScannerInfo]:
        """Возвращает список доступных устройств."""
        ...

    @abstractmethod
    def open(self, device_name: str | None = None) -> None:
        """Открывает устройство."""
        ...

    @abstractmethod
    def acquire(self, show_ui: bool = True, request: ScanRequest | None = None) -> Iterator[ScannedPage]:
        ...

    @abstractmethod
    def close(self) -> None:
        """Закрывает устройство."""
        ...

    @property
    @abstractmethod
    def is_open(self) -> bool:
        ...