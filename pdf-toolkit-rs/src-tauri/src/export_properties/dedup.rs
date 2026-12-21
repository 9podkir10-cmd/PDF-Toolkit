use std::collections::HashMap;
use std::fs::{self, File};
use std::io::{BufReader, Read};
use std::path::{Path, PathBuf};

use rayon::prelude::*;
use same_file::is_same_file;
use serde::Serialize;
use sha2::{Digest, Sha256};
use thiserror::Error;
use walkdir::WalkDir;

use crate::manifest::{
    get_manifest_service, FileRecord, ManifestService, ServiceError, Statistics,
};

#[derive(Debug, Error)]
pub enum DeduplicateError {
    #[error("В папке {0} нет PDF файлов!")]
    NoPdfFiles(PathBuf),

    #[error("Не удалось определить имя или родительскую папку для: {0}")]
    InvalidSourcePath(PathBuf),

    #[error("I/O error: {0}")]
    Io(#[from] std::io::Error),

    #[error("Manifest service error: {0}")]
    Service(#[from] ServiceError),
}

#[derive(Debug, Clone)]
struct PdfFileInfo {
    path: PathBuf,
    size: u64,
    record_id: Option<String>,
}

#[derive(Debug, Serialize)]
pub struct StructureSummary {
    pub source_dir: String,
    pub output_dir: String,
    pub manifest_path: String,
    pub total_files: usize,
    pub unique_files: usize,
    pub duplicate_files: usize,
}

#[derive(Debug, Serialize)]
pub struct NormalizationResult {
    pub unique: HashMap<String, FileRecord>,
    pub duplicates: HashMap<String, FileRecord>,
    pub stats: Statistics,
    pub structure: StructureSummary,
}

pub struct DirectoryNormalizer {
    source_dir: PathBuf,
    output_dir: PathBuf,
    manifest_path: PathBuf,
    manifest_service: ManifestService,
    pdf_files: Vec<PdfFileInfo>,
}

impl DirectoryNormalizer {
    pub fn new(source_dir: impl AsRef<Path>) -> Result<Self, DeduplicateError> {
        let source_dir = source_dir.as_ref().to_path_buf();
        let parent = source_dir
            .parent()
            .ok_or_else(|| DeduplicateError::InvalidSourcePath(source_dir.clone()))?;
        let dir_name = source_dir
            .file_name()
            .ok_or_else(|| DeduplicateError::InvalidSourcePath(source_dir.clone()))?
            .to_string_lossy();

        let output_dir = parent.join(format!("{}_hardlink", dir_name));
        let manifest_path = output_dir.join("manifest.json");
        let manifest_service = get_manifest_service(&manifest_path);

        let pdf_files = Self::discover_all_pdfs(&source_dir, &output_dir);
        if pdf_files.is_empty() {
            return Err(DeduplicateError::NoPdfFiles(source_dir));
        }

        fs::create_dir_all(&output_dir)?;

        Ok(Self {
            source_dir,
            output_dir,
            manifest_path,
            manifest_service,
            pdf_files,
        })
    }

    fn discover_all_pdfs(source_dir: &Path, output_dir: &Path) -> Vec<PdfFileInfo> {
        let mut pdf_files = Vec::new();

        for entry in WalkDir::new(source_dir).into_iter().filter_map(Result::ok) {
            let path = entry.path();
            if !path.is_file() {
                continue;
            }
            if path.starts_with(output_dir) {
                continue;
            }

            let is_pdf = path
                .extension()
                .and_then(|ext| ext.to_str())
                .map(|ext| ext.eq_ignore_ascii_case("pdf"))
                .unwrap_or(false);

            if !is_pdf {
                continue;
            }

            if let Ok(meta) = entry.metadata() {
                let size = meta.len();
                if size > 0 {
                    pdf_files.push(PdfFileInfo {
                        path: path.to_path_buf(),
                        size,
                        record_id: None,
                    });
                }
            }
        }

        pdf_files.sort_by(|a, b| {
            path_to_posix(&a.path)
                .to_lowercase()
                .cmp(&path_to_posix(&b.path).to_lowercase())
        });

        pdf_files
    }

    fn calculate_file_hash(file_path: &Path, bytes_count: Option<usize>) -> Result<String, String> {
        let file = File::open(file_path)
            .map_err(|e| format!("Не удалось открыть файл {}: {}", file_path.display(), e))?;
        let mut reader = BufReader::new(file);
        let mut hasher = Sha256::new();

        if let Some(limit) = bytes_count {
            let mut buffer = vec![0u8; limit];
            let bytes_read = reader
                .read(&mut buffer)
                .map_err(|e| format!("Ошибка чтения {}: {}", file_path.display(), e))?;
            hasher.update(&buffer[..bytes_read]);
        } else {
            let mut buffer = [0u8; 65536];
            loop {
                let bytes_read = reader
                    .read(&mut buffer)
                    .map_err(|e| format!("Ошибка чтения {}: {}", file_path.display(), e))?;
                if bytes_read == 0 {
                    break;
                }
                hasher.update(&buffer[..bytes_read]);
            }
        }

        Ok(format!("{:x}", hasher.finalize()))
    }

    fn compare_byte_by_byte(file1_path: &Path, file2_path: &Path) -> bool {
        let (Ok(f1), Ok(f2)) = (File::open(file1_path), File::open(file2_path)) else {
            return false;
        };

        let mut r1 = BufReader::new(f1);
        let mut r2 = BufReader::new(f2);
        let mut buf1 = [0u8; 65536];
        let mut buf2 = [0u8; 65536];

        loop {
            let (Ok(n1), Ok(n2)) = (r1.read(&mut buf1), r2.read(&mut buf2)) else {
                return false;
            };
            if n1 != n2 || buf1[..n1] != buf2[..n2] {
                return false;
            }
            if n1 == 0 {
                return true;
            }
        }
    }

    fn create_hardlink(source_path: &Path, target_path: &Path) -> Result<PathBuf, std::io::Error> {
        if let Some(parent) = target_path.parent() {
            fs::create_dir_all(parent)?;
        }

        let mut candidate = target_path.to_path_buf();
        let mut counter = 0usize;

        let stem = target_path
            .file_stem()
            .and_then(|s| s.to_str())
            .unwrap_or("file");
        let ext = target_path
            .extension()
            .and_then(|e| e.to_str())
            .unwrap_or("pdf");
        let parent = target_path.parent().unwrap_or_else(|| Path::new(""));

        loop {
            match fs::hard_link(source_path, &candidate) {
                Ok(()) => return Ok(candidate),
                Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => {
                    if is_same_file(source_path, &candidate).unwrap_or(false) {
                        return Ok(candidate);
                    }
                    counter += 1;
                    candidate = parent.join(format!("{}_{}.{}", stem, counter, ext));
                }
                Err(e) => return Err(e),
            }
        }
    }

    fn generate_filename(
        file_info: &PdfFileInfo,
        stage: u8,
        hash_value: Option<&str>,
    ) -> Result<String, DeduplicateError> {
        let stem = file_info
            .path
            .file_stem()
            .and_then(|s| s.to_str())
            .unwrap_or("document");
        let size = file_info.size;

        match stage {
            1 => Ok(format!("{}_{}.pdf", stem, size)),
            2 => {
                let partial = hash_value.unwrap_or_default();
                let prefix: String = partial.chars().take(8).collect();
                Ok(format!("{}_{}_{}.pdf", stem, size, prefix))
            }
            3 | 4 => {
                let full = hash_value.unwrap_or_default();
                Ok(format!("{}.pdf", full))
            }
            _ => unreachable!("Неизвестный этап: {}", stage),
        }
    }

    fn add_to_manifest(
        &mut self,
        file_info: &PdfFileInfo,
        new_name: &str,
        stage: u8,
        hash_value: Option<String>,
        is_duplicate: bool,
        links_to: Option<String>,
    ) -> Result<String, DeduplicateError> {
        let id = self.manifest_service.add_record(
            new_name,
            path_to_posix(&file_info.path),
            file_info.size,
            stage,
            hash_value,
            is_duplicate,
            links_to,
        )?;
        Ok(id)
    }

    fn stage1_group_by_size(&self) -> HashMap<u64, Vec<PdfFileInfo>> {
        let mut size_groups: HashMap<u64, Vec<PdfFileInfo>> = HashMap::new();
        for file_info in &self.pdf_files {
            size_groups
                .entry(file_info.size)
                .or_default()
                .push(file_info.clone());
        }
        size_groups
    }

    fn stage2_partial_hash(
        &mut self,
        size_groups: HashMap<u64, Vec<PdfFileInfo>>,
    ) -> Result<HashMap<(u64, String), Vec<PdfFileInfo>>, DeduplicateError> {
        let mut partial_hash_groups: HashMap<(u64, String), Vec<PdfFileInfo>> = HashMap::new();
        let mut files_to_hash: Vec<(u64, PdfFileInfo)> = Vec::new();

        for (size_key, mut files) in size_groups {
            if files.len() == 1 {
                let file_info = files.remove(0);
                let new_name = Self::generate_filename(&file_info, 1, None)?;
                let target_path = self.output_dir.join(&new_name);
                Self::create_hardlink(&file_info.path, &target_path)?;
                self.add_to_manifest(&file_info, &new_name, 1, None, false, None)?;
            } else {
                for file_info in files {
                    files_to_hash.push((size_key, file_info));
                }
            }
        }

        if files_to_hash.is_empty() {
            return Ok(partial_hash_groups);
        }

        let hashed_results: Vec<(u64, PdfFileInfo, Result<String, String>)> = files_to_hash
            .into_par_iter()
            .map(|(size_key, info)| {
                let res = Self::calculate_file_hash(&info.path, Some(4096));
                (size_key, info, res)
            })
            .collect();

        for (size_key, file_info, res) in hashed_results {
            match res {
                Ok(partial_hash) => {
                    partial_hash_groups
                        .entry((size_key, partial_hash))
                        .or_default()
                        .push(file_info);
                }
                Err(err_msg) => {
                    self.manifest_service
                        .add_error(file_info.path.to_string_lossy(), 2, err_msg);
                }
            }
        }

        for group in partial_hash_groups.values_mut() {
            group.sort_by(|a, b| {
                path_to_posix(&a.path)
                    .to_lowercase()
                    .cmp(&path_to_posix(&b.path).to_lowercase())
            });
        }

        Ok(partial_hash_groups)
    }

    fn stage3_full_hash(
        &mut self,
        partial_hash_groups: HashMap<(u64, String), Vec<PdfFileInfo>>,
    ) -> Result<HashMap<String, Vec<PdfFileInfo>>, DeduplicateError> {
        let mut full_hash_groups: HashMap<String, Vec<PdfFileInfo>> = HashMap::new();
        let mut files_to_hash: Vec<PdfFileInfo> = Vec::new();

        for ((_, partial_hash), mut files) in partial_hash_groups {
            if files.len() == 1 {
                let file_info = files.remove(0);
                let new_name = Self::generate_filename(&file_info, 2, Some(&partial_hash))?;
                let target_path = self.output_dir.join(&new_name);
                Self::create_hardlink(&file_info.path, &target_path)?;
                self.add_to_manifest(&file_info, &new_name, 2, Some(partial_hash), false, None)?;
            } else {
                files_to_hash.extend(files);
            }
        }

        if files_to_hash.is_empty() {
            return Ok(full_hash_groups);
        }

        let hashed_results: Vec<(PdfFileInfo, Result<String, String>)> = files_to_hash
            .into_par_iter()
            .map(|info| {
                let res = Self::calculate_file_hash(&info.path, None);
                (info, res)
            })
            .collect();

        for (file_info, res) in hashed_results {
            match res {
                Ok(full_hash) => {
                    full_hash_groups
                        .entry(full_hash)
                        .or_default()
                        .push(file_info);
                }
                Err(err_msg) => {
                    self.manifest_service
                        .add_error(file_info.path.to_string_lossy(), 3, err_msg);
                }
            }
        }

        for group in full_hash_groups.values_mut() {
            group.sort_by(|a, b| {
                path_to_posix(&a.path)
                    .to_lowercase()
                    .cmp(&path_to_posix(&b.path).to_lowercase())
            });
        }

        Ok(full_hash_groups)
    }

    fn stage4_byte_by_byte(
        &mut self,
        full_hash_groups: HashMap<String, Vec<PdfFileInfo>>,
    ) -> Result<(), DeduplicateError> {
        for (full_hash, mut files) in full_hash_groups {
            if files.len() == 1 {
                let file_info = files.remove(0);
                let new_name = Self::generate_filename(&file_info, 3, Some(&full_hash))?;
                let target_path = self.output_dir.join(&new_name);
                Self::create_hardlink(&file_info.path, &target_path)?;
                self.add_to_manifest(&file_info, &new_name, 3, Some(full_hash), false, None)?;
            } else {
                let (mut unique_files, duplicate_pairs) = Self::separate_unique_and_duplicates(files);
                self.process_unique_files(&mut unique_files, &full_hash)?;
                self.process_duplicates(&duplicate_pairs, &unique_files, &full_hash)?;
            }
        }
        Ok(())
    }

    fn separate_unique_and_duplicates(
        files: Vec<PdfFileInfo>,
    ) -> (Vec<PdfFileInfo>, Vec<(PdfFileInfo, usize)>) {
        let mut unique_files: Vec<PdfFileInfo> = Vec::new();
        let mut duplicate_pairs: Vec<(PdfFileInfo, usize)> = Vec::new();

        for file_info in files {
            let mut found_orig_idx = None;
            for (idx, unique_file) in unique_files.iter().enumerate() {
                if Self::compare_byte_by_byte(&file_info.path, &unique_file.path) {
                    found_orig_idx = Some(idx);
                    break;
                }
            }
            if let Some(orig_idx) = found_orig_idx {
                duplicate_pairs.push((file_info, orig_idx));
            } else {
                unique_files.push(file_info);
            }
        }

        (unique_files, duplicate_pairs)
    }

    fn process_unique_files(
        &mut self,
        unique_files: &mut [PdfFileInfo],
        full_hash: &str,
    ) -> Result<(), DeduplicateError> {
        for file_info in unique_files.iter_mut() {
            let mut new_name = Self::generate_filename(file_info, 4, Some(full_hash))?;
            let mut target_path = self.output_dir.join(&new_name);
            let mut counter = 0usize;

            while target_path.exists() {
                counter += 1;
                new_name = format!("{}_{}.pdf", full_hash, counter);
                target_path = self.output_dir.join(&new_name);
            }

            Self::create_hardlink(&file_info.path, &target_path)?;
            let record_id = self.add_to_manifest(
                file_info,
                &new_name,
                4,
                Some(full_hash.to_string()),
                false,
                None,
            )?;
            file_info.record_id = Some(record_id);
        }
        Ok(())
    }

    fn process_duplicates(
        &mut self,
        duplicate_pairs: &[(PdfFileInfo, usize)],
        unique_files: &[PdfFileInfo],
        full_hash: &str,
    ) -> Result<(), DeduplicateError> {
        for (file_info, orig_idx) in duplicate_pairs {
            let Some(original_record_id) = &unique_files[*orig_idx].record_id else {
                continue;
            };
            let Some(original_record) = self.manifest_service.get_record(original_record_id) else {
                continue;
            };

            let dup_counter = original_record.deduplication.linked_files.len() + 1;
            let dup_name = format!("{}_dup{}.pdf", full_hash, dup_counter);
            
            let duplicate_record_id = self.add_to_manifest(
                file_info,
                &dup_name,
                4,
                Some(full_hash.to_string()),
                true,
                Some(original_record_id.clone()),
            )?;
            
            self.manifest_service
                .link_duplicate(&duplicate_record_id, original_record_id);
        }
        Ok(())
    }

    fn build_result(&self) -> NormalizationResult {
        let mut unique = HashMap::new();
        let mut duplicates = HashMap::new();

        if let Some(manifest) = self.manifest_service.get_manifest() {
            for record in manifest.records.values() {
                if record.deduplication.is_duplicate {
                    duplicates.insert(record.filename.clone(), record.clone());
                } else {
                    unique.insert(record.filename.clone(), record.clone());
                }
            }
        }

        let stats = self.manifest_service.get_stats();
        
        NormalizationResult {
            unique,
            duplicates,
            structure: StructureSummary {
                source_dir: path_to_posix(&self.source_dir),
                output_dir: path_to_posix(&self.output_dir),
                manifest_path: path_to_posix(&self.manifest_path),
                total_files: stats.total,
                unique_files: stats.unique,
                duplicate_files: stats.duplicates,
            },
            stats,
        }
    }

    pub fn normalize_structure(&mut self) -> Result<NormalizationResult, DeduplicateError> {
        if self.output_dir.exists() && self.manifest_path.exists() {
            self.manifest_service.load_or_create(
                path_to_posix(&self.source_dir),
                path_to_posix(&self.output_dir),
                self.pdf_files.len(),
            )?;
            return Ok(self.build_result());
        }

        fs::create_dir_all(&self.output_dir)?;
        self.manifest_service.create(
            path_to_posix(&self.source_dir),
            path_to_posix(&self.output_dir),
            self.pdf_files.len(),
        )?;

        let size_groups = self.stage1_group_by_size();
        let partial_hash_groups = self.stage2_partial_hash(size_groups)?;
        let full_hash_groups = self.stage3_full_hash(partial_hash_groups)?;
        self.stage4_byte_by_byte(full_hash_groups)?;
        
        self.manifest_service.save()?;
        Ok(self.build_result())
    }
}

fn path_to_posix(path: &Path) -> String {
    path.to_string_lossy().replace('\\', "/")
}
