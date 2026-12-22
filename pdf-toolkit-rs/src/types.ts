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