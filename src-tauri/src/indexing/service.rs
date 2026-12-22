use std::path::{Path, PathBuf};

use crate::config::{ConfigService, Template};
use crate::export_properties::dedup::DirectoryNormalizer;
use crate::manifest::find_manifest;

use super::models::{OCRSession, RecognizedZone, Region};
use super::ocr_engine::OCREngine;

#[derive(Debug, Clone, serde::Serialize, serde::Deserialize)]
pub struct StructureApplyResult {
    pub moved: usize,
    pub errors: usize,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub error: Option<String>,
}

pub struct IndexingService {
    pub ocr_engine: OCREngine,
    pub config_service: ConfigService,
    session: OCRSession,
}

impl Default for IndexingService {
    fn default() -> Self {
        Self::new()
    }
}

impl IndexingService {
    pub fn new() -> Self {
        Self {
            ocr_engine: OCREngine::default(),
            config_service: ConfigService::default(),
            session: OCRSession::default(),
        }
    }

    pub fn open_folder(&mut self, folder_path: &str) -> Result<String, String> {
        let path = Path::new(folder_path);
        let is_hardlink = path
            .file_name()
            .and_then(|n| n.to_str())
            .is_some_and(|n| n.ends_with("_hardlink"));

        if is_hardlink && path.join("manifest.json").exists() {
            return self.load_existing_session(path);
        }

        let mut normalizer = DirectoryNormalizer::new(path.to_path_buf())
            .map_err(|e| format!("Ошибка нормализации: {e}"))?;
        normalizer
            .normalize_structure()
            .map_err(|e| format!("Ошибка нормализации: {e}"))?;

        let normalized_path = match path.file_name().and_then(|n| n.to_str()) {
            Some(name) => {
                let candidate = path.with_file_name(format!("{name}_hardlink"));
                if candidate.exists() {
                    candidate
                } else {
                    path.to_path_buf()
                }
            }
            None => path.to_path_buf(),
        };

        self.load_existing_session(&normalized_path)
    }

    fn load_existing_session(&mut self, normalized_path: &Path) -> Result<String, String> {
        let manifest_path = normalized_path.join("manifest.json");
        if !manifest_path.exists() {
            return Err(format!("Манифест не найден: {}", manifest_path.display()));
        }

        let mut manifest_service = super::open_manifest_service(&manifest_path);
        let manifest = manifest_service
            .load()
            .map_err(|e| format!("Не удалось загрузить манифест: {e}"))?
            .ok_or_else(|| "Не удалось загрузить манифест".to_string())?;

        let pending_ids = super::queue::PDFQueueService::get_pending(normalized_path);

        if pending_ids.is_empty() {
            return Err("Все PDF уже распознаны или папка пуста.".to_string());
        }

        let first_id = pending_ids[0].clone();
        let record = manifest
            .records
            .get(&first_id)
            .ok_or_else(|| format!("Запись с ID {first_id} не найдена."))?;

        let pdf_path = normalized_path.join(&record.filename);
        if !pdf_path.exists() {
            return Err(format!("Файл не найден: {}", pdf_path.display()));
        }

        self.session = OCRSession {
            input_mode: "folder".to_string(),
            pdf_path: Some(pdf_path.to_string_lossy().to_string()),
            manifest_path: Some(manifest_path.to_string_lossy().to_string()),
            record_id: Some(first_id),
            queue_ids: pending_ids,
            current_index: 0,
            locked: false,
            locked_zones: Vec::new(),
            zones: Vec::new(),
        };

        Ok(normalized_path.to_string_lossy().to_string())
    }

    pub fn apply_action(
        &mut self,
        current_text: &str,
        manual_name: &str,
        template_pattern: Option<&str>,
        structure_pattern: Option<&str>,
    ) -> Result<(Option<String>, bool), String> {
        let manifest_path = self.session.manifest_path.as_deref().map(PathBuf::from);
        let (next_pdf, is_finished) = super::file_workflow::RenameUpdateRecord
            .process_apply_action(
                &mut self.session,
                current_text,
                manual_name,
                template_pattern,
                structure_pattern,
                &mut self.ocr_engine,
                manifest_path.as_deref(),
            )?;
        Ok((
            next_pdf.map(|p| p.to_string_lossy().to_string()),
            is_finished,
        ))
    }

    pub fn get_structure_preview(&self, folder_path: &str) -> String {
        super::structure::preview_structure(Path::new(folder_path))
    }

    pub fn apply_structure(
        &self,
        folder_path: &str,
        pending_ids: &[String],
    ) -> super::structure::StructureResult {
        super::structure::structure_pdfs(Path::new(folder_path), pending_ids)
    }

    pub fn open_file(&mut self, file_path: &str) -> String {
        let p = Path::new(file_path);
        let file_name = p.file_name().and_then(|n| n.to_str()).unwrap_or_default();

        let mut record_id = None;
        let mut manifest_path_str = None;

        if let Some(manifest_path) = find_manifest(p) {
            let mut service = super::open_manifest_service(&manifest_path);
            if let Ok(Some(manifest_data)) = service.load() {
                for (rec_id, rec) in &manifest_data.records {
                    if rec.filename == file_name {
                        record_id = Some(rec_id.clone());
                        manifest_path_str = Some(manifest_path.to_string_lossy().to_string());
                        break;
                    }
                }
            }
        }

        let pdf_str = p.to_string_lossy().to_string();
        self.session = OCRSession {
            input_mode: "file".to_string(),
            pdf_path: Some(pdf_str.clone()),
            manifest_path: manifest_path_str,
            record_id,
            queue_ids: Vec::new(),
            current_index: -1,
            locked: false,
            locked_zones: Vec::new(),
            zones: Vec::new(),
        };
        pdf_str
    }

