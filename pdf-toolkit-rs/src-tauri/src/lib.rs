use std::path::PathBuf;

use base64::{engine::general_purpose, Engine as _};

pub mod config;
pub mod export_properties;
pub mod manifest;
pub mod pdf_service;

use crate::config::{Config, ConfigService};
use crate::export_properties::dedup::{DirectoryNormalizer, NormalizationResult};
use crate::export_properties::export::scan_and_export;
use crate::export_properties::patch::{self, Patch};
use crate::export_properties::split::{extract_pages, process_all_pdfs};

#[tauri::command]
fn greet(name: String) -> String {
    format!("Hello, {}! You've been greeted from Rust via Tauri.", name)
}

#[tauri::command]
fn open_pdf(path: String) -> Result<usize, String> {
    let service = pdf_service::PDFViewerService::new();
    service.get_page_count(&path)
}

#[tauri::command]
fn render_page(path: String, page_index: usize) -> Result<String, String> {
    let service = pdf_service::PDFViewerService::new();
    let bytes = service.render_page(&path, page_index)?;
    let b64 = general_purpose::STANDARD.encode(&bytes);
    Ok(b64)
}

#[tauri::command]
fn search_pdf(
    path: String,
    page_index: usize,
    query: String,
) -> Result<Vec<pdf_service::SearchMatch>, String> {
    let service = pdf_service::PDFViewerService::new();
    service.search_page(&path, page_index, &query)
}

#[tauri::command]
fn load_settings() -> Result<Config, String> {
    let mut service = ConfigService::default();
    Ok(service.get_config())
}

#[tauri::command]
fn save_settings(config: Config) -> Result<Config, String> {
    let mut service = ConfigService::default();
    service.save_config(config).map_err(|e| format!("{e:#}"))
}

#[tauri::command]
async fn run_dedup(input_path: String) -> Result<NormalizationResult, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let mut normalizer =
            DirectoryNormalizer::new(PathBuf::from(input_path)).map_err(|e| e.to_string())?;
        normalizer.normalize_structure().map_err(|e| e.to_string())
    })
    .await
    .map_err(|e| format!("Background task error: {e}"))?
}

#[tauri::command]
async fn run_split(
    input_path: String,
    output_dir: Option<String>,
    split_by: String,
    pages: Option<String>,
    patch_mode: Option<String>,
) -> Result<String, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let input = PathBuf::from(input_path.trim());
        let out = output_dir
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .map(PathBuf::from);

        match split_by.as_str() {
            "barcode" => {
                let mode = patch_mode
                    .map(|s| s.trim().to_string())
                    .filter(|s| !s.is_empty())
                    .ok_or_else(|| "Select a barcode mode.".to_string())?;

                patch::run(Patch {
                    input,
                    output: out,
                    mode: mode.clone(),
                })
                .map_err(|e| format!("{e:#}"))?;

                Ok(format!("Finished barcode split ({mode})."))
            }
            _ => {
                let spec = pages
                    .map(|s| s.trim().to_string())
                    .filter(|s| !s.is_empty())
                    .ok_or_else(|| "Specify pages to extract.".to_string())?;

                if input.is_file() {
                    let saved =
                        extract_pages(&input, out.as_deref(), &spec).map_err(|e| format!("{e:#}"))?;
                    Ok(format!("Saved: {}", saved.display()))
                } else if input.is_dir() {
                    let files = process_all_pdfs(&input, out.as_deref(), &spec)
                        .map_err(|e| format!("{e:#}"))?;
                    Ok(format!("Processed {} PDF file(s).", files.len()))
                } else {
                    Err(format!(
                        "Input path must be a PDF file or folder: {}",
                        input.display()
                    ))
                }
            }
        }
    })
    .await
    .map_err(|e| format!("Background task error: {e}"))?
}

#[tauri::command]
async fn run_export(
    input_path: String,
    output_path: Option<String>,
    format: String,
    columns: Option<String>,
) -> Result<String, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let input = PathBuf::from(input_path.trim());
        let out = output_path
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .map(PathBuf::from);
        let parsed_cols: Option<Vec<String>> = columns
            .map(|s| {
                s.split(',')
                    .map(|c| c.trim().to_string())
                    .filter(|c| !c.is_empty())
                    .collect::<Vec<_>>()
            })
            .filter(|v| !v.is_empty());

        scan_and_export(&input, out.as_deref(), &format, parsed_cols.as_deref())
            .map_err(|e| format!("{e:#}"))
    })
    .await
    .map_err(|e| format!("Background task error: {e}"))?
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let _ = ConfigService::default().get_config();

    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_dialog::init())
        .invoke_handler(tauri::generate_handler![
            greet,
            open_pdf,
            render_page,
            search_pdf,
            load_settings,
            save_settings,
            run_dedup,
            run_split,
            run_export,
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}