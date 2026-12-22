use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
pub struct BBox {
    pub x0: f32,
    pub y0: f32,
    pub x1: f32,
    pub y1: f32,
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize)]
pub struct SearchMatch {
    pub x: f32,
    pub y: f32,
    pub width: f32,
    pub height: f32,
}

impl BBox {
    pub fn width(&self) -> f32 {
        self.x1 - self.x0
    }

    pub fn height(&self) -> f32 {
        self.y1 - self.y0
    }

    pub fn merge(bboxes: &[BBox]) -> Self {
        let Some(first) = bboxes.first() else {
            return Self {
                x0: 0.0,
                y0: 0.0,
                x1: 0.0,
                y1: 0.0,
            };
        };
        bboxes.iter().skip(1).fold(*first, |acc, b| Self {
            x0: acc.x0.min(b.x0),
            y0: acc.y0.min(b.y0),
            x1: acc.x1.max(b.x1),
            y1: acc.y1.max(b.y1),
        })
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CharInfo {
    #[serde(rename = "char")]
    pub ch: String,
    pub bbox: BBox,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WordInfo {
    pub text: String,
    pub bbox: BBox,
    #[serde(default)]
    pub chars: Vec<CharInfo>,
    #[serde(default)]
    pub line_id: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PageInfo {
    pub index: usize,
    pub width: f32,
    pub height: f32,
    #[serde(default)]
    pub rotation: i32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DocumentInfo {
    pub file_path: String,
    pub page_count: usize,
    pub title: Option<String>,
    pub author: Option<String>,
}
