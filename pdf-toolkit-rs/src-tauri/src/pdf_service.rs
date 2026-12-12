use pdfium_render::prelude::*;
use serde::Serialize;
use std::path::Path;

use crate::export_properties::split::extract_pages;

#[derive(Serialize)]
pub struct SearchMatch {
    pub x: f32,
    pub y: f32,
    pub width: f32,
    pub height: f32,
}

pub struct PDFViewerService {
    pdfium: Pdfium,
}

impl PDFViewerService {
    pub fn new() -> Self {
        let pdfium = Pdfium::new(
            Pdfium::bind_to_library("pdfium.dll")
                .or_else(|_| Pdfium::bind_to_system_library())
                .expect("Не удалось загрузить pdfium.dll.")
        );
        Self { pdfium }
    }

    pub fn get_page_count(&self, path: &str) -> Result<usize, String> {
        let doc = self.pdfium.load_pdf_from_file(path, None)
            .map_err(|e| format!("Ошибка открытия PDF: {:?}", e))?;
        Ok(doc.pages().len() as usize)
    }

    pub fn render_page(&self, path: &str, page_index: usize) -> Result<Vec<u8>, String> {
        let doc = self.pdfium.load_pdf_from_file(path, None)
            .map_err(|e| format!("Ошибка открытия PDF: {:?}", e))?;
        let page = doc.pages().get(page_index as u16)
            .map_err(|e| format!("Ошибка получения страницы: {:?}", e))?;
        let config = PdfRenderConfig::new().set_target_width(1000); 
        let image = page.render_with_config(&config)
            .map_err(|e| format!("Ошибка рендеринга: {:?}", e))?
            .as_image()
            .into_rgb8();
        let mut buffer = std::io::Cursor::new(Vec::new());
        image.write_to(&mut buffer, image::ImageFormat::Png)
            .map_err(|e| format!("Ошибка записи PNG: {:?}", e))?;
        Ok(buffer.into_inner())
    }

    pub fn search_page(&self, path: &str, page_index: usize, query: &str) -> Result<Vec<SearchMatch>, String> {
        let doc = self.pdfium.load_pdf_from_file(path, None)
            .map_err(|e| format!("Ошибка открытия PDF: {:?}", e))?;
        let page = doc.pages().get(page_index as u16)
            .map_err(|e| format!("Ошибка получения страницы: {:?}", e))?;
        let page_width = page.width().value;
        let scale = 1000.0 / page_width;
        let text = page.text()
            .map_err(|e| format!("Ошибка чтения текста: {:?}", e))?;
        let options = PdfSearchOptions::default();
        let search = text.search(query, &options)
            .map_err(|e| format!("Ошибка поиска: {:?}", e))?;
        let mut matches = Vec::new();
        for segments in search.iter(PdfSearchDirection::SearchForward) {
            for segment in segments.iter() {
                let bounds = segment.bounds();
                matches.push(SearchMatch {
                    x: bounds.left().value * scale,
                    y: bounds.top().value * scale,
                    width: bounds.width().value * scale,
                    height: bounds.height().value * scale,
                });
            }
        }
        Ok(matches)
    }

    pub fn split_pages(
        &self,
        pdf_path: &Path,
        output_dir: Option<&str>,
        pages_spec: &str,
    ) -> Result<(), String> {
        let output_path = output_dir.map(Path::new);
        
        extract_pages(pdf_path, output_path, pages_spec)
            .map(|_| ())
            .map_err(|e| format!("Ошибка разделения PDF: {}", e))
    }
}