from .indexing_models import OCRSession, RecognizedZone, Region
from .indexing_service import IndexingService

_indexing_service_instance = None

def get_indexing_service() -> IndexingService:
    global _indexing_service_instance
    if _indexing_service_instance is None:
        _indexing_service_instance = IndexingService()
    return _indexing_service_instance

__all__ = [
    "IndexingService",
    "OCRSession",
    "RecognizedZone",
    "Region",
    "get_indexing_service"
]