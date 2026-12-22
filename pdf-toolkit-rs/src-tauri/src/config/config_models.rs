use serde::{Deserialize, Serialize};

use super::constants::{DEFAULT_LANGUAGE, SCAN_DPI};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct Template {
    pub name: String,
    pub pattern: String,
    #[serde(default)]
    pub structure: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct ScanProfile {
    pub name: String,
    #[serde(default = "default_scan_dpi")]
    pub scan_dpi: u32,
    #[serde(default = "default_color_mode")]
    pub color_mode: String,
    #[serde(default = "default_page_size")]
    pub page_size: String,
    #[serde(default = "default_file_format")]
    pub file_format: String,
    #[serde(default)]
    pub brightness: i32,
    #[serde(default)]
    pub contrast: i32,
    #[serde(default)]
    pub duplex: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct Config {
    #[serde(default)]
    pub bert_model_path: String,
    #[serde(default)]
    pub ocr_path: String,
    #[serde(default = "default_language")]
    pub language: String,
    #[serde(default)]
    pub ocr_storage_enabled: bool,
    #[serde(default)]
    pub templates: Vec<Template>,
    #[serde(default = "default_selected_template_index")]
    pub selected_template_index: i32,
    #[serde(default)]
    pub scan_profiles: Vec<ScanProfile>,
}

impl Default for Config {
    fn default() -> Self {
        Self {
            bert_model_path: String::new(),
            ocr_path: String::new(),
            language: default_language(),
            ocr_storage_enabled: false,
            templates: Vec::new(),
            selected_template_index: default_selected_template_index(),
            scan_profiles: Vec::new(),
        }
    }
}

fn default_scan_dpi() -> u32 {
    SCAN_DPI
}

fn default_color_mode() -> String {
    "color".to_string()
}

fn default_page_size() -> String {
    "A4".to_string()
}

fn default_file_format() -> String {
    "pdf".to_string()
}

fn default_language() -> String {
    DEFAULT_LANGUAGE.to_string()
}

fn default_selected_template_index() -> i32 {
    -1
}
