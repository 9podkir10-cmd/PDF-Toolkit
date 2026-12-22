use std::collections::HashMap;

use crate::pdf_viewer::{BBox, PdfViewerService, VIEWER_DPI, WordInfo, bind_pdfium};

use super::models::SearchResult;

const STRIP_CHARS: &[char] = &[
    '.', ',', '!', '?', '"', '\'', '«', '»', '—', '–', '(', ')', '[', ']', '{', '}', ' ',
];

fn clean_word(w: &str) -> String {
    w.to_lowercase()
        .trim_matches(|c| STRIP_CHARS.contains(&c))
        .to_string()
}

fn escape_html_text(s: &str) -> String {
    s.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
}

fn build_snippet(words: &[WordInfo], match_start: usize, match_len: usize) -> String {
    let start_idx = match_start.saturating_sub(3);
    let end_idx = (match_start + match_len + 6).min(words.len());

    let before_raw = words[start_idx..match_start]
        .iter()
        .map(|w| w.text.as_str())
        .collect::<Vec<_>>()
        .join(" ");
    let matched_raw = words[match_start..match_start + match_len]
        .iter()
        .map(|w| w.text.as_str())
        .collect::<Vec<_>>()
        .join(" ");
    let after_raw = words[match_start + match_len..end_idx]
        .iter()
        .map(|w| w.text.as_str())
        .collect::<Vec<_>>()
        .join(" ");

    let before_html = escape_html_text(&before_raw);
    let matched_html = escape_html_text(&matched_raw);
    let after_html = escape_html_text(&after_raw);

    let mut parts = Vec::with_capacity(3);
    if !before_html.is_empty() {
        parts.push(before_html);
    }
    parts.push(format!("<b style='color: #007acc;'>{matched_html}</b>"));
    if !after_html.is_empty() {
        parts.push(after_html);
    }

    parts.join(" ")
}

#[derive(Default)]
pub struct SearchService;

impl SearchService {
    pub fn find_matches_on_words(
        words: &[WordInfo],
        query_words: &[String],
        include_snippet: bool,
    ) -> Vec<((f32, f32, f32, f32), String)> {
        if words.is_empty() || query_words.is_empty() {
            return Vec::new();
        }

        let texts: Vec<String> = words.iter().map(|w| clean_word(&w.text)).collect();
        let n = query_words.len();
        if texts.len() < n {
            return Vec::new();
        }

        let mut matches = Vec::new();
        let mut i = 0;

        while i <= texts.len() - n {
            if texts[i..i + n] == *query_words {
                let slice_boxes: Vec<BBox> = words[i..i + n].iter().map(|w| w.bbox).collect();
                let merged = BBox::merge(&slice_boxes);
                let bbox = (merged.x0, merged.y0, merged.x1, merged.y1);
                let snippet = if include_snippet {
                    build_snippet(words, i, n)
                } else {
                    String::new()
                };
                matches.push((bbox, snippet));
                i += n;
            } else {
                i += 1;
            }
        }

        matches
    }

    pub fn search_in_service(
        &self,
        service: &PdfViewerService<'_>,
        file_path: &str,
        query: &str,
        dpi: u32,
    ) -> Result<Vec<SearchResult>, String> {
        let query_words: Vec<String> = query
            .split_whitespace()
            .map(clean_word)
            .filter(|w| !w.is_empty())
            .collect();
        if query_words.is_empty() {
            return Ok(Vec::new());
        }

        let page_count = service.page_count();
        let mut results = Vec::new();

        for page_num in 0..page_count {
            let Ok(page_idx) = u16::try_from(page_num) else {
                break;
            };
            let words = service
                .extract_text(page_idx, dpi)
                .map_err(|e| e.to_string())?;
            for (bbox, snippet) in Self::find_matches_on_words(&words, &query_words, true) {
                results.push(SearchResult {
                    file_path: file_path.to_string(),
                    page_num,
                    bbox,
                    snippet,
                });
            }
        }

        Ok(results)
    }

    pub fn search_in_file(
        &self,
        file_path: &str,
        query: &str,
    ) -> Result<Vec<SearchResult>, String> {
        if query.trim().is_empty() {
            return Ok(Vec::new());
        }
        let pdfium = bind_pdfium()?;
        let mut service = PdfViewerService::new();
        service
            .open_document(&pdfium, file_path)
            .map_err(|e| e.to_string())?;
        self.search_in_service(&service, file_path, query, VIEWER_DPI)
    }
}

#[derive(Hash, Eq, PartialEq, Clone)]
struct ResultKey {
    file_path: String,
    page_num: usize,
    bbox_bits: (u32, u32, u32, u32),
}

impl ResultKey {
    fn from_result(r: &SearchResult) -> Self {
        Self {
            file_path: r.file_path.clone(),
            page_num: r.page_num,
            bbox_bits: (
                r.bbox.0.to_bits(),
                r.bbox.1.to_bits(),
                r.bbox.2.to_bits(),
                r.bbox.3.to_bits(),
            ),
        }
    }
}

pub fn rrf_fuse_weighted(
    exact: Vec<SearchResult>,
    semantic: Vec<SearchResult>,
    w_exact: f64,
    w_sem: f64,
    k: usize,
    exact_match_boost: f64,
) -> Vec<SearchResult> {
    let mut scores: HashMap<ResultKey, f64> = HashMap::new();
    let mut items: HashMap<ResultKey, SearchResult> = HashMap::new();

    for (idx, res) in exact.into_iter().enumerate() {
        let rank = idx + 1;
        let key = ResultKey::from_result(&res);
        let rrf_score = w_exact / (k + rank) as f64;
        *scores.entry(key.clone()).or_insert(0.0) += rrf_score * exact_match_boost;
        items.insert(key, res);
    }

    for (idx, res) in semantic.into_iter().enumerate() {
        let rank = idx + 1;
        let key = ResultKey::from_result(&res);
        let rrf_score = w_sem / (k + rank) as f64;
        *scores.entry(key.clone()).or_insert(0.0) += rrf_score;
        items.insert(key, res);
    }

    let mut ranked: Vec<(ResultKey, f64)> = scores.into_iter().collect();
    ranked.sort_by(|a, b| b.1.total_cmp(&a.1));

    ranked
        .into_iter()
        .filter_map(|(key, _)| items.remove(&key))
        .collect()
}
