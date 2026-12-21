# PDF-Toolkit (Rust Port) — High-Performance Local DMS & PDF CLI

> ### 🚧 Active Development: Rust & Tauri Migration
>
> This directory contains the native Rust rewrite of **PDF-Toolkit**, built on **Tauri v2** and **Rayon** for multi-threaded batch processing, low memory footprint, and standalone binary distribution.
>
> * **Completed & Production-Ready:** Page splitting/extraction (`split`), parallel metadata scanning & multi-format export (`export`), and the unified CLI (`pdf-cli`).
> * **In Progress:** Directory normalization & indexing (`index`), barcode splitting (`patch`), OCR pipeline (`ocr`), and Tauri GUI integration.

## Table of Contents

* [Usage](#usage)
  * [System Requirements](#1-system-requirements)
  * [Build from Source](#2-build-from-source)
  * [CLI Commands](#3-cli-commands)
* [Architecture](#architecture)
* [Core Components](#core-components)
  * [Split & Page Extraction](#1-split--page-extraction)
  * [Metadata Export](#2-metadata-export)
* [External Dependencies](#external-dependencies)
* [License](#license)

## Usage

### 1. System Requirements

| Requirement | Status |
|---|---|
| **OS** | Windows 10/11 (primary, MSVC target). Linux/macOS — supported by stack, not tested. |
| **Toolchain** | Rust `1.82+` (`edition = "2024"`), Cargo. |
| **Runtime** | Standalone native binary (~10–15 MB).  |
| **WebView** | Microsoft Edge WebView2 (pre-installed on Windows 10/11, required for Tauri GUI). |

### 2. Build from Source

Navigate to the `src-tauri` directory and compile the standalone CLI binary (or the full Tauri desktop app):

```powershell
cd pdf-toolkit-rs\src-tauri

# Build the CLI utility in release mode
cargo build --release --bin pdf-cli

# Or build the Tauri desktop application
cargo tauri build
```

The compiled CLI executable will be located at `target\release\pdf-cli.exe`.

### 3. CLI Commands

Run `pdf-cli.exe --help` or `pdf-cli.exe <COMMAND> --help` for full option details.

#### Split / Extract Pages (`split`)
Extracts specified pages from a single PDF or recursively across a directory in parallel while preserving folder hierarchy:

```powershell
# Extract specific pages and ranges from a single file
.\pdf-cli.exe split -i "C:\docs\report.pdf" -p "1,3-5"

# Extract the first 2 pages from all PDFs in a folder into a custom output directory
.\pdf-cli.exe split -i "C:\docs" -o "C:\output" -p "f2"

# Extract the last 4 pages
.\pdf-cli.exe split -i "C:\docs\report.pdf" -p "l4"
```

#### Export Metadata (`export`)
Scans a file or directory for PDFs and exports metadata (`id`, `file_name`, `parent_directory`, `file_path`, `file_size`, `date_created`, `date_modified`, `pages`, `file_extension`, `file_name_hyperlink`) into 9 formats:

```powershell
# Export selected columns to Excel with clickable =HYPERLINK() formulas
.\pdf-cli.exe export -i "C:\docs" -f excel -c "id,file_name_hyperlink,pages"

# Copy table directly to the system clipboard (TSV format ready for Excel paste)
.\pdf-cli.exe export -i "C:\docs" -f clipboard -c "id,file_name,pages"

# Export all columns to UTF-8 BOM CSV or JSON
.\pdf-cli.exe export -i "C:\docs" -o "C:\docs\report.csv" -f csv
```

## Architecture

```text
pdf-toolkit-rs/
├── src/                         # Tauri frontend (HTML/CSS/JS/TS)
└── src-tauri/
    ├── Cargo.toml               # Dependencies & binary targets (pdf-toolkit-rs, pdf-cli)
    └── src/
        ├── bin/
        │   └── cli.rs           # Standalone CLI entry point (clap)
        ├── export_properties/
        │   ├── mod.rs
        │   ├── split.rs         # Parallel page extraction & range parser (lopdf + rayon)
        │   └── export.rs        # Metadata scanner & multi-format exporter (rust_xlsxwriter, csv, arboard)
        ├── lib.rs               # Core library crate (pdf_toolkit_lib)
        └── main.rs              # Tauri desktop application entry point
```

## Core Components

### 1. Split & Page Extraction
* **Engine:** Built on `lopdf` for direct PDF object-tree manipulation without external C/C++ runtime overhead.
* **Flexible Range Grammar:** Supports comma-separated pages (`1,5,9`), inclusive ranges (`2-7`), first-N (`f3` / `F3`), and last-N (`l2` / `L2`) modifiers with automatic deduplication and order preservation.
* **Parallel Batching:** Uses `walkdir` and `rayon` to process nested directories across all CPU cores while mirroring the relative folder tree and skipping the output directory to prevent recursion loops.

### 2. Metadata Export
* **Supported Formats:** `excel` (`.xlsx`), `csv` (UTF-8 with BOM), `tsv`, `json`, `xml`, `html`, `markdown`, `txt`, and `clipboard`.
* **Native Excel Types:** Powered by `rust_xlsxwriter` — writes numeric metrics (`id`, `file_size`, `pages`) as native numbers and `file_name_hyperlink` as active Excel formulas.
* **Deterministic Ordering:** Files are sorted prior to parallel metadata extraction so sequential record IDs remain consistent across runs.

## External Dependencies

Core CLI operations (`split`, `export`) are 100% self-contained. Optional external libraries are required only for upcoming modules:

| Feature | Dependency | Status |
|---|---|---|
| **PDF Rendering / Fallback** | `pdfium.dll` (`pdfium-render`) | Optional (for GUI preview & damaged xref fallback). |
| **OCR** | [Tesseract OCR 4.0+](https://github.com) | Planned (`ocr` subcommand). |
| **Barcode Splitting** | Native / ZBar / ZXing bindings | Planned (`patch` subcommand). |

## License

PDF-Toolkit is released under the **MIT license**. See `LICENSE` for details.
