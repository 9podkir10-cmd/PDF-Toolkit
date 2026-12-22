use std::path::PathBuf;

use crate::export_properties::dedup::{DirectoryNormalizer, NormalizationResult};

#[tauri::command]
pub async fn run_dedup(input_path: String) -> Result<NormalizationResult, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let mut normalizer =
            DirectoryNormalizer::new(PathBuf::from(input_path)).map_err(|e| e.to_string())?;
        normalizer.normalize_structure().map_err(|e| e.to_string())
    })
    .await
    .map_err(|e| format!("Ошибка фоновой задачи: {e}"))?
}
