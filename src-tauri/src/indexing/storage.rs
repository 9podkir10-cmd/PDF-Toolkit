use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};

use chrono::Local;
use image::DynamicImage;
use serde::{Deserialize, Serialize};
use uuid::Uuid;

use super::models::Region;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StorageEntry {
    pub id: String,
    pub image: String,
    pub pdf_path: String,
    pub page: usize,
    pub coords: HashMap<String, f64>,
    pub ocr: String,
    pub corrected: Option<String>,
    pub created_at: String,
}

pub struct Storage {
    pub root: PathBuf,
    pub images_dir: PathBuf,
    pub metadata_file: PathBuf,
    metadata: Vec<StorageEntry>,
}

impl Storage {
    pub fn new(root_dir: impl AsRef<Path>) -> Self {
        let root = root_dir.as_ref().to_path_buf();
        let images_dir = root.join("images");
        let metadata_file = root.join("metadata.json");
        let metadata = Self::load_metadata(&metadata_file);
        Self {
            root,
            images_dir,
            metadata_file,
            metadata,
        }
    }

    fn load_metadata(metadata_file: &Path) -> Vec<StorageEntry> {
        if !metadata_file.exists() {
            return Vec::new();
        }
        fs::read_to_string(metadata_file)
            .ok()
            .and_then(|raw| serde_json::from_str(&raw).ok())
            .unwrap_or_default()
    }

    fn save_metadata(&self) -> Result<(), String> {
        if let Some(parent) = self.metadata_file.parent() {
            fs::create_dir_all(parent).map_err(|e| e.to_string())?;
        }
        let json = serde_json::to_string_pretty(&self.metadata).map_err(|e| e.to_string())?;
        fs::write(&self.metadata_file, json).map_err(|e| e.to_string())
    }

    pub fn save_image(
        &mut self,
        image: &DynamicImage,
        pdf_path: &str,
        page: usize,
        coords: HashMap<String, f64>,
        ocr_text: &str,
    ) -> Result<String, String> {
        let simple = Uuid::new_v4().simple().to_string();
        let image_id = simple[..8].to_string();
        let filename = format!("{image_id}.png");

        fs::create_dir_all(&self.images_dir).map_err(|e| e.to_string())?;
        image
            .save_with_format(self.images_dir.join(&filename), image::ImageFormat::Png)
            .map_err(|e| e.to_string())?;

        self.metadata.push(StorageEntry {
            id: image_id.clone(),
            image: filename,
            pdf_path: pdf_path.to_string(),
            page,
            coords,
            ocr: ocr_text.to_string(),
            corrected: None,
            created_at: Local::now()
                .naive_local()
                .format("%Y-%m-%dT%H:%M:%S%.6f")
                .to_string(),
        });
        self.save_metadata()?;
        Ok(image_id)
    }

    pub fn update_text(
        &mut self,
        image_id: &str,
        new_text: &str,
        is_correction: bool,
    ) -> Result<(), String> {
        let Some(entry) = self.metadata.iter_mut().find(|e| e.id == image_id) else {
            return Err(format!("Image ID {image_id} not found"));
        };
        if is_correction {
            entry.corrected = Some(new_text.to_string());
        } else {
            entry.ocr = new_text.to_string();
        }
        self.save_metadata()
    }

    pub fn get_text(&self, image_id: &str) -> String {
        self.metadata
            .iter()
            .find(|e| e.id == image_id)
            .map(|e| match &e.corrected {
                Some(corr) if !corr.is_empty() => corr.clone(),
                _ => e.ocr.clone(),
            })
            .unwrap_or_default()
    }
}

pub struct OcrToStorage {
    pub storage: Storage,
}

impl Default for OcrToStorage {
    fn default() -> Self {
        Self::new("data")
    }
}

impl OcrToStorage {
    pub fn new(storage_root: impl AsRef<Path>) -> Self {
        Self {
            storage: Storage::new(storage_root),
        }
    }

    pub fn save_zones_batch(
        &mut self,
        pdf_path: &str,
        images: &[Option<DynamicImage>],
        regions: &[Region],
        texts: &[String],
    ) -> Result<Vec<Option<String>>, String> {
        let mut storage_ids = Vec::new();
        for ((img_opt, region), text) in images.iter().zip(regions.iter()).zip(texts.iter()) {
            let Some(img) = img_opt else {
                storage_ids.push(None);
                continue;
            };
            if img.width() == 0 || img.height() == 0 {
                storage_ids.push(None);
                continue;
            }

            let mut coords = HashMap::with_capacity(4);
            coords.insert("x".to_string(), region.x);
            coords.insert("y".to_string(), region.y);
            coords.insert("w".to_string(), region.w);
            coords.insert("h".to_string(), region.h);

            let sid = self
                .storage
                .save_image(img, pdf_path, region.page, coords, text)?;
            storage_ids.push(Some(sid));
        }
        Ok(storage_ids)
    }

    pub fn update_zone_text(&mut self, storage_id: &str, new_text: &str) -> Result<(), String> {
        if !storage_id.is_empty() {
            self.storage.update_text(storage_id, new_text, true)?;
        }
        Ok(())
    }

    pub fn get_text(&self, storage_id: &str) -> String {
        self.storage.get_text(storage_id)
    }
}
