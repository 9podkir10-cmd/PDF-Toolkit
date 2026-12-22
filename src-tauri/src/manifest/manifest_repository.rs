use std::fs::{self, File, OpenOptions};
use std::io::{BufReader, BufWriter, Write};
use std::path::{Path, PathBuf};

use chrono::Utc;
use fs2::FileExt;
use thiserror::Error;

use super::manifest_models::{Manifest, ManifestValidationError};

#[derive(Debug, Error)]
pub enum RepositoryError {
    #[error("Manifest file not found: {0}")]
    NotFound(PathBuf),

    #[error("I/O error: {0}")]
    Io(#[from] std::io::Error),

    #[error("Invalid manifest JSON: {0}")]
    Json(#[from] serde_json::Error),

    #[error("Manifest validation error: {0}")]
    Validation(#[from] ManifestValidationError),
}

pub struct ManifestRepository {
    path: PathBuf,
    lock_path: PathBuf,
}

impl ManifestRepository {
    pub fn new(path: impl AsRef<Path>) -> Self {
        let path = path.as_ref().to_path_buf();
        let mut lock_os = path.as_os_str().to_os_string();
        lock_os.push(".lock");
        let lock_path = PathBuf::from(lock_os);

        Self { path, lock_path }
    }

    pub fn find_manifest(pdf_path: impl AsRef<Path>) -> Option<PathBuf> {
        let current_dir = pdf_path.as_ref().parent()?;

        let manifest_path = current_dir.join("manifest.json");
        if manifest_path.exists() {
            return Some(manifest_path);
        }

        let parent_dir = current_dir.parent()?;
        let dir_name = current_dir.file_name()?.to_string_lossy();
        let hardlink_dir = parent_dir.join(format!("{}_hardlink", dir_name));
        let manifest_path = hardlink_dir.join("manifest.json");

        if hardlink_dir.exists() && manifest_path.exists() {
            return Some(manifest_path);
        }

        None
    }

    pub fn load(&self) -> Result<Manifest, RepositoryError> {
        if !self.path.exists() {
            return Err(RepositoryError::NotFound(self.path.clone()));
        }

        let file = File::open(&self.path)?;
        let reader = BufReader::new(file);
        let manifest: Manifest = serde_json::from_reader(reader)?;
        manifest.validate()?;

        Ok(manifest)
    }

    pub fn save(&self, manifest: &mut Manifest) -> Result<(), RepositoryError> {
        if let Some(parent) = self.lock_path.parent() {
            if !parent.as_os_str().is_empty() {
                fs::create_dir_all(parent)?;
            }
        }

        let lock_file = OpenOptions::new()
            .create(true)
            .write(true)
            .truncate(false)
            .open(&self.lock_path)?;

        lock_file.lock_exclusive()?;

        manifest.updated_at = Utc::now();
        manifest.validate()?;

        let file = File::create(&self.path)?;
        let mut writer = BufWriter::new(file);
        serde_json::to_writer_pretty(&mut writer, manifest)?;
        writer.flush()?;

        lock_file.unlock()?;
        Ok(())
    }

    pub fn exists(&self) -> bool {
        self.path.exists()
    }

    pub fn path(&self) -> &Path {
        &self.path
    }
}
