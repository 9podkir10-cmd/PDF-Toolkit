use image::codecs::png::{CompressionType, FilterType, PngEncoder};
use image::{ColorType, DynamicImage, ImageEncoder};
use pdfium_render::prelude::*;

use crate::config::{OCR_DPI, RENDER_DPI};

use super::pdf_extractor::extract_page_words;
use super::pdf_models::{BBox, DocumentInfo, PageInfo, SearchMatch, WordInfo};

pub const VIEWER_DPI: u32 = RENDER_DPI;

fn encode_fast_png(img: &DynamicImage) -> Result<Vec<u8>, String> {
    let rgb = img.to_rgb8();
    let mut buf = Vec::with_capacity((rgb.width() * rgb.height()) as usize / 2);
    let encoder =
        PngEncoder::new_with_quality(&mut buf, CompressionType::Fast, FilterType::NoFilter);
    encoder
        .write_image(
            rgb.as_raw(),
            rgb.width(),
            rgb.height(),
            ColorType::Rgb8.into(),
        )
        .map_err(|e| e.to_string())?;
    Ok(buf)
}

pub fn bind_pdfium() -> Result<Pdfium, String> {
    let local_lib = std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|dir| dir.to_path_buf()))
        .map(|dir| Pdfium::pdfium_platform_library_name_at_path(&dir));

    let bindings = match local_lib {
        Some(path) => Pdfium::bind_to_library(path)
            .or_else(|_| Pdfium::bind_to_system_library())
            .map_err(|e| format!("Failed to load Pdfium library: {e}"))?,
        None => Pdfium::bind_to_system_library()
            .map_err(|e| format!("Failed to load system Pdfium library: {e}"))?,
    };

    Ok(Pdfium::new(bindings))
}

#[derive(Default)]
pub struct PdfViewerService<'a> {
    doc: Option<PdfDocument<'a>>,
    page_infos: Vec<PageInfo>,
}

impl<'a> PdfViewerService<'a> {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn open_document(
        &mut self,
        pdfium: &'a Pdfium,
        file_path: &str,
    ) -> Result<DocumentInfo, PdfiumError> {
        self.close_document();
        let doc = pdfium.load_pdf_from_file(file_path, None)?;

        let mut infos = Vec::with_capacity(doc.pages().len() as usize);
        for (index, page) in doc.pages().iter().enumerate() {
            let rotation = match page.rotation()? {
                PdfPageRenderRotation::None => 0,
                PdfPageRenderRotation::Degrees90 => 90,
                PdfPageRenderRotation::Degrees180 => 180,
                PdfPageRenderRotation::Degrees270 => 270,
            };
            infos.push(PageInfo {
                index,
                width: page.width().value,
                height: page.height().value,
                rotation,
            });
        }

        let meta = doc.metadata();
        let doc_info = DocumentInfo {
            file_path: file_path.to_string(),
            page_count: infos.len(),
            title: meta
                .get(PdfDocumentMetadataTagType::Title)
                .map(|t| t.value().to_string()),
            author: meta
                .get(PdfDocumentMetadataTagType::Author)
                .map(|t| t.value().to_string()),
        };

        self.page_infos = infos;
        self.doc = Some(doc);
        Ok(doc_info)
    }

    pub fn close_document(&mut self) {
        self.doc = None;
        self.page_infos.clear();
    }

    pub fn page_count(&self) -> usize {
        self.page_infos.len()
    }

    pub fn page_info(&self, page_index: usize) -> Option<&PageInfo> {
        self.page_infos.get(page_index)
    }

    pub fn render_page_png(&self, page_index: u16, dpi: u32) -> Result<Vec<u8>, String> {
        let doc = self.doc.as_ref().ok_or("Документ не открыт")?;
        let page = doc.pages().get(page_index).map_err(|e| e.to_string())?;
        let scale = dpi as f32 / 72.0;
        let target_w = (page.width().value * scale).round().max(1.0) as i32;
        let target_h = (page.height().value * scale).round().max(1.0) as i32;

        let config = PdfRenderConfig::new()
            .set_target_width(target_w)
            .set_target_height(target_h);
        let img = page
            .render_with_config(&config)
            .map_err(|e| e.to_string())?
            .as_image();

        encode_fast_png(&img)
    }

    pub fn render_region_png(
        &self,
        page_index: u16,
        bbox: BBox,
        source_dpi: u32,
    ) -> Result<Vec<u8>, String> {
        let doc = self.doc.as_ref().ok_or("Документ не открыт")?;
        let page = doc.pages().get(page_index).map_err(|e| e.to_string())?;

        let render_scale = OCR_DPI as f32 / 72.0;
        let target_w = (page.width().value * render_scale).round().max(1.0) as i32;
        let target_h = (page.height().value * render_scale).round().max(1.0) as i32;

        let config = PdfRenderConfig::new()
            .set_target_width(target_w)
            .set_target_height(target_h);
        let img = page
            .render_with_config(&config)
            .map_err(|e| e.to_string())?
            .as_image();

        let ratio = OCR_DPI as f32 / source_dpi.max(1) as f32;
        let x = (bbox.x0 * ratio).floor().max(0.0) as u32;
        let y = (bbox.y0 * ratio).floor().max(0.0) as u32;
        let max_w = img.width().saturating_sub(x);
        let max_h = img.height().saturating_sub(y);
        let w = ((bbox.x1 - bbox.x0) * ratio).ceil().max(1.0) as u32;
        let h = ((bbox.y1 - bbox.y0) * ratio).ceil().max(1.0) as u32;

        let cropped = img.crop_imm(x, y, w.min(max_w), h.min(max_h));
        encode_fast_png(&cropped)
    }

    pub fn extract_text(&self, page_index: u16, dpi: u32) -> Result<Vec<WordInfo>, PdfiumError> {
        let Some(doc) = self.doc.as_ref() else {
            return Ok(Vec::new());
        };
        let page = doc.pages().get(page_index)?;
        extract_page_words(&page, dpi)
    }

    pub fn search_page(
        &self,
        page_index: u16,
        query: &str,
        dpi: u32,
    ) -> Result<Vec<SearchMatch>, PdfiumError> {
        let needle = query.trim().to_lowercase();
        if needle.is_empty() {
            return Ok(Vec::new());
        }

        let words = self.extract_text(page_index, dpi)?;
        let mut matches = Vec::new();

        for word in words {
            if !word.text.to_lowercase().contains(&needle) {
                continue;
            }
            let merged = if word.chars.is_empty() {
                word.bbox
            } else {
                let boxes: Vec<BBox> = word.chars.iter().map(|c| c.bbox).collect();
                BBox::merge(&boxes)
            };
            matches.push(SearchMatch {
                x: merged.x0,
                y: merged.y0,
                width: merged.width(),
                height: merged.height(),
            });
        }

        Ok(matches)
    }
}
