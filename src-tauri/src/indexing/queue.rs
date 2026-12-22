use std::path::{Path, PathBuf};

use crate::manifest::ManifestService;

use super::models::OCRSession;

pub struct PDFQueueService;

impl PDFQueueService {
    pub fn get_pending(folder: &Path) -> Vec<String> {
        let manifest_path = folder.join("manifest.json");
        let mut service = super::open_manifest_service(&manifest_path);
        let Ok(Some(manifest)) = service.load() else {
            return Vec::new();
        };

        let mut pending_ids = Vec::new();
        for (record_id, record) in &manifest.records {
            if record.deduplication.is_duplicate {
                continue;
            }
            if !record.ocr.is_recognized {
                let file_path = folder.join(&record.filename);
                if file_path.exists() {
                    pending_ids.push(record_id.clone());
                }
            }
        }
        pending_ids
    }

    pub fn get_next_file(
        session: &mut OCRSession,
        manifest_service: Option<&mut ManifestService>,
    ) -> (Option<PathBuf>, bool) {
        if session.input_mode != "folder" {
            return (None, true);
        }
        let Some(service) = manifest_service else {
            return (None, true);
        };

        session.current_index += 1;
        if session.current_index < 0 || (session.current_index as usize) >= session.queue_ids.len()
        {
            return (None, true);
        }

        let next_id = session.queue_ids[session.current_index as usize].clone();
        session.record_id = Some(next_id.clone());

        let Ok(Some(manifest)) = service.load() else {
            eprintln!("⚠️ Запись с ID {next_id} не найдена в манифесте");
            return (None, true);
        };

        if let Some(record) = manifest.records.get(&next_id) {
            let base_dir = session
                .manifest_path
                .as_deref()
                .and_then(|p| Path::new(p).parent())
                .unwrap_or_else(|| Path::new(""));
            let next_pdf_path = base_dir.join(&record.filename);

            session.pdf_path = Some(next_pdf_path.to_string_lossy().to_string());
            session.zones.clear();

            (Some(next_pdf_path), false)
        } else {
            eprintln!("⚠️ Запись с ID {next_id} не найдена в манифесте");
            (None, true)
        }
    }
}
