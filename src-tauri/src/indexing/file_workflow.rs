use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};

use super::models::OCRSession;
use super::ocr_engine::OCREngine;
use super::queue::PDFQueueService;

#[derive(Default)]
pub struct RenameUpdateRecord;

fn has_zone_placeholder(template: &str) -> bool {
    let bytes = template.as_bytes();
    let mut i = 0;
    while let Some(rel) = template[i..].find("{zone") {
        let digits_start = i + rel + 5;
        let mut digits_end = digits_start;
        while digits_end < bytes.len() && bytes[digits_end].is_ascii_digit() {
            digits_end += 1;
        }
        if digits_end > digits_start && digits_end < bytes.len() && bytes[digits_end] == b'}' {
            return true;
        }
        i = digits_start;
    }
    false
}

fn parse_zone_line(line: &str) -> Option<(usize, &str)> {
    let rest = line.strip_prefix("{zone")?;
    let close_pos = rest.find('}')?;
    let digits = &rest[..close_pos];
    if digits.is_empty() || !digits.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let idx = digits.parse::<usize>().ok()?;
    let text = rest[close_pos + 1..].trim_start();
    Some((idx, text))
}

impl RenameUpdateRecord {
    pub fn render_template(template: &str, zone_texts: &[String]) -> String {
        let mut out = template.to_string();
        for (i, text) in zone_texts.iter().enumerate() {
            out = out.replace(&format!("{{zone{i}}}"), text);
        }
        out
    }

    pub fn apply_rename(
        &self,
        pdf_path: &Path,
        zone_texts: &[String],
        template_pattern: Option<&str>,
        manual_name: &str,
    ) -> Result<PathBuf, String> {
        let mut new_name = if let Some(pattern) = template_pattern {
            if has_zone_placeholder(pattern) && zone_texts.is_empty() {
                return Err("Нет распознанных зон для подстановки в шаблон.".to_string());
            }
            Self::render_template(pattern, zone_texts)
        } else {
            let trimmed = manual_name.trim();
            if !trimmed.is_empty() {
                trimmed.to_string()
            } else {
                pdf_path
                    .file_stem()
                    .map(|s| s.to_string_lossy().to_string())
                    .unwrap_or_default()
            }
        };

        if !new_name.to_lowercase().ends_with(".pdf") {
            new_name.push_str(".pdf");
        }

        let parent = pdf_path.parent().unwrap_or_else(|| Path::new(""));
        let new_file = parent.join(&new_name);

        if new_file != pdf_path {
            fs::rename(pdf_path, &new_file)
                .map_err(|e| format!("Не удалось переименовать файл:\n{e}"))?;
        }

        Ok(new_file)
    }

    pub fn process_apply_action(
        &self,
        session: &mut OCRSession,
        current_text: &str,
        manual_name: &str,
        template_pattern: Option<&str>,
        structure_pattern: Option<&str>,
        ocr_engine: &mut OCREngine,
        manifest_path: Option<&Path>,
    ) -> Result<(Option<PathBuf>, bool), String> {
        let mut updates: HashMap<usize, String> = HashMap::new();
        for line in current_text.lines() {
            if let Some((idx, txt)) = parse_zone_line(line) {
                updates.insert(idx, txt.to_string());
            }
        }

        for (idx, new_txt) in updates {
            if let Some(zone) = session.zones.get_mut(idx) {
                if new_txt != zone.text {
                    zone.text = new_txt.clone();
                    if let Some(storage_id) = zone.storage_id.clone() {
                        ocr_engine.update_zone_text(&storage_id, &new_txt)?;
                    }
                }
            }
        }

        let Some(old_path_str) = session.pdf_path.clone() else {
            return Err("Не выбран PDF файл.".to_string());
        };
        let old_file = PathBuf::from(old_path_str);
        let zone_texts: Vec<String> = session.zones.iter().map(|z| z.text.clone()).collect();

        let new_file = self.apply_rename(&old_file, &zone_texts, template_pattern, manual_name)?;
        session.pdf_path = Some(new_file.to_string_lossy().to_string());

        let manifest_service = manifest_path.map(super::open_manifest_service);
        if let Some(mut service) = manifest_service {
            if let Ok(Some(_)) = service.load() {
                if let Some(record_id) = session.record_id.clone() {
                    if let Some(record) = service.get_record_mut(&record_id) {
                        Self::apply_record_update(
                            record,
                            template_pattern,
                            &zone_texts,
                            structure_pattern,
                            Some(&new_file),
                        );
                    }
                    let _ = service.save();
                }
            }
            return Ok(PDFQueueService::get_next_file(session, Some(&mut service)));
        }

        Ok(PDFQueueService::get_next_file(session, None))
    }

    pub fn apply_record_update(
        record: &mut crate::manifest::FileRecord,
        template_pattern: Option<&str>,
        zone_texts: &[String],
        structure_pattern: Option<&str>,
        new_path: Option<&Path>,
    ) {
        record.ocr.status = if zone_texts.is_empty() {
            crate::manifest::OcrStatus::Failed
        } else {
            crate::manifest::OcrStatus::Completed
        };
        record.ocr.is_recognized = !zone_texts.is_empty();
        record.ocr.used_template = template_pattern.map(str::to_string);
        record.structure.used_structure = structure_pattern.map(str::to_string);
        record.ocr.zone_texts = zone_texts.to_vec();

        if let Some(path) = new_path {
            if let Some(name) = path.file_name() {
                record.filename = name.to_string_lossy().to_string();
            }
        }
    }
}
