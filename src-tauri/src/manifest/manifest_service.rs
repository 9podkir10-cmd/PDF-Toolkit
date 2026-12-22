use chrono::Utc;
use serde_json::json;
use std::collections::HashMap;
use thiserror::Error;
use uuid::Uuid;

use super::manifest_models::{
    DeduplicationInfo, FileRecord, Manifest, OcrInfo, Statistics, StructureInfo,
};
use super::manifest_repository::{ManifestRepository, RepositoryError};

#[derive(Debug, Error)]
pub enum ServiceError {
    #[error("Manifest not loaded")]
    ManifestNotLoaded,

    #[error(transparent)]
    Repository(#[from] RepositoryError),
}

pub struct ManifestService {
    repo: ManifestRepository,
    manifest: Option<Manifest>,
}

impl ManifestService {
    pub fn new(repo: ManifestRepository) -> Self {
        Self {
            repo,
            manifest: None,
        }
    }

    pub fn load_or_create(
        &mut self,
        source_dir: impl Into<String>,
        output_dir: impl Into<String>,
        total: usize,
    ) -> Result<&Manifest, ServiceError> {
        if self.repo.exists() {
            let loaded = self.repo.load()?;
            self.manifest = Some(loaded);
            Ok(self.manifest.as_ref().unwrap())
        } else {
            self.create(source_dir, output_dir, total)
        }
    }

    pub fn create(
        &mut self,
        source_dir: impl Into<String>,
        output_dir: impl Into<String>,
        total: usize,
    ) -> Result<&Manifest, ServiceError> {
        let mut manifest = Manifest::new(source_dir, output_dir);
        manifest.stats.total = total;

        self.repo.save(&mut manifest)?;
        self.manifest = Some(manifest);
        Ok(self.manifest.as_ref().unwrap())
    }

    pub fn save(&mut self) -> Result<(), ServiceError> {
        if let Some(manifest) = &mut self.manifest {
            self.repo.save(manifest)?;
        }
        Ok(())
    }

    #[allow(clippy::too_many_arguments)]
    pub fn add_record(
        &mut self,
        filename: impl Into<String>,
        original_path: impl Into<String>,
        size: u64,
        stage: u8,
        hash_value: Option<String>,
        is_duplicate: bool,
        links_to: Option<String>,
    ) -> Result<String, ServiceError> {
        let manifest = self
            .manifest
            .as_mut()
            .ok_or(ServiceError::ManifestNotLoaded)?;

        let record_id = Uuid::new_v4().simple().to_string();
        let record = FileRecord {
            filename: filename.into(),
            original_path: original_path.into(),
            size,
            hash: Some(hash_value.unwrap_or_default()),
            deduplication: DeduplicationInfo {
                stage,
                is_duplicate,
                links_to,
                linked_files: Vec::new(),
            },
            ocr: OcrInfo::default(),
            structure: StructureInfo::default(),
        };

        manifest.records.insert(record_id.clone(), record);
        self.update_stats();

        Ok(record_id)
    }

    pub fn get_record(&self, record_id: &str) -> Option<&FileRecord> {
        self.manifest.as_ref()?.records.get(record_id)
    }

    pub fn get_record_mut(&mut self, record_id: &str) -> Option<&mut FileRecord> {
        self.manifest
            .as_mut()
            .and_then(|m| m.records.get_mut(record_id))
    }

    pub fn link_duplicate(&mut self, duplicate_id: &str, original_id: &str) {
        let Some(manifest) = &mut self.manifest else {
            return;
        };

        if !manifest.records.contains_key(duplicate_id)
            || !manifest.records.contains_key(original_id)
        {
            return;
        }

        if let Some(dup) = manifest.records.get_mut(duplicate_id) {
            dup.deduplication.is_duplicate = true;
            dup.deduplication.links_to = Some(original_id.to_string());
        }

        if let Some(orig) = manifest.records.get_mut(original_id) {
            if !orig
                .deduplication
                .linked_files
                .iter()
                .any(|id| id == duplicate_id)
            {
                orig.deduplication
                    .linked_files
                    .push(duplicate_id.to_string());
            }
        }

        self.update_stats();
    }

    pub fn add_error(&mut self, path: impl Into<String>, stage: u8, error: impl Into<String>) {
        let Some(manifest) = &mut self.manifest else {
            return;
        };

        let mut err_entry = HashMap::new();
        err_entry.insert("path".to_string(), json!(path.into()));
        err_entry.insert("stage".to_string(), json!(stage));
        err_entry.insert("error".to_string(), json!(error.into()));
        err_entry.insert("timestamp".to_string(), json!(Utc::now().to_rfc3339()));

        manifest.errors.push(err_entry);
        manifest.stats.errors += 1;
    }

    pub fn get_manifest(&self) -> Option<&Manifest> {
        self.manifest.as_ref()
    }

    pub fn get_manifest_mut(&mut self) -> Option<&mut Manifest> {
        self.manifest.as_mut()
    }

    pub fn get_stats(&self) -> Statistics {
        self.manifest
            .as_ref()
            .map(|m| m.stats.clone())
            .unwrap_or_default()
    }

    fn update_stats(&mut self) {
        let Some(manifest) = &mut self.manifest else {
            return;
        };

        let total = manifest.records.len();
        let unique = manifest
            .records
            .values()
            .filter(|r| !r.deduplication.is_duplicate)
            .count();
        let duplicates = total - unique;
        let total_size: u64 = manifest.records.values().map(|r| r.size).sum();

        manifest.stats.total = total;
        manifest.stats.unique = unique;
        manifest.stats.duplicates = duplicates;
        manifest.stats.total_size_bytes = total_size;
    }

    pub fn load(&mut self) -> Result<Option<&Manifest>, ServiceError> {
        match self.repo.load() {
            Ok(loaded) => {
                self.manifest = Some(loaded);
                Ok(self.manifest.as_ref())
            }
            Err(RepositoryError::NotFound(_)) => Ok(None),
            Err(e) => Err(ServiceError::Repository(e)),
        }
    }

    pub fn exists(&self) -> bool {
        self.repo.exists()
    }
}
