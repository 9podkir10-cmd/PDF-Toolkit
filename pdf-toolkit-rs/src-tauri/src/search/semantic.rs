use std::collections::HashMap;
use std::fs;
use std::path::Path;
use std::time::SystemTime;

use ort::session::Session;
use ort::value::Tensor;
use tokenizers::Tokenizer;

use crate::config::ConfigService;
use crate::pdf_viewer::{bind_pdfium, BBox, PdfViewerService, WordInfo, VIEWER_DPI};

use super::models::SearchResult;

pub const MAX_PAGES_FOR_SEMANTIC: usize = 30;
const MAX_SEQ_LEN: usize = 512;
const DEFAULT_BATCH_SIZE: usize = 8;
const MIN_CHUNK_CHARS: usize = 50;
const MIN_SIMILARITY: f32 = 0.65;

#[derive(Debug, Clone)]
pub struct SemanticChunk {
    pub id: String,
    pub text: String,
    pub page: usize,
    pub bbox: (f32, f32, f32, f32),
    pub file_path: String,
}

#[derive(Debug, Clone)]
pub struct SemanticMatch {
    pub chunk: SemanticChunk,
    pub score: f32,
}

pub struct LocalEmbedder {
    tokenizer: Tokenizer,
    session: Session,
    batch_size: usize,
}

impl LocalEmbedder {
    pub fn new(model_dir: &str, batch_size: usize) -> Result<Self, String> {
        let dir = Path::new(model_dir);
        if !dir.is_dir() {
            return Err(format!("Папка с моделью не найдена: {model_dir}"));
        }

        let tokenizer_path = dir.join("tokenizer.json");
        let tokenizer = Tokenizer::from_file(&tokenizer_path)
            .map_err(|e| format!("Не удалось загрузить tokenizer.json: {e}"))?;

        let quantized = dir.join("model_quantized.onnx");
        let onnx_path = if quantized.is_file() {
            quantized
        } else {
            let plain = dir.join("model.onnx");
            if plain.is_file() {
                plain
            } else {
                return Err(format!("В папке {model_dir} не найден ONNX-файл."));
            }
        };
        let exe_dir = std::env::current_exe()
            .ok()
            .and_then(|p| p.parent().map(|d| d.to_path_buf()));

        let dylib_path = exe_dir
            .as_ref()
            .map(|d| d.join("onnxruntime.dll"))
            .filter(|p| p.is_file())
            .or_else(|| Some(dir.join("onnxruntime.dll")).filter(|p| p.is_file()))
            .unwrap_or_else(|| std::path::PathBuf::from("onnxruntime.dll"));

        let env = ort::init_from(&dylib_path)
            .map_err(|e| format!("Не удалось загрузить onnxruntime.dll: {e}"))?
            .build()
            .map_err(|e| e.to_string())?;

        let session = Session::builder(&env)
            .map_err(|e| e.to_string())?
            .with_intra_threads(2)
            .map_err(|e| e.to_string())?
            .commit_from_file(&onnx_path)
            .map_err(|e| e.to_string())?;

        Ok(Self {
            tokenizer,
            session,
            batch_size: batch_size.max(1),
        })
    }

    pub fn embed(&mut self, texts: &[String], is_query: bool) -> Result<Vec<Vec<f32>>, String> {
        if texts.is_empty() {
            return Ok(Vec::new());
        }
        let prefix = if is_query { "query: " } else { "passage: " };
        let mut all_embeddings = Vec::with_capacity(texts.len());

        for batch in texts.chunks(self.batch_size) {
            let prefixed: Vec<String> = batch.iter().map(|t| format!("{prefix}{t}")).collect();
            let encodings = self
                .tokenizer
                .encode_batch(prefixed, true)
                .map_err(|e| e.to_string())?;

            let bsz = encodings.len();
            let seq_len = encodings
                .iter()
                .map(|enc| enc.get_ids().len().min(MAX_SEQ_LEN))
                .max()
                .unwrap_or(1)
                .max(1);

            let mut input_ids = vec![0_i64; bsz * seq_len];
            let mut attention_mask = vec![0_i64; bsz * seq_len];
            let token_type_ids = vec![0_i64; bsz * seq_len];

            for (row, enc) in encodings.iter().enumerate() {
                let ids = enc.get_ids();
                let mask = enc.get_attention_mask();
                let len = ids.len().min(seq_len);
                let offset = row * seq_len;
                for col in 0..len {
                    input_ids[offset + col] = i64::from(ids[col]);
                    attention_mask[offset + col] = i64::from(mask[col]);
                }
            }

            let shape = [bsz, seq_len];
            let ids_tensor =
                Tensor::from_array((shape, input_ids)).map_err(|e| e.to_string())?;
            let mask_tensor =
                Tensor::from_array((shape, attention_mask.clone())).map_err(|e| e.to_string())?;
            let type_tensor =
                Tensor::from_array((shape, token_type_ids)).map_err(|e| e.to_string())?;

            let outputs = self
                .session
                .run(ort::inputs![
                    "input_ids" => ids_tensor,
                    "attention_mask" => mask_tensor,
                    "token_type_ids" => type_tensor,
                ])
                .map_err(|e| e.to_string())?;

            let (out_shape, hidden) = outputs[0]
                .try_extract_tensor::<f32>()
                .map_err(|e| e.to_string())?;
            let hidden_dim = *out_shape.last().ok_or("Пустой тензор выхода ONNX")? as usize;

            for row in 0..bsz {
                let mut pooled = vec![0_f32; hidden_dim];
                let mut count = 0_f32;

                for col in 0..seq_len {
                    let m = attention_mask[row * seq_len + col] as f32;
                    if m == 0.0 {
                        continue;
                    }
                    count += m;
                    let base = (row * seq_len + col) * hidden_dim;
                    for d in 0..hidden_dim {
                        pooled[d] += hidden[base + d] * m;
                    }
                }

                let denom = count.max(1e-9);
                let mut norm_sq = 0_f32;
                for v in &mut pooled {
                    *v /= denom;
                    norm_sq += *v * *v;
                }
                let norm = norm_sq.sqrt().max(1e-9);
                for v in &mut pooled {
                    *v /= norm;
                }
                all_embeddings.push(pooled);
            }
        }

        Ok(all_embeddings)
    }
}

