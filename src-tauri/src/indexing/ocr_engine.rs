use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

use image::{DynamicImage, GrayImage, Luma};
use uuid::Uuid;

use crate::config::ConfigService;
use crate::pdf_viewer::{PdfViewerService, VIEWER_DPI, bind_pdfium};

use super::models::{RecognizedZone, Region};
use super::storage::OcrToStorage;

pub const OCR_DPI: u32 = VIEWER_DPI;

#[derive(Default)]
pub struct BoxToImg;

impl BoxToImg {
    pub fn crop_regions(
        &self,
        pdf_path: &str,
        regions: &[Region],
        dpi: u32,
    ) -> Result<Vec<Option<DynamicImage>>, String> {
        if regions.is_empty() {
            return Ok(Vec::new());
        }

        let pdfium = bind_pdfium()?;
        let mut service = PdfViewerService::new();
        service
            .open_document(&pdfium, pdf_path)
            .map_err(|e| e.to_string())?;

        let mut page_cache: HashMap<usize, DynamicImage> = HashMap::new();
        let mut images = Vec::with_capacity(regions.len());

        for (i, region) in regions.iter().enumerate() {
            region.validate()?;
            let page_num = region.page - 1;

            if !page_cache.contains_key(&page_num) {
                let page_idx =
                    u16::try_from(page_num).map_err(|_| "Invalid page index".to_string())?;
                let png_bytes = service.render_page_png(page_idx, dpi)?;
                let img = image::load_from_memory(&png_bytes).map_err(|e| e.to_string())?;
                page_cache.insert(page_num, img);
            }

            let page_img = &page_cache[&page_num];
            let img_w = page_img.width();
            let img_h = page_img.height();

            let x0 = (region.x * img_w as f64).floor().clamp(0.0, img_w as f64) as u32;
            let y0 = (region.y * img_h as f64).floor().clamp(0.0, img_h as f64) as u32;
            let x1 = ((region.x + region.w) * img_w as f64)
                .ceil()
                .clamp(0.0, img_w as f64) as u32;
            let y1 = ((region.y + region.h) * img_h as f64)
                .ceil()
                .clamp(0.0, img_h as f64) as u32;

            if x1 <= x0 || y1 <= y0 {
                images.push(None);
                continue;
            }

            let cropped = page_img.crop_imm(x0, y0, x1 - x0, y1 - y0);

            let debug_path = std::env::temp_dir().join(format!("debug_crop_{i}.png"));
            let _ = cropped.save_with_format(&debug_path, image::ImageFormat::Png);

            images.push(Some(cropped));
        }

        Ok(images)
    }

    pub fn crop_region(
        &self,
        pdf_path: &str,
        region: &Region,
        dpi: u32,
    ) -> Result<Option<DynamicImage>, String> {
        let mut items = self.crop_regions(pdf_path, std::slice::from_ref(region), dpi)?;
        Ok(items.pop().flatten())
    }
}

pub struct ImgToText {
    pub tesseract_cmd: String,
    pub language: String,
}

impl Default for ImgToText {
    fn default() -> Self {
        Self::new(None, None)
    }
}

impl ImgToText {
    pub fn new(tesseract_path: Option<String>, language: Option<String>) -> Self {
        let config = ConfigService::default().get_config();
        let tesseract_cmd = tesseract_path
            .filter(|s| !s.trim().is_empty())
            .unwrap_or(config.ocr_path);
        let language = language
            .filter(|s| !s.trim().is_empty())
            .unwrap_or(config.language);
        Self {
            tesseract_cmd,
            language,
        }
    }

    pub fn reload_from_config(&mut self) {
        let config = ConfigService::default().get_config();
        self.tesseract_cmd = config.ocr_path;
        self.language = config.language;
    }

    fn ensure_tesseract(&mut self) -> Result<(), String> {
        if self.tesseract_cmd.is_empty() || !Path::new(&self.tesseract_cmd).exists() {
            self.reload_from_config();
        }
        if self.tesseract_cmd.is_empty() || !Path::new(&self.tesseract_cmd).exists() {
            return Err(format!(
                "Tesseract не найден по пути: {}\nУкажите корректный путь в настройках.",
                self.tesseract_cmd
            ));
        }
        Ok(())
    }

