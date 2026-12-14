# PDF-Toolkit - local DMS for scanning, indexing, and searching PDF documents

<table>
  <tr>
    <td><img src="src/documentation/p1v1016.png" alt="screenshot 1" width="250" /></td>
    <td><img src="src/documentation/p2v1016.png" alt="screenshot 2" width="250" /></td>
    <td><img src="src/documentation/p3v1016.png" alt="screenshot 3" width="250" /></td>
  </tr>
</table>

> ### ⚠️ Attention: project is migrating to Rust
>
> The codebase is being rewritten from Python to Rust to improve performance. The `pdf-toolkit-rs/` directory is reserved for porting critical components: PDF engine, file operations, indexing, OCR pipeline, text extraction, and search.
>
> **Until version `1.1.0` is released, this `README.md` will not be updated.**
> Track the actual migration progress in the repository commits and `PORTING_MAP.md`.
>

## Table of Contents

* [Usage](#usage)
* [Architecture](#architecture)
* [Core Components](#core-components)
    * [Indexing](#indexing)
    * [Manifest](#manifest)
    * [Config](#config)
    * [Scanning](#scanning)
    * [Search](#search)
* [Other Components](#other-components)
* [License](#license)

## Usage

### 1. Check the System requirements

| Requirement | Status |
|---|---|
| **OS** | Windows (primary). Linux/macOS - not tested. |
| **Runtime** | Bundled with the release. |
| **Disk space** | ~200 MB for the application + optional dependencies. |

### 2. Download the latest release from [Release Page](<https://github.com/9podkir10-cmd/PDF-Toolkit/releases>) -> run `PDF-Toolkit.exe`

### 3. Install External dependencies

The application works out of the box for viewing and organizing PDFs. Advanced features require external components that you install manually only if needed:

| Feature | Dependency | What it enables |
|---|---|---|
| **OCR** | [Tesseract OCR 4.0+](https://github.com/tesseract-ocr/tesseract) | Text recognition on scanned pages, full-text search over scanned PDFs. |
| **Scanning** | TWAIN-compatible scanner driver | Document capture from scanners.  |
| **Semantic search** | Embedding model (BGE-M3, E5) | Vector search (by default keyword matching). |

If a dependency is missing, the corresponding feature is silently disabled - the rest of the application continues to work.

## Architecture

```text
.
├── pdf-toolkit-rs/              # Rust port (in development)
├── src/
│   ├── assets/                  # application icons and Qt stylesheet
│   ├── backend/
│   │   ├── app_state/           # FSM (Finite State Machine) Read/Index
│   │   ├── config/              # settings
│   │   ├── indexing/            # indexing pipeline
│   │   ├── manifest/            # storage tracking
│   │   ├── pdf_viewer/          # page extraction, navigation
│   │   ├── reading/
│   │   ├── scanning/
│   │   │   └── drivers/         # TWAIN implementation
│   │   └── search/              # full-text and semantic search engines
│   ├── gui/
│   │   ├── bars/                # toolbars
│   │   ├── dialogs/             # modal dialogs (export, split)
│   │   ├── pages/               # main application pages
│   │   └── main_window.py
│   ├── cli.py                   # command-line interface
│   ├── main.py                  # application entry point
│   └── PDF-Toolkit.spec         # PyInstaller build specification
```

## Core Components

### 1. Indexing

## Other Components

## License

PDF-Toolkit is released under the **MIT license**. See `LICENSE` for details.

Before using, modifying, or distributing the application, you must review the project's license terms and the licenses of any third-party libraries.