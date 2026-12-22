use pdfium_render::prelude::*;

use super::pdf_models::{BBox, CharInfo, WordInfo};

pub fn extract_page_words(page: &PdfPage<'_>, dpi: u32) -> Result<Vec<WordInfo>, PdfiumError> {
    let scale = dpi as f32 / 72.0;
    let page_height = page.height().value;
    let text = page.text()?;

    let mut words = Vec::new();
    let mut current_text = String::new();
    let mut current_chars: Vec<CharInfo> = Vec::new();
    let mut line_id: usize = 0;

    let flush_word = |text_buf: &mut String,
                      chars_buf: &mut Vec<CharInfo>,
                      out: &mut Vec<WordInfo>,
                      current_line: usize| {
        if !text_buf.is_empty() {
            let boxes: Vec<BBox> = chars_buf.iter().map(|c| c.bbox).collect();
            out.push(WordInfo {
                text: std::mem::take(text_buf),
                bbox: BBox::merge(&boxes),
                chars: std::mem::take(chars_buf),
                line_id: current_line,
            });
        }
    };

    for ch in text.chars().iter() {
        let Some(s) = ch.unicode_string() else {
            continue;
        };

        if s.contains('\n') || s.contains('\r') {
            flush_word(&mut current_text, &mut current_chars, &mut words, line_id);
            if s.contains('\n') {
                line_id += 1;
            }
            continue;
        }

        if s.chars().all(char::is_whitespace) {
            flush_word(&mut current_text, &mut current_chars, &mut words, line_id);
            continue;
        }

        let rect = ch.loose_bounds()?;
        let bbox = BBox {
            x0: rect.left().value * scale,
            y0: (page_height - rect.top().value) * scale,
            x1: rect.right().value * scale,
            y1: (page_height - rect.bottom().value) * scale,
        };

        current_text.push_str(&s);
        current_chars.push(CharInfo { ch: s, bbox });
    }

    flush_word(&mut current_text, &mut current_chars, &mut words, line_id);
    Ok(words)
}
