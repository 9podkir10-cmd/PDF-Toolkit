from pathlib import Path

from .manifest_repository import ManifestRepository
from .manifest_service import ManifestService


def get_manifest_service(manifest_path: str = "manifest.json") -> ManifestService:
    repo = ManifestRepository(Path(manifest_path))
    return ManifestService(repo)

find_manifest = ManifestRepository.find_manifest

__all__ = [
    "ManifestRepository",
    "find_manifest",
    "get_manifest_service",
]
