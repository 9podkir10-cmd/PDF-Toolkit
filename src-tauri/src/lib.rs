use std::path::PathBuf;
use std::sync::{Arc, Mutex};

use base64::{Engine as _, engine::general_purpose};
use serde::Serialize;
use tauri::Manager;

pub mod config;
pub mod export_properties;
pub mod indexing;
pub mod manifest;
pub mod pdf_viewer;
pub mod search;

use crate::config::{Config, ConfigService};
use crate::export_properties::dedup::{DirectoryNormalizer, NormalizationResult};
use crate::export_properties::export::scan_and_export;
use crate::export_properties::patch::{self, Patch};
use crate::export_properties::split::{extract_pages, process_all_pdfs};
use crate::indexing::{IndexingService, RecognizedZone, Region, StructureResult};
use crate::pdf_viewer::{PdfViewerService, SearchMatch, VIEWER_DPI, WordInfo, bind_pdfium};
use crate::search::{SearchResult, SearchService, SemanticSearchService, rrf_fuse_weighted};

struct SemanticState(Arc<Mutex<SemanticSearchService>>);
struct IndexingState(Arc<Mutex<IndexingService>>);

#[tauri::command]
async fn search_document(path: String, query: String) -> Result<Vec<SearchResult>, String> {
    tauri::async_runtime::spawn_blocking(move || {
        SearchService::default().search_in_file(&path, &query)
    })
    .await
    .map_err(|e| format!("Background task error: {e}"))?
}

#[tauri::command]
async fn hybrid_search_document(
    state: tauri::State<'_, SemanticState>,
    path: String,
    query: String,
) -> Result<Vec<SearchResult>, String> {
    let semantic_arc = Arc::clone(&state.0);
    tauri::async_runtime::spawn_blocking(move || {
        let exact = SearchService::default().search_in_file(&path, &query)?;
        let semantic = semantic_arc
            .lock()
            .map_err(|_| "Semantic search lock poisoned".to_string())?
            .search_as_results(&query, Some(&path), 5)
            .unwrap_or_default();

        Ok(rrf_fuse_weighted(exact, semantic, 0.9, 0.1, 60, 2.0))
    })
    .await
    .map_err(|e| format!("Background task error: {e}"))?
}

#[derive(Serialize)]
struct PagePayload {
    image_base64: String,
    words: Vec<WordInfo>,
}

#[derive(Serialize)]
struct ApplyActionPayload {
    next_pdf_path: Option<String>,
    is_finished: bool,
}

#[tauri::command]
fn greet(name: String) -> String {
    format!("Hello, {}! You've been greeted from Rust via Tauri.", name)
}

#[tauri::command]
fn open_pdf(path: String) -> Result<usize, String> {
    let pdfium = bind_pdfium()?;
    let mut service = PdfViewerService::new();
    let info = service
        .open_document(&pdfium, &path)
        .map_err(|e| e.to_string())?;
    Ok(info.page_count)
}

#[tauri::command]
async fn load_page(path: String, page_index: usize) -> Result<PagePayload, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let page_idx = u16::try_from(page_index).map_err(|_| "Invalid page index".to_string())?;
        let pdfium = bind_pdfium()?;
        let mut service = PdfViewerService::new();
        service
            .open_document(&pdfium, &path)
            .map_err(|e| e.to_string())?;
        let bytes = service.render_page_png(page_idx, VIEWER_DPI)?;
        let words = service
            .extract_text(page_idx, VIEWER_DPI)
            .map_err(|e| e.to_string())?;
        Ok(PagePayload {
            image_base64: general_purpose::STANDARD.encode(&bytes),
            words,
        })
    })
    .await
    .map_err(|e| format!("Background task error: {e}"))?
}

