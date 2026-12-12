// Prevents additional console window on Windows in release, DO NOT REMOVE!!
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod pdf_service;
mod export_properties;
use base64::{engine::general_purpose, Engine as _};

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
fn search_pdf(path: String, page_index: usize, query: String) -> Result<Vec<pdf_service::SearchMatch>, String> {
    let service = pdf_service::PDFViewerService::new();
    service.search_page(&path, page_index, &query)
}

fn main() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![greet, open_pdf, render_page, search_pdf])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}