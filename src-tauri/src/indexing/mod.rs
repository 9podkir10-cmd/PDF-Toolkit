pub mod file_workflow;
pub mod models;
pub mod ocr_engine;
pub mod queue;
pub mod service;
pub mod storage;
pub mod structure;

pub use file_workflow::RenameUpdateRecord;
pub use models::{OCRSession, RecognizedZone, Region};
pub use ocr_engine::{BoxToImg, ImgToText, OCR_DPI, OCREngine};
pub use queue::PDFQueueService;
pub use service::{IndexingService, StructureApplyResult};
pub use storage::{OcrToStorage, Storage, StorageEntry};
pub use structure::{
    StructureResult, build_path_from_structure, preview_structure, sanitize_segment, structure_pdfs,
};

pub(crate) fn open_manifest_service(path: &std::path::Path) -> crate::manifest::ManifestService {
    crate::manifest::ManifestService::new(crate::manifest::ManifestRepository::new(path))
}