#[tauri::command]
fn render_page(path: String, page_index: usize) -> Result<String, String> {
    let page_idx = u16::try_from(page_index).map_err(|_| "Invalid page index".to_string())?;
    let pdfium = bind_pdfium()?;
    let mut service = PdfViewerService::new();
    service
        .open_document(&pdfium, &path)
        .map_err(|e| e.to_string())?;
    let bytes = service.render_page_png(page_idx, VIEWER_DPI)?;
    let b64 = general_purpose::STANDARD.encode(&bytes);
    Ok(b64)
}

#[tauri::command]
fn search_pdf(path: String, page_index: usize, query: String) -> Result<Vec<SearchMatch>, String> {
    let page_idx = u16::try_from(page_index).map_err(|_| "Invalid page index".to_string())?;
    let pdfium = bind_pdfium()?;
    let mut service = PdfViewerService::new();
    service
        .open_document(&pdfium, &path)
        .map_err(|e| e.to_string())?;
    service
        .search_page(page_idx, &query, VIEWER_DPI)
        .map_err(|e| e.to_string())
}

#[tauri::command]
fn extract_page_words(
    path: String,
    page_index: usize,
    dpi: Option<u32>,
) -> Result<Vec<WordInfo>, String> {
    let page_idx = u16::try_from(page_index).map_err(|_| "Invalid page index".to_string())?;
    let pdfium = bind_pdfium()?;
    let mut service = PdfViewerService::new();
    service
        .open_document(&pdfium, &path)
        .map_err(|e| e.to_string())?;
    service
        .extract_text(page_idx, dpi.unwrap_or(VIEWER_DPI))
        .map_err(|e| e.to_string())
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
                    let saved = extract_pages(&input, out.as_deref(), &spec)
                        .map_err(|e| format!("{e:#}"))?;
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

#[tauri::command]
fn index_open_file(state: tauri::State<'_, IndexingState>, path: String) -> Result<String, String> {
    let mut service = state
        .0
        .lock()
        .map_err(|_| "Indexing lock poisoned".to_string())?;
    Ok(service.open_file(&path))
}

#[tauri::command]
async fn index_open_folder(
    state: tauri::State<'_, IndexingState>,
    path: String,
) -> Result<String, String> {
    let arc = Arc::clone(&state.0);
    tauri::async_runtime::spawn_blocking(move || {
        let mut service = arc
            .lock()
            .map_err(|_| "Indexing lock poisoned".to_string())?;
        service.open_folder(&path)
    })
    .await
    .map_err(|e| format!("Background task error: {e}"))?
}

#[tauri::command]
fn index_add_zone(state: tauri::State<'_, IndexingState>, region: Region) -> Result<usize, String> {
    let mut service = state
        .0
        .lock()
        .map_err(|_| "Indexing lock poisoned".to_string())?;
    service.add_zone(region)
}

#[tauri::command]
fn index_remove_last_zone(state: tauri::State<'_, IndexingState>) -> Result<usize, String> {
    let mut service = state
        .0
        .lock()
        .map_err(|_| "Indexing lock poisoned".to_string())?;
    Ok(service.remove_last_zone())
}

#[tauri::command]
fn index_set_locked(state: tauri::State<'_, IndexingState>, locked: bool) -> Result<(), String> {
    let mut service = state
        .0
        .lock()
        .map_err(|_| "Indexing lock poisoned".to_string())?;
    service.set_locked(locked);
    Ok(())
}

#[tauri::command]
fn index_get_zones_for_page(
    state: tauri::State<'_, IndexingState>,
    page_num: usize,
) -> Result<Vec<Region>, String> {
    let service = state
        .0
        .lock()
        .map_err(|_| "Indexing lock poisoned".to_string())?;
    Ok(service.get_zones_for_page(page_num))
}

#[tauri::command]
async fn index_run_ocr(
    state: tauri::State<'_, IndexingState>,
) -> Result<Vec<RecognizedZone>, String> {
    let arc = Arc::clone(&state.0);
    tauri::async_runtime::spawn_blocking(move || {
        let mut service = arc
            .lock()
            .map_err(|_| "Indexing lock poisoned".to_string())?;
        let enabled = service.is_ocr_storage_enabled();
        service.enable_storage(enabled, PathBuf::from("ocr_storage"));
        service.reload_ocr_config();
        let results = service.process_ocr()?;
        service.apply_ocr_results(results.clone());
        Ok(results)
    })
    .await
    .map_err(|e| format!("Background task error: {e}"))?
}

#[tauri::command]
async fn index_apply_action(
    state: tauri::State<'_, IndexingState>,
    current_text: String,
    manual_name: String,
    template_pattern: Option<String>,
    structure_pattern: Option<String>,
) -> Result<ApplyActionPayload, String> {
    let arc = Arc::clone(&state.0);
    tauri::async_runtime::spawn_blocking(move || {
        let mut service = arc
            .lock()
            .map_err(|_| "Indexing lock poisoned".to_string())?;
        let (next_pdf_path, is_finished) = service.apply_action(
            &current_text,
            &manual_name,
            template_pattern.as_deref(),
            structure_pattern.as_deref(),
        )?;
        Ok(ApplyActionPayload {
            next_pdf_path,
            is_finished,
        })
    })
    .await
    .map_err(|e| format!("Background task error: {e}"))?
}

#[tauri::command]
fn index_reset(state: tauri::State<'_, IndexingState>) -> Result<(), String> {
    let mut service = state
        .0
        .lock()
        .map_err(|_| "Indexing lock poisoned".to_string())?;
    service.reset();
    Ok(())
}

#[tauri::command]
fn index_restore_locked_zones(
    state: tauri::State<'_, IndexingState>,
    current_page: usize,
) -> Result<usize, String> {
    let mut service = state
        .0
        .lock()
        .map_err(|_| "Indexing lock poisoned".to_string())?;
    service.restore_locked_zones(current_page)?;
    Ok(service.get_zones_count())
}

#[tauri::command]
fn index_preview_structure(
    state: tauri::State<'_, IndexingState>,
    folder_path: String,
) -> Result<String, String> {
    let service = state
        .0
        .lock()
        .map_err(|_| "Indexing lock poisoned".to_string())?;
    Ok(service.get_structure_preview(&folder_path))
}

#[tauri::command]
async fn index_apply_structure(
    state: tauri::State<'_, IndexingState>,
    folder_path: String,
) -> Result<StructureResult, String> {
    let arc = Arc::clone(&state.0);
    tauri::async_runtime::spawn_blocking(move || {
        let service = arc
            .lock()
            .map_err(|_| "Indexing lock poisoned".to_string())?;
        let pending_ids = service.get_queue_ids().to_vec();
        Ok(service.apply_structure(&folder_path, &pending_ids))
    })
    .await
    .map_err(|e| format!("Background task error: {e}"))?
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let _ = ConfigService::default().get_config();

    let mut builder = tauri::Builder::default();
    #[cfg(desktop)]
    {
        builder = builder.plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(win) = app.get_webview_window("main") {
                let _ = win.unminimize();
                let _ = win.set_focus();
            }
        }));
    }

    builder
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_dialog::init())
        .manage(SemanticState(Arc::new(Mutex::new(
            SemanticSearchService::new(),
        ))))
        .manage(IndexingState(Arc::new(Mutex::new(
            IndexingService::default(),
        ))))
        .invoke_handler(tauri::generate_handler![
            greet,
            open_pdf,
            load_page,
            render_page,
            search_pdf,
            search_document,
            hybrid_search_document,
            extract_page_words,
            load_settings,
            save_settings,
            run_dedup,
            run_split,
            run_export,
            index_open_file,
            index_open_folder,
            index_add_zone,
            index_remove_last_zone,
            index_set_locked,
            index_get_zones_for_page,
            index_run_ocr,
            index_apply_action,
            index_preview_structure,
            index_apply_structure,
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