    pub fn enable_storage(&mut self, enabled: bool, storage_path: PathBuf) {
        self.ocr_engine.enable_storage(enabled, storage_path);
    }

    pub fn process_ocr(&mut self) -> Result<Vec<RecognizedZone>, String> {
        let Some(pdf_path) = self.session.pdf_path.clone() else {
            return Ok(Vec::new());
        };
        let regions = self.get_ocr_regions();
        self.ocr_engine.process_regions(&pdf_path, &regions)
    }

    pub fn reload_ocr_config(&mut self) {
        self.ocr_engine.recognizer.reload_from_config();
    }

    pub fn session(&self) -> &OCRSession {
        &self.session
    }

    pub fn session_mut(&mut self) -> &mut OCRSession {
        &mut self.session
    }

    pub fn get_session_pdf_path(&self) -> Option<&str> {
        self.session.pdf_path.as_deref()
    }

    pub fn get_manifest_path(&self) -> Option<&str> {
        self.session.manifest_path.as_deref()
    }

    pub fn is_folder_mode(&self) -> bool {
        self.session.input_mode == "folder"
    }

    pub fn get_queue_ids(&self) -> &[String] {
        &self.session.queue_ids
    }

    pub fn get_zones_count(&self) -> usize {
        self.session.zones.len()
    }

    pub fn get_zones_for_page(&self, page_num: usize) -> Vec<Region> {
        self.session
            .zones
            .iter()
            .filter(|z| z.region.page == page_num)
            .map(|z| z.region.clone())
            .collect()
    }

    pub fn get_zones_text_for_ui(&self) -> Vec<String> {
        self.session
            .zones
            .iter()
            .enumerate()
            .map(|(i, z)| {
                if !z.text.is_empty() {
                    format!("{{zone{i}}} {}", z.text)
                } else {
                    format!(
                        "{{zone{i}}} page={} x={:.1} y={:.1} w={:.1} h={:.1}",
                        z.region.page, z.region.x, z.region.y, z.region.w, z.region.h
                    )
                }
            })
            .collect()
    }

    pub fn get_ocr_regions(&self) -> Vec<Region> {
        self.session
            .zones
            .iter()
            .map(|z| z.region.clone())
            .collect()
    }

    pub fn is_locked(&self) -> bool {
        self.session.locked
    }

    pub fn get_locked_zones(&self) -> &[Region] {
        &self.session.locked_zones
    }

    pub fn reset(&mut self) {
        self.session = OCRSession::default();
    }

    pub fn add_zone(&mut self, region: Region) -> Result<usize, String> {
        let zone = RecognizedZone::new(region)?;
        self.session.zones.push(zone);
        Ok(self.session.zones.len())
    }

    pub fn remove_last_zone(&mut self) -> usize {
        self.session.zones.pop();
        self.session.zones.len()
    }

    pub fn set_locked(&mut self, locked: bool) {
        self.session.locked = locked;
        if locked {
            self.session.locked_zones = self
                .session
                .zones
                .iter()
                .map(|z| z.region.clone())
                .collect();
        } else {
            self.session.locked_zones.clear();
        }
    }

    pub fn restore_locked_zones(&mut self, current_page: usize) -> Result<(), String> {
        self.session.zones.clear();
        let locked = self.session.locked_zones.clone();
        for r in locked {
            let region = Region::new(current_page, r.x, r.y, r.w, r.h)?;
            self.session.zones.push(RecognizedZone::new(region)?);
        }
        Ok(())
    }

    pub fn apply_ocr_results(&mut self, results: Vec<RecognizedZone>) {
        self.session.zones = results;
    }

    pub fn update_zone_text(&mut self, idx: usize, new_text: &str) -> Result<(), String> {
        let Some(zone) = self.session.zones.get_mut(idx) else {
            return Ok(());
        };
        zone.text = new_text.to_string();
        if let Some(storage_id) = zone.storage_id.clone() {
            self.ocr_engine.update_zone_text(&storage_id, new_text)?;
        }
        Ok(())
    }

    pub fn get_templates(&mut self) -> Vec<Template> {
        self.config_service.get_config().templates
    }

    pub fn get_selected_template_index(&mut self) -> i32 {
        self.config_service.get_config().selected_template_index
    }

    pub fn set_selected_template_index(&mut self, idx: i32) -> Result<(), String> {
        let mut cfg = self.config_service.get_config();
        cfg.selected_template_index = idx;
        self.config_service
            .save_config(cfg)
            .map(|_| ())
            .map_err(|e| format!("{e:#}"))
    }

    pub fn is_ocr_storage_enabled(&mut self) -> bool {
        self.config_service.get_config().ocr_storage_enabled
    }
}