struct CachedDocument {
    mtime: Option<SystemTime>,
    chunks: Vec<SemanticChunk>,
    embeddings: Vec<Vec<f32>>,
}

#[derive(Default)]
pub struct SemanticSearchService {
    embedder: Option<LocalEmbedder>,
    current_model_path: Option<String>,
    cache: HashMap<String, CachedDocument>,
}

impl SemanticSearchService {
    pub fn new() -> Self {
        Self::default()
    }

    fn ensure_embedder(&mut self) -> Result<(), String> {
        let model_path = ConfigService::default().get_config().bert_model_path;
        if model_path.is_empty() || !Path::new(&model_path).is_dir() {
            return Err(
                "Путь к BERT-модели не указан или неверен. Проверьте Настройки.".to_string(),
            );
        }

        if self.embedder.is_none() || self.current_model_path.as_deref() != Some(&model_path) {
            self.embedder = Some(LocalEmbedder::new(&model_path, DEFAULT_BATCH_SIZE)?);
            self.current_model_path = Some(model_path);
            self.cache.clear();
        }
        Ok(())
    }

    pub fn index_document(&mut self, pdf_path: &str) -> Result<Vec<SemanticChunk>, String> {
        if pdf_path.is_empty() || !Path::new(pdf_path).is_file() {
            return Ok(Vec::new());
        }
        if self.ensure_embedder().is_err() {
            return Ok(Vec::new());
        }

        let mtime = fs::metadata(pdf_path).and_then(|m| m.modified()).ok();
        if let Some(cached) = self.cache.get(pdf_path) {
            if cached.mtime == mtime {
                return Ok(cached.chunks.clone());
            }
        }

        let pdfium = bind_pdfium()?;
        let mut viewer = PdfViewerService::new();
        let info = viewer
            .open_document(&pdfium, pdf_path)
            .map_err(|e| e.to_string())?;

        if info.page_count > MAX_PAGES_FOR_SEMANTIC {
            self.cache.insert(
                pdf_path.to_string(),
                CachedDocument {
                    mtime,
                    chunks: Vec::new(),
                    embeddings: Vec::new(),
                },
            );
            return Ok(Vec::new());
        }

        let mut chunks = Vec::new();
        for page_num in 0..info.page_count {
            let Ok(page_idx) = u16::try_from(page_num) else {
                break;
            };
            let words = viewer
                .extract_text(page_idx, VIEWER_DPI)
                .map_err(|e| e.to_string())?;

            for (block_text, block_bbox) in group_words_into_blocks(&words) {
                let trimmed = block_text.trim();
                if trimmed.chars().count() < MIN_CHUNK_CHARS {
                    continue;
                }
                for sub in split_large_text(trimmed, 1200, 200) {
                    if sub.chars().count() < MIN_CHUNK_CHARS {
                        continue;
                    }
                    chunks.push(SemanticChunk {
                        id: format!("p{page_num}_b{}", chunks.len()),
                        text: sub,
                        page: page_num + 1,
                        bbox: (block_bbox.x0, block_bbox.y0, block_bbox.x1, block_bbox.y1),
                        file_path: pdf_path.to_string(),
                    });
                }
            }
        }

        if chunks.is_empty() {
            return Ok(Vec::new());
        }

        let texts: Vec<String> = chunks.iter().map(|c| c.text.clone()).collect();
        let embeddings = self
            .embedder
            .as_mut()
            .ok_or("Embedder не инициализирован")?
            .embed(&texts, false)?;

        self.cache.insert(
            pdf_path.to_string(),
            CachedDocument {
                mtime,
                chunks: chunks.clone(),
                embeddings,
            },
        );
        Ok(chunks)
    }