    fn preprocess(image: &DynamicImage) -> GrayImage {
        let gray = image.to_luma8();
        let pad = 10u32;
        let (w, h) = gray.dimensions();
        let mut padded = GrayImage::from_pixel(w + pad * 2, h + pad * 2, Luma([255]));
        image::imageops::overlay(&mut padded, &gray, i64::from(pad), i64::from(pad));
        padded
    }

    pub fn recognize(&mut self, image: &DynamicImage) -> Result<String, String> {
        self.ensure_tesseract()?;
        let processed = Self::preprocess(image);

        let temp_path =
            std::env::temp_dir().join(format!("pdf_toolkit_ocr_{}.png", Uuid::new_v4()));
        processed
            .save_with_format(&temp_path, image::ImageFormat::Png)
            .map_err(|e| e.to_string())?;

        let mut cmd = Command::new(&self.tesseract_cmd);
        cmd.arg(&temp_path)
            .arg("stdout")
            .arg("-l")
            .arg(&self.language)
            .arg("--oem")
            .arg("3");

        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x0800_0000);
        }

        let output = cmd.output();
        let _ = fs::remove_file(&temp_path);

        let output = output.map_err(|e| {
            format!(
                "OCR ERROR\nTesseract: {}\nLanguage: {}\nExists: {}\nError: {e}",
                self.tesseract_cmd,
                self.language,
                Path::new(&self.tesseract_cmd).exists()
            )
        })?;

        if !output.status.success() {
            let stderr = String::from_utf8_lossy(&output.stderr);
            return Err(format!(
                "OCR ERROR\nTesseract: {}\nLanguage: {}\nExists: {}\nError: {}",
                self.tesseract_cmd,
                self.language,
                Path::new(&self.tesseract_cmd).exists(),
                stderr.trim()
            ));
        }

        Ok(String::from_utf8_lossy(&output.stdout).trim().to_string())
    }

    pub fn recognize_batch(
        &mut self,
        images: &[Option<DynamicImage>],
    ) -> Result<Vec<String>, String> {
        self.ensure_tesseract()?;
        let mut texts = Vec::with_capacity(images.len());
        for img_opt in images {
            match img_opt {
                Some(img) if img.width() > 0 && img.height() > 0 => {
                    texts.push(self.recognize(img)?);
                }
                _ => texts.push(String::new()),
            }
        }
        Ok(texts)
    }
}

pub struct OCREngine {
    pub extractor: BoxToImg,
    pub recognizer: ImgToText,
    pub storage: Option<OcrToStorage>,
}

impl Default for OCREngine {
    fn default() -> Self {
        Self::new(None)
    }
}

impl OCREngine {
    pub fn new(storage_service: Option<OcrToStorage>) -> Self {
        Self {
            extractor: BoxToImg,
            recognizer: ImgToText::default(),
            storage: storage_service,
        }
    }

    pub fn enable_storage(&mut self, enabled: bool, storage_path: PathBuf) {
        if enabled {
            if self.storage.is_none() {
                self.storage = Some(OcrToStorage::new(storage_path));
            }
        } else {
            self.storage = None;
        }
    }

    pub fn process_regions(
        &mut self,
        pdf_path: &str,
        regions: &[Region],
    ) -> Result<Vec<RecognizedZone>, String> {
        if regions.is_empty() {
            return Ok(Vec::new());
        }

        let images = self.extractor.crop_regions(pdf_path, regions, OCR_DPI)?;
        let texts = self.recognizer.recognize_batch(&images)?;

        let mut zones: Vec<RecognizedZone> = regions
            .iter()
            .cloned()
            .zip(texts.iter().cloned())
            .map(|(region, text)| RecognizedZone {
                region,
                text,
                storage_id: None,
            })
            .collect();

        if let Some(storage) = self.storage.as_mut() {
            let storage_ids = storage.save_zones_batch(pdf_path, &images, regions, &texts)?;
            for (zone, sid) in zones.iter_mut().zip(storage_ids.into_iter()) {
                zone.storage_id = sid;
            }
        }

        Ok(zones)
    }

    pub fn update_zone_text(&mut self, storage_id: &str, new_text: &str) -> Result<(), String> {
        if let Some(storage) = self.storage.as_mut() {
            storage.update_zone_text(storage_id, new_text)?;
        }
        Ok(())
    }
}
