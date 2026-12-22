use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Region {
    pub page: usize,
    pub x: f64,
    pub y: f64,
    pub w: f64,
    pub h: f64,
}

impl Region {
    pub fn new(page: usize, x: f64, y: f64, w: f64, h: f64) -> Result<Self, String> {
        let region = Self { page, x, y, w, h };
        region.validate()?;
        Ok(region)
    }

    pub fn validate(&self) -> Result<(), String> {
        if self.page < 1 {
            return Err("page must be >= 1".to_string());
        }
        if !self.x.is_finite() || !self.y.is_finite() {
            return Err("x and y must be finite numbers".to_string());
        }
        if !self.w.is_finite() || self.w <= 0.0 {
            return Err("w must be > 0".to_string());
        }
        if !self.h.is_finite() || self.h <= 0.0 {
            return Err("h must be > 0".to_string());
        }
        Ok(())
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct RecognizedZone {
    pub region: Region,
    #[serde(default)]
    pub text: String,
    #[serde(default)]
    pub storage_id: Option<String>,
}

impl RecognizedZone {
    pub fn new(region: Region) -> Result<Self, String> {
        region.validate()?;
        Ok(Self {
            region,
            text: String::new(),
            storage_id: None,
        })
    }
}

fn default_input_mode() -> String {
    "file".to_string()
}

fn default_current_index() -> isize {
    -1
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct OCRSession {
    #[serde(default = "default_input_mode")]
    pub input_mode: String,
    #[serde(default)]
    pub pdf_path: Option<String>,
    #[serde(default)]
    pub manifest_path: Option<String>,
    #[serde(default)]
    pub record_id: Option<String>,

    #[serde(default)]
    pub queue_ids: Vec<String>,
    #[serde(default = "default_current_index")]
    pub current_index: isize,

    #[serde(default)]
    pub locked: bool,
    #[serde(default)]
    pub locked_zones: Vec<Region>,

    #[serde(default)]
    pub zones: Vec<RecognizedZone>,
}

impl Default for OCRSession {
    fn default() -> Self {
        Self {
            input_mode: default_input_mode(),
            pdf_path: None,
            manifest_path: None,
            record_id: None,
            queue_ids: Vec::new(),
            current_index: default_current_index(),
            locked: false,
            locked_zones: Vec::new(),
            zones: Vec::new(),
        }
    }
}
