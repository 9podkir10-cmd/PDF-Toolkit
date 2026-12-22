use serde::{Deserialize, Serialize};

use super::constants::DEFAULT_LANGUAGE;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct Template {
    pub name: String,
    pub pattern: String,
    #[serde(default)]
    pub structure: Option<String>,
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
        }
    }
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