    pub fn search(
        &mut self,
        query: &str,
        pdf_path: Option<&str>,
        top_k: usize,
    ) -> Result<Vec<SemanticMatch>, String> {
        self.ensure_embedder()?;
        if query.trim().is_empty() {
            return Ok(Vec::new());
        }

        if let Some(path) = pdf_path {
            if !self.cache.contains_key(path) {
                self.index_document(path)?;
            }
        }

        let query_vec = self
            .embedder
            .as_mut()
            .ok_or("Embedder не инициализирован")?
            .embed(&[query.to_string()], true)?
            .into_iter()
            .next()
            .ok_or("Пустой вектор запроса")?;

        let mut matches = Vec::new();
        for (path, data) in &self.cache {
            if let Some(target) = pdf_path {
                if path != target {
                    continue;
                }
            }
            for (idx, emb) in data.embeddings.iter().enumerate() {
                let score: f32 = emb.iter().zip(query_vec.iter()).map(|(a, b)| a * b).sum();
                if score >= MIN_SIMILARITY {
                    matches.push(SemanticMatch {
                        chunk: data.chunks[idx].clone(),
                        score,
                    });
                }
            }
        }

        matches.sort_by(|a, b| b.score.total_cmp(&a.score));
        matches.truncate(top_k);
        Ok(matches)
    }

    pub fn search_as_results(
        &mut self,
        query: &str,
        pdf_path: Option<&str>,
        top_k: usize,
    ) -> Result<Vec<SearchResult>, String> {
        let items = self.search(query, pdf_path, top_k)?;
        Ok(items
            .into_iter()
            .map(|m| {
                let snippet: String = m
                    .chunk
                    .text
                    .chars()
                    .take(200)
                    .collect::<String>()
                    .replace('\n', " ");
                SearchResult {
                    file_path: m.chunk.file_path,
                    page_num: m.chunk.page.saturating_sub(1),
                    bbox: m.chunk.bbox,
                    snippet,
                }
            })
            .collect())
    }
}

fn group_words_into_blocks(words: &[WordInfo]) -> Vec<(String, BBox)> {
    if words.is_empty() {
        return Vec::new();
    }

    let mut blocks = Vec::new();
    let mut text_parts: Vec<&str> = vec![words[0].text.as_str()];
    let mut boxes: Vec<BBox> = vec![words[0].bbox];

    for pair in words.windows(2) {
        let prev = &pair[0];
        let curr = &pair[1];
        let line_h = (prev.bbox.y1 - prev.bbox.y0).max(8.0);
        let vertical_gap = (curr.bbox.y0 - prev.bbox.y0).abs();

        if vertical_gap > line_h * 2.2 {
            blocks.push((text_parts.join(" "), BBox::merge(&boxes)));
            text_parts.clear();
            boxes.clear();
        }
        text_parts.push(curr.text.as_str());
        boxes.push(curr.bbox);
    }

    if !text_parts.is_empty() {
        blocks.push((text_parts.join(" "), BBox::merge(&boxes)));
    }
    blocks
}

pub fn split_large_text(text: &str, max_chars: usize, overlap: usize) -> Vec<String> {
    if text.chars().count() <= max_chars {
        return vec![text.to_string()];
    }

    let mut sentences = Vec::new();
    let mut buf = String::new();
    let chars: Vec<char> = text.chars().collect();
    let mut i = 0;

    while i < chars.len() {
        let ch = chars[i];
        buf.push(ch);
        let is_end = matches!(ch, '.' | '!' | '?');
        let followed_by_space = i + 1 < chars.len() && chars[i + 1].is_whitespace();
        if is_end && followed_by_space {
            let trimmed = buf.trim().to_string();
            if !trimmed.is_empty() {
                sentences.push(trimmed);
            }
            buf.clear();
            while i + 1 < chars.len() && chars[i + 1].is_whitespace() {
                i += 1;
            }
        }
        i += 1;
    }
    let tail = buf.trim().to_string();
    if !tail.is_empty() {
        sentences.push(tail);
    }

    let mut chunks = Vec::new();
    let mut current = String::new();

    for sent in sentences {
        let cur_len = current.chars().count();
        let sent_len = sent.chars().count();
        if cur_len + sent_len > max_chars && !current.is_empty() {
            chunks.push(current.trim().to_string());
            let tail_chars: String = current
                .chars()
                .rev()
                .take(overlap)
                .collect::<Vec<char>>()
                .into_iter()
                .rev()
                .collect();
            current = format!("{tail_chars} {sent}");
        } else if current.is_empty() {
            current = sent;
        } else {
            current.push(' ');
            current.push_str(&sent);
        }
    }

    if !current.trim().is_empty() {
        chunks.push(current.trim().to_string());
    }
    chunks
}