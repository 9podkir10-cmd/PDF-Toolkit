use std::collections::HashMap;
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Error)]
pub enum ManifestValidationError {
    #[error("updated_at ({updated_at}) не может быть раньше created_at ({created_at})")]
    InvalidTimestampOrder {
        created_at: DateTime<Utc>,
        updated_at: DateTime<Utc>,
    },
    #[error("Этап дедупликации должен быть от 0 до 4, получено: {0}")]
    InvalidDeduplicationStage(u8),
    #[error("Размер файла должен быть больше 0")]
    InvalidFileSize,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
pub enum OcrStatus {
    Pending,
    Completed,
    Failed,
}

impl Default for OcrStatus {
    fn default() -> Self {
        Self::Pending
    }
}

#[derive(Debug, Clone, Default, Serialize, Deserialize, PartialEq, Eq)]
#[serde(default)]
pub struct DeduplicationInfo {
    /// Этап обработки дедупликации (0-4)
    pub stage: u8,
    /// Является ли файл дубликатом
    pub is_duplicate: bool,
    /// ID оригинального файла, если это дубликат
    pub links_to: Option<String>,
    /// ID файлов-дубликатов, если это оригинал
    #[serde(deserialize_with = "deserialize_null_default")]
    pub linked_files: Vec<String>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize, PartialEq, Eq)]
#[serde(default)]
pub struct OcrInfo {
    /// Статус OCR: pending, completed, failed
    pub status: OcrStatus,
    /// Был ли текст успешно распознан
    pub is_recognized: bool,
    /// Имя использованного OCR-шаблона
    pub used_template: Option<String>,
    /// Список распознанных текстов из зон
    pub zone_texts: Vec<String>,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize, PartialEq, Eq)]
#[serde(default)]
pub struct StructureInfo {
    /// Был ли файл структурирован
    pub structured: bool,
    /// Использованная структура для именования
    pub used_structure: Option<String>,
    /// Относительный путь, куда был перемещён файл
    pub moved_to: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct FileRecord {
    /// Имя файла
    pub filename: String,
    /// Полный путь к исходному файлу
    pub original_path: String,
    /// Размер файла в байтах
    pub size: u64,
    /// Хеш-сумма файла SHA-256
    #[serde(default)]
    pub hash: Option<String>,

    #[serde(default)]
    pub deduplication: DeduplicationInfo,
    #[serde(default)]
    pub ocr: OcrInfo,
    #[serde(default)]
    pub structure: StructureInfo,
}

impl FileRecord {
    pub fn new(filename: impl Into<String>, original_path: impl Into<String>, size: u64) -> Self {
        Self {
            filename: filename.into(),
            original_path: original_path.into(),
            size,
            hash: None,
            deduplication: DeduplicationInfo::default(),
            ocr: OcrInfo::default(),
            structure: StructureInfo::default(),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct SourceConfig {
    /// Путь к исходной папке с документами
    pub directory: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct OutputConfig {
    /// Путь к папке для структурированных файлов (hardlink)
    pub directory: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize, PartialEq, Eq)]
#[serde(default)]
pub struct Statistics {
    /// Общее количество файлов
    pub total: usize,
    /// Количество уникальных файлов
    pub unique: usize,
    /// Количество файлов-дубликатов
    pub duplicates: usize,
    /// Количество файлов с ошибками
    pub errors: usize,
    /// Общий размер всех файлов в байтах
    pub total_size_bytes: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Manifest {
    /// Версия схемы манифеста
    #[serde(default = "default_schema_version")]
    pub schema_version: u32,
    /// Уникальный идентификатор манифеста
    #[serde(default = "generate_manifest_id")]
    pub manifest_id: String,
    /// Дата и время создания манифеста
    #[serde(default = "Utc::now")]
    pub created_at: DateTime<Utc>,
    /// Дата и время последнего обновления
    #[serde(default = "Utc::now")]
    pub updated_at: DateTime<Utc>,

    /// Конфигурация источника
    pub source: SourceConfig,
    /// Конфигурация вывода
    pub output: OutputConfig,

    /// Статистика обработки
    #[serde(default)]
    pub stats: Statistics,
    /// Словарь записей о файлах (ключ — ID файла)
    #[serde(default)]
    pub records: HashMap<String, FileRecord>,
    /// Список ошибок, возникших при обработке
    #[serde(default)]
    pub errors: Vec<HashMap<String, Value>>,
}

impl Manifest {
    /// Аналог конструктора Manifest(source=..., output=...) с дефолтными полями
    pub fn new(source_dir: impl Into<String>, output_dir: impl Into<String>) -> Self {
        let now = Utc::now();
        Self {
            schema_version: default_schema_version(),
            manifest_id: generate_manifest_id(),
            created_at: now,
            updated_at: now,
            source: SourceConfig {
                directory: source_dir.into(),
            },
            output: OutputConfig {
                directory: output_dir.into(),
            },
            stats: Statistics::default(),
            records: HashMap::new(),
            errors: Vec::new(),
        }
    }

    /// Аналог @field_validator из Pydantic — вызывать после десериализации или перед сохранением
    pub fn validate(&self) -> Result<(), ManifestValidationError> {
        if self.updated_at < self.created_at {
            return Err(ManifestValidationError::InvalidTimestampOrder {
                created_at: self.created_at,
                updated_at: self.updated_at,
            });
        }

        for record in self.records.values() {
            if record.size == 0 {
                return Err(ManifestValidationError::InvalidFileSize);
            }
            if record.deduplication.stage > 4 {
                return Err(ManifestValidationError::InvalidDeduplicationStage(
                    record.deduplication.stage,
                ));
            }
        }

        Ok(())
    }
}

fn default_schema_version() -> u32 {
    2
}

fn generate_manifest_id() -> String {
    Uuid::new_v4().simple().to_string()
}

/// Защита на случай, если в JSON придет `"linked_files": null` (как в примере из схемы),
/// чтобы serde превратил его в пустой Vec вместо ошибки десериализации.
fn deserialize_null_default<'de, D, T>(deserializer: D) -> Result<T, D::Error>
where
    T: Default + Deserialize<'de>,
    D: serde::Deserializer<'de>,
{
    let opt = Option::deserialize(deserializer)?;
    Ok(opt.unwrap_or_default())
}
