export interface SearchMatch {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface ManifestFileRecord {
  filename: string;
  original_path: string;
  size: number;
  deduplication: {
    is_duplicate: boolean;
  };
}

export interface DedupResult {
  unique: Record<string, ManifestFileRecord>;
  duplicates: Record<string, ManifestFileRecord>;
  stats: {
    total: number;
    unique: number;
    duplicates: number;
    errors: number;
    total_size_bytes: number;
  };
  structure: {
    source_dir: string;
    output_dir: string;
    manifest_path: string;
  };
}

export interface BBox {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

export interface CharInfo {
  char: string;
  bbox: BBox;
}

export interface WordInfo {
  text: string;
  bbox: BBox;
  chars: CharInfo[];
  line_id: number;
}

export interface PageInfo {
  index: number;
  width: number;
  height: number;
  rotation: number;
}

export interface DocumentInfo {
  file_path: string;
  page_count: number;
  title: string | null;
  author: string | null;
}

export interface DocumentSearchResult {
  file_path: string;
  page_num: number;
  bbox: [number, number, number, number];
  snippet: string;
}
