use std::path::{Path, PathBuf};

pub mod manifest_models;
pub mod manifest_repository;
pub mod manifest_service;

pub use manifest_models::{
    DeduplicationInfo, FileRecord, Manifest, ManifestValidationError, OcrInfo, OcrStatus,
    OutputConfig, SourceConfig, Statistics, StructureInfo,
};
pub use manifest_repository::{ManifestRepository, RepositoryError};
pub use manifest_service::{ManifestService, ServiceError};

pub fn get_manifest_service(manifest_path: impl AsRef<Path>) -> ManifestService {
    let repo = ManifestRepository::new(manifest_path);
    ManifestService::new(repo)
}

pub fn get_default_manifest_service() -> ManifestService {
    get_manifest_service("manifest.json")
}

pub fn find_manifest(pdf_path: impl AsRef<Path>) -> Option<PathBuf> {
    ManifestRepository::find_manifest(pdf_path)
}
