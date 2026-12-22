pub const RENDER_DPI: u32 = 300; // для отрисовки страницы на экране (влияет только на качество картинки в UI)
pub const OCR_DPI: u32 = 300;  // для вырезания областей под OCR (влияет на качество распознавания)
pub const SCAN_DPI: u32 = 300;  // Для сканера по умолчанию

pub const MIN_SCAN_DPI: u32 = 50;
pub const MAX_SCAN_DPI: u32 = 1200;
pub const MIN_ADJUSTMENT: i32 = -100;
pub const MAX_ADJUSTMENT: i32 = 100;

pub const CONFIG_FILE_NAME: &str = "config.json";
pub const DEFAULT_LANGUAGE: &str = "rus+eng";
