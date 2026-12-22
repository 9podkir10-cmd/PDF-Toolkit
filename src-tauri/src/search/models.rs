use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SearchResult {
    pub file_path: String,
    pub page_num: usize,
    pub bbox: (f32, f32, f32, f32),
    pub snippet: String,
}
