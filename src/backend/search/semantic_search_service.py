# backend/search/semantic_search_service.py

import os, re
import numpy as np
import pymupdf
import onnxruntime as ort
from backend.config import get_config_service

MAX_PAGES_FOR_SEMANTIC = 30


class LocalEmbedder:
    def __init__(self, model_dir: str, batch_size: int = 8):
        if not os.path.isdir(model_dir):
            raise ValueError(f"Папка с моделью не найдена: {model_dir}")

        from transformers import AutoTokenizer
        self.tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)

        onnx_path = os.path.join(model_dir, "model_quantized.onnx")
        if not os.path.exists(onnx_path):
            onnx_path = os.path.join(model_dir, "model.onnx")
            if not os.path.exists(onnx_path):
                raise FileNotFoundError(f"В папке {model_dir} не найден ONNX-файл.")

        session_options = ort.SessionOptions()
        session_options.enable_cpu_mem_arena = False
        session_options.intra_op_num_threads = 2

        self.session = ort.InferenceSession(onnx_path, sess_options=session_options, providers=["CPUExecutionProvider"])
        self.batch_size = batch_size

    def embed(self, texts: list[str], is_query: bool = False, progress_cb=None) -> np.ndarray:
        prefix = "query: " if is_query else "passage: "
        all_emb = []
        total = len(texts)
        for i in range(0, total, self.batch_size):
            batch = texts[i:i + self.batch_size]
            prefixed = [prefix + t for t in batch]
            inputs = self.tokenizer(
                prefixed, padding=True, truncation=True, max_length=512, return_tensors="np"
            )
            input_ids = inputs["input_ids"].astype(np.int64)
            attention_mask = inputs["attention_mask"].astype(np.int64)
            token_type_ids = np.zeros_like(input_ids, dtype=np.int64)
            ort_inputs = {
                "input_ids": input_ids,
                "attention_mask": attention_mask,
                "token_type_ids": token_type_ids,
            }
            last_hidden = self.session.run(None, ort_inputs)[0]
            mask = np.expand_dims(attention_mask, -1).astype(np.float32)
            summed = np.sum(last_hidden * mask, axis=1)
            counts = np.clip(mask.sum(axis=1), 1e-9, None)
            emb = summed / counts
            norms = np.linalg.norm(emb, axis=1, keepdims=True)
            all_emb.append(emb / np.clip(norms, 1e-9, None))
            if progress_cb:
                progress_cb(min(i + self.batch_size, total), total)
            del inputs, last_hidden, mask, summed, counts, emb, norms
        return np.vstack(all_emb)


class SemanticSearchService:
    def __init__(self):
        self.embedder = None
        self._current_model_path = None
        self._cache: dict[str, dict] = {}

    def _ensure_embedder(self):
        config = get_config_service().get_config()
        model_path = config.bert_model_path

        if not model_path or not os.path.isdir(model_path):
            raise RuntimeError("Путь к BERT-модели не указан или неверен. Проверьте Настройки.")

        if self.embedder is None or self._current_model_path != model_path:
            self.embedder = LocalEmbedder(model_path)
            self._current_model_path = model_path  
            self._cache.clear() 

    def index_document(self, pdf_path: str) -> list[dict]:
        if not pdf_path or not os.path.isfile(pdf_path):
            return []

        try:
            self._ensure_embedder()
        except RuntimeError:
            return []

        mtime = os.path.getmtime(pdf_path)
        cached = self._cache.get(pdf_path)
        if cached and cached["mtime"] == mtime:
            return cached["chunks"]

        doc = pymupdf.open(pdf_path)
        try:
            if doc.page_count > MAX_PAGES_FOR_SEMANTIC:
                self._cache[pdf_path] = {
                    "mtime": mtime,
                    "chunks": [],
                    "embeddings": np.zeros((0,), dtype=np.float32),
                }
                return []

            chunks = []
            for page_num, page in enumerate(doc):
                blocks = page.get_text("blocks")
                for block in blocks:
                    text = block[4].strip()
                    if len(text) < 50:
                        continue
                    sub_texts = self._split_large_text(text)
                    for sub in sub_texts:
                        if len(sub) < 50:
                            continue
                        chunks.append({
                            "id": f"p{page_num}_b{len(chunks)}",
                            "text": sub,
                            "page": page_num + 1,
                            "bbox": (block[0], block[1], block[2], block[3]),
                            "file_path": pdf_path,
                        })
        finally:
            doc.close()

        if not chunks:
            return []

        texts = [c["text"] for c in chunks]
        embeddings = self.embedder.embed(texts, is_query=False)

        self._cache[pdf_path] = {
            "mtime": mtime,
            "chunks": chunks,
            "embeddings": embeddings,
        }
        return chunks

    @staticmethod
    def _split_large_text(text: str, max_chars: int = 1200, overlap: int = 200) -> list[str]:
        if len(text) <= max_chars:
            return [text]
        
        sentences = re.split(r'(?<=[.!?])\s+', text)
        chunks = []
        current = ""
        
        for sent in sentences:
            if len(current) + len(sent) > max_chars and current:
                chunks.append(current.strip())
                current = current[-overlap:] + " " + sent
            else:
                current += " " + sent
        
        if current.strip():
            chunks.append(current.strip())
        
        return chunks

    def search(self, query: str, pdf_path: str | None = None, top_k: int = 5) -> list[dict]:
        self._ensure_embedder()
        if not query.strip():
            return []

        if pdf_path and pdf_path not in self._cache:
            self.index_document(pdf_path)

        query_vec = self.embedder.embed([query], is_query=True)[0]

        results = []
        for path, data in self._cache.items():
            if pdf_path and path != pdf_path:
                continue
            embeddings = data["embeddings"]
            if embeddings.size == 0:
                continue
            sims = np.dot(embeddings, query_vec)
            for idx, score in enumerate(sims):
                if score >= 0.65:
                    chunk = data["chunks"][idx].copy()
                    chunk["score"] = float(score)
                    results.append(chunk)

        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]