# PORTING_MAP.md — Карта портирования PDF-Toolkit (Python → Rust)

> Методология: rust-porting-playbook.  
> Этап: планирование (только карта, код не пишется).  
> Целевая структура: Rust-приложение на базе Tauri (`src-tauri/`) с бэкенд-логикой на чистом Rust.

---

## 1. Обзор проекта (Python)

```
PDF-Toolkit/
├── src/
│   ├── main.py              # Точка входа: argparse, single-instance lock, выбор GUI/CLI
│   ├── cli.py               # CLI: split, export, index, ocr, patch
│   ├── gui/
│   │   ├── gui.py           # QApplication, run_gui()
│   │   ├── main_window.py   # MainWindow (QMainWindow) — главное окно
│   │   ├── bars/            # ActivityBar, PrimarySidebar, RightSidebar, TitleBar
│   │   ├── dialogs/         # ExportDialog, SplitDialog
│   │   ├── pages/           # DashboardPage, ScanPage, SettingsPage, ViewerPage
│   │   │   └── viewer/      # index_mode, read_mode, widgets
│   └── backend/
│       ├── constants.py     # RENDER_DPI, OCR_DPI, SCAN_DPI
│       ├── config/          # Config, ConfigRepository, ConfigService (Pydantic)
│       ├── app_state/       # AppState, AppStateStore (Singleton, QStateMachine)
│       ├── pdf_viewer/      # PDFViewerService, PDFTextExtractor, PDF models
│       ├── scanning/        # ScanService, BaseScanner, TwainScanner, FolderScanner
│       ├── barcodes.py      # PDF split by Code39 barcode (OpenCV + pyzbar)
│       ├── collect_data.py  # PDF metadata extract + export (pandas)
│       ├── extract_pages.py # PDF page range extraction
│       ├── indexing/        # OCR session, queue, storage, structure, normalizer
│       ├── manifest/        # Manifest JSON with deduplication stats
│       ├── search/          # SearchService (pymupdf text search)
│       └── reading/         # reading_service.py (пустой файл)
├── tests/
│   └── benchmark.py
├── requirements.txt
└── Tesseract-OCR/           # Внешний OCR-движок (бинарник)
```

## 2. Соответствие библиотек (Python → Rust)

| Python-библиотека | Назначение | Rust-аналог | Crate | Примечания |
|-------------------|-----------|-------------|-------|------------|
| PySide6==6.11.2 | GUI framework (Qt) | Tauri + webview | `tauri`, `tauri-build` | GUI на HTML/JS/CSS внутри Tauri; логика в Rust-командах |
| pymupdf==1.28.2 | PDF открытие, рендеринг, поиск текста, извлечение слов/координат | PDF rendering | `pdfium-render` | Рендеринг страниц в pixmap |
| pytesseract==0.3.13 | OCR (обёртка над Tesseract .exe) | OCR | `tesseract` | Rust-биндинги к libtesseract |
| pytwain==2.3.0 | TWAIN сканирование | TWAIN | — | Нет прямого аналога; возможна FFI-обёртка |
| Pillow==12.3.0 | Работа с изображениями | Image processing | `image` | Открытие, сохранение, ресайз изображений |
| pydantic==2.13.5 | Валидация данных, модели | Сериализация/валидация | `serde` + `serde_json` + `validator` | `serde` для JSON, `validator` для правил |
| pandas==3.0.5 | Табличные данные, экспорт в форматы | Data frames | `polars` | Аналог pandas для Rust |
| numpy==2.5.2 | Числовые вычисления, массивы | Arrays | `ndarray` | Обработка пикселей при подготовке к OCR/штрихкодам |
| opencv-python==5.0.0.93 | Предобработка изображений (CLAHE, grayscale) | Computer vision | `opencv` | Rust-биндинги OpenCV; или `image` + фильтры |
| pyzbar==0.1.9 | Декодирование штрихкодов (Code39) | Barcodes | `zbar` | Rust-биндинги к zbar |
| openpyxl==3.1.5 | Чтение/запись Excel (.xlsx) | Excel | `calamine` | Чтение/запись XLSX, CSV |
| requests==2.34.2 | HTTP клиент | HTTP | `reqwest` | Асинхронный HTTP клиент |
| filelock | Блокировка файлов манифеста | File locking | `fastfilelock` | Межпроцессная блокировка файла |

**Инфраструктурные 크ейты:** `tokio`, `tauri`, `serde`, `serde_json`, `uuid`, `chrono`, `walkdir`, `sha2`, `std::fs`, `std::path`

## 3. Карта соответствия классов и функций (Python → Rust)

### 3.1 Точка входа и CLI

| Python | Rust-эквивалент | Расположение в Rust | Примечания |
|--------|----------------|---------------------|------------|
| `main()` (`src/main.py`) | `main()` | `src-tauri/src/main.rs` | Tauri entry point |
| `_acquire_single_instance_lock()` | `single_instance_lock()` | `src-tauri/src/main.rs` | Tauri имеет встроенный single-instance |
| `cli.main()` (`src/cli.py`) | `cli::run()` | `src-tauri/src/cli.rs` | CLI через `clap` |
| `argparse` subcommands | `clap::Subcommand` | `src-tauri/src/cli.rs` | split, export, index, ocr, patch |

### 3.2 Backend — Constants

| Python | Rust-эквивалент | Расположение в Rust | Примечания |
|--------|----------------|---------------------|------------|
| `RENDER_DPI = 300` | `RENDER_DPI: u32 = 300` | `src-tauri/src/constants.rs` | Константа |
| `OCR_DPI = 300` | `OCR_DPI: u32 = 300` | `src-tauri/src/constants.rs` | Константа |
| `SCAN_DPI = 300` | `SCAN_DPI: u32 = 300` | `src-tauri/src/constants.rs` | Константа |

### 3.3 Backend — Config (Pydantic → serde)

| Python | Rust-эквивалент | Расположение в Rust | Примечания |
|--------|----------------|---------------------|------------|
| `Template` | `Template` (struct) | `src-tauri/src/config/models.rs` | `serde` |
| `ScanProfile` | `ScanProfile` (struct) | `src-tauri/src/config/models.rs` | `serde` |
| `Config` | `Config` (struct) | `src-tauri/src/config/models.rs` | Главная конфигурация |
| `ConfigRepository` | `ConfigRepository` | `src-tauri/src/config/repository.rs` | Чтение/запись JSON |
| `ConfigService` | `ConfigService` | `src-tauri/src/config/service.rs` | Бизнес-логика конфигурации |
| `get_config_service()` | `get_config_service()` | `src-tauri/src/config/service.rs` | Глобальный доступ |

### 3.4 Backend — App State

| Python | Rust-эквивалент | Расположение в Rust | Примечания |
|--------|----------------|---------------------|------------|
| `SourceType` (Enum) | `SourceType` (enum) | `src-tauri/src/state/models.rs` | `File`, `Folder` |
| `AppState` (Pydantic) | `AppState` (struct) | `src-tauri/src/state/models.rs` | `type, original_path, working_path` |
| `AppStateStore` (Singleton QObject) | `AppStateStore` | `src-tauri/src/state/store.rs` | Singleton через `once_cell` + `RwLock` |
| `state_changed` signal | `state_changed` callback/event | `src-tauri/src/state/store.rs` | Tauri Event или callback |

### 3.5 Backend — PDF Viewer

| Python | Rust-эквивалент | Расположение в Rust | Примечания |
|--------|----------------|---------------------|------------|
| `BBox` | `BBox` (struct) | `src-tauri/src/pdf/models.rs` | `x0, y0, x1, y1: f32` |
| `CharInfo` | `CharInfo` (struct) | `src-tauri/src/pdf/models.rs` | `char: String, bbox: BBox` |
| `WordInfo` | `WordInfo` (struct) | `src-tauri/src/pdf/models.rs` | `text, bbox, chars, line_id` |
| `PageInfo` | `PageInfo` (struct) | `src-tauri/src/pdf/models.rs` | `index, width, height, rotation` |
| `DocumentInfo` | `DocumentInfo` (struct) | `src-tauri/src/pdf/models.rs` | `file_path, page_count, title, author` |
| `PDFTextExtractor` | `PDFTextExtractor` | `src-tauri/src/pdf/extractor.rs` | Извлечение слов с координатами |
| `PDFViewerService` | `PDFViewerService` | `src-tauri/src/pdf/service.rs` | Открытие/закрытие документа, рендер страниц, извлечение текста |
| `pymupdf.Document` | `pdfium::PdfDocument` | `src-tauri/src/pdf/service.rs` | Через `pdfium-render` |
| `page.get_pixmap()` | `render_page_to_bytes()` | `src-tauri/src/pdf/service.rs` | Рендер в PPM/PNG байты |

### 3.6 Backend — Scanning

| Python | Rust-эквивалент | Расположение в Rust | Примечания |
|--------|----------------|---------------------|------------|
| `Page` (dataclass) | `Page` (struct) | `src-tauri/src/scanning/models.rs` | `page_number: u32, image: Image` |
| `Document` (dataclass) | `Document` (struct) | `src-tauri/src/scanning/models.rs` | `name: String, pages: Vec<Page>` |
| `Batch` (dataclass) | `Batch` (struct) | `src-tauri/src/scanning/models.rs` | `name: String, documents: Vec<Document>` |
| `ScannerInfo` | `ScannerInfo` (struct) | `src-tauri/src/scanning/models.rs` | Имя, драйвер, флаги |
| `ScannedPage` | `ScannedPage` (struct) | `src-tauri/src/scanning/models.rs` | `page_number, image` |
| `ScanRequest` | `ScanRequest` (struct) | `src-tauri/src/scanning/models.rs` | Параметры сканирования |
| `BaseScanner` (ABC) | `BaseScanner` (trait) | `src-tauri/src/scanning/drivers/base.rs` | `list_devices, open, acquire, close, is_open` |
| `FolderScanner` | `FolderScanner` | `src-tauri/src/scanning/drivers/folder.rs` | Сканирование из папки с изображениями |
| `TwainScanner` | `TwainScanner` | `src-tauri/src/scanning/drivers/twain.rs` | FFI к TWAIN (или заглушка) |
| `ScanService` | `ScanService` | `src-tauri/src/scanning/service.rs` | `execute_scan, execute_folder_scan, build_batch_from_files` |
| `ScannerError` / `ScannerNotFoundError` / `ScannerNotOpenError` / `ScanCancelledError` | `ScannerError` enum | `src-tauri/src/scanning/errors.rs` | `thiserror` |
| `QStateMachine` (read/index) | `AppMode` enum | `src-tauri/src/state/store.rs` | Простая замена состояния машины |

### 3.7 Backend — Barcodes (OpenCV + pyzbar → image + zbar)

| Python | Rust-эквивалент | Расположение в Rust | Примечания |
|--------|----------------|---------------------|------------|
| `process_page_batch()` | `process_page_batch()` | `src-tauri/src/barcodes.rs` | Обработка партии страниц |
| `find_code39_pages_parallel()` | `find_code39_pages_parallel()` | `src-tauri/src/barcodes.rs` | Параллельный поиск через `rayon` |
| `split_pdf_by_code39()` | `split_pdf_by_code39()` | `src-tauri/src/barcodes.rs` | Разделение PDF по найденным страницам |
| `process_single_pdf_file()` | `process_single_pdf_file()` | `src-tauri/src/barcodes.rs` | Обработка одного файла |
| `find_pdf_files()` | `find_pdf_files()` | `src-tauri/src/barcodes.rs` | Поиск PDF в папке (`walkdir`) |
| `process_directory()` | `process_directory()` | `src-tauri/src/barcodes.rs` | Обработка всей директории |
| `cv2` preprocessing | `image` + фильтры | `src-tauri/src/barcodes.rs` | Grayscale, CLAHE эквивалент |
| `pyzbar.decode` | `zbar` decoder | `src-tauri/src/barcodes.rs` | Декодирование Code39 |

### 3.8 Backend — Collect Data (pandas → polars/serde)

| Python | Rust-эквивалент | Расположение в Rust | Примечания |
|--------|----------------|---------------------|------------|
| `extract_metadata()` | `extract_metadata()` | `src-tauri/src/collect_data.rs` | Метаданные PDF: имя, размер, даты, количество страниц |
| `scan_and_export()` | `scan_and_export()` | `src-tauri/src/collect_data.rs` | Экспорт в xlsx/csv/json/html/markdown/tsv |
| `pandas.DataFrame` | `polars::DataFrame` | `src-tauri/src/collect_data.rs` | Табличные данные |
| `df.to_excel()` / `df.to_csv()` | `calamine` / `csv` crate | `src-tauri/src/collect_data.rs` | Экспорт в разные форматы |

### 3.9 Backend — Extract Pages

| Python | Rust-эквивалент | Расположение в Rust | Примечания |
|--------|----------------|---------------------|------------|
| `extract_pages()` | `extract_pages()` | `src-tauri/src/extract_pages.rs` | Извлечение диапазона страниц (first/last/range) |
| `process_all_pdfs()` | `process_all_pdfs()` | `src-tauri/src/extract_pages.rs` | Пакетная обработка папки |

### 3.10 Backend — Indexing

| Python | Rust-эквивалент | Расположение в Rust | Примечания |
|--------|----------------|---------------------|------------|
| `Region` | `Region` (struct) | `src-tauri/src/indexing/models.rs` | `page, x, y, w, h` |
| `RecognizedZone` | `RecognizedZone` (struct) | `src-tauri/src/indexing/models.rs` | `region, text, storage_id` |
| `OCRSession` | `OCRSession` (struct) | `src-tauri/src/indexing/models.rs` | Сессия OCR с очередью файлов |
| `IndexingService` | `IndexingService` | `src-tauri/src/indexing/service.rs` | Главный сервис индексации |
| `BoxToImg` | `BoxToImg` | `src-tauri/src/indexing/ocr_engine.rs` | Вырезание областей из PDF |
| `ImgToText` | `ImgToText` | `src-tauri/src/indexing/ocr_engine.rs` | OCR через tesseract |
| `OCREngine` | `OCREngine` | `src-tauri/src/indexing/ocr_engine.rs` | Оркестратор OCR + storage |
| `PDFQueueService` | `PDFQueueService` | `src-tauri/src/indexing/queue_service.rs` | Очередь нераспознанных файлов |
| `Storage` | `Storage` | `src-tauri/src/indexing/storage.rs` | Локальное хранение изображений OCR |
| `OcrToStorage` | `OcrToStorage` | `src-tauri/src/indexing/storage.rs` | Обёртка над Storage для зон |
| `sanitize_segment()` | `sanitize_segment()` | `src-tauri/src/indexing/structure.rs` | Очистка имени сегмента пути |
| `build_path_from_structure()` | `build_path_from_structure()` | `src-tauri/src/indexing/structure.rs` | Построение пути из шаблона |
| `structure_pdfs()` | `structure_pdfs()` | `src-tauri/src/indexing/structure.rs` | Перемещение файлов по структуре |
| `preview_structure()` | `preview_structure()` | `src-tauri/src/indexing/structure.rs` | Предпросмотр дерева папок |
| `DirectoryNormalizer` | `DirectoryNormalizer` | `src-tauri/src/indexing/clear_path.rs` | Нормализация папки (hardlink, дедупликация) |
| `RenameUpdateRecord` | `RenameUpdateRecord` | `src-tauri/src/indexing/file_workflow.rs` | Переименование + обновление манифеста |

### 3.11 Backend — Manifest

| Python | Rust-эквивалент | Расположение в Rust | Примечания |
|--------|----------------|---------------------|------------|
| `DeduplicationInfo` | `DeduplicationInfo` | `src-tauri/src/manifest/models.rs` | Этап, флаг дубликата, ссылки |
| `OcrInfo` | `OcrInfo` | `src-tauri/src/manifest/models.rs` | Статус OCR, распознан, тексты зон |
| `StructureInfo` | `StructureInfo` | `src-tauri/src/manifest/models.rs` | Структурирован, шаблон, путь |
| `FileRecord` | `FileRecord` | `src-tauri/src/manifest/models.rs` | Запись о файле |
| `SourceConfig` / `OutputConfig` | `SourceConfig` / `OutputConfig` | `src-tauri/src/manifest/models.rs` | Конфигурация источника/вывода |
| `Statistics` | `Statistics` | `src-tauri/src/manifest/models.rs` | Статистика обработки |
| `Manifest` | `Manifest` | `src-tauri/src/manifest/models.rs` | Корневая модель манифеста |
| `ManifestRepository` | `ManifestRepository` | `src-tauri/src/manifest/repository.rs` | Чтение/запись manifest.json с блокировкой |
| `ManifestService` | `ManifestService` | `src-tauri/src/manifest/service.rs` | Бизнес-логика манифеста |
| `find_manifest()` | `find_manifest()` | `src-tauri/src/manifest/repository.rs` | Поиск манифета по пути |

### 3.12 Backend — Search

| Python | Rust-эквивалент | Расположение в Rust | Примечания |
|--------|----------------|---------------------|------------|
| `SearchResult` (dataclass) | `SearchResult` (struct) | `src-tauri/src/search/models.rs` | `file_path, page_num, bbox, snippet` |
| `SearchService` | `SearchService` | `src-tauri/src/search/service.rs` | `search_in_document`, `search_in_folder` |
| `page.search_for()` | `pdfium` text search | `src-tauri/src/search/service.rs` | Поиск текста на странице |

### 3.13 Backend — Reading

| Python | Rust-эквивалент | Расположение в Rust | Примечания |
|--------|----------------|---------------------|------------|
| `reading_service.py` (пустой) | `ReadingService` (stub) | `src-tauri/src/reading/service.rs` | Зарезервировано для будущего функционала чтения |

### 3.14 GUI — Tauri mapping (PySide6 → Tauri + HTML/JS)

| Python | Rust-эквивалент | Расположение в Rust | Примечания |
|--------|----------------|---------------------|------------|
| `run_gui()` | `tauri::Builder::setup()` | `src-tauri/src/main.rs` | Запуск приложения |
| `get_resource_path()` | `tauri::api::path` | `src-tauri/src/gui/resources.rs` | Пути к ресурсам |
| `load_stylesheet()` | CSS в frontend | `src-tauri/src/gui/resources.rs` | Загрузка стилей (в Tauri это CSS в frontend) |
| `MainWindow` | `AppWindow` (Tauri window) | `src-tauri/src/gui/main_window.rs` | Управление окном через Tauri API |
| `ActivityBar` | Frontend компонент | `src-tauri/src/gui/activity_bar.rs` (команды) | Боковая панель навигации |
| `PrimarySidebar` / `ExplorerWidget` | Frontend + Tauri команда | `src-tauri/src/gui/primary_sidebar.rs` | Файловый исследователь |
| `RightSidebar` | Frontend компонент | `src-tauri/src/gui/right_sidebar.rs` | Панель инструментов справа |
| `TitleBar` | Frontend компонент | `src-tauri/src/gui/title_bar.rs` | Заголовок с кнопками управления |
| `ExportDialog` | Frontend диалог + команда | `src-tauri/src/gui/dialogs/export.rs` | Диалог экспорта метаданных |
| `SplitDialog` | Frontend диалог + команда | `src-tauri/src/gui/dialogs/split.rs` | Диалог разделения PDF |
| `DashboardPage` | Frontend страница | `src-tauri/src/gui/pages/dashboard.rs` | Главная страница |
| `ScanPage` | Frontend страница + команды | `src-tauri/src/gui/pages/scan.rs` | Страница сканирования |
| `ScanWorker` | `ScanWorker` (async task) | `src-tauri/src/gui/pages/scan.rs` | Фоновое сканирование через tokio |
| `SettingsPage` | Frontend страница + команды | `src-tauri/src/gui/pages/settings.rs` | Страница настроек |
| `ViewerPage` | Frontend страница + команды | `src-tauri/src/gui/pages/viewer/viewer.rs` | Страница просмотра PDF |
| `OCRTask` | `OCRTask` (async) | `src-tauri/src/gui/pages/viewer/viewer.rs` | Фоновый OCR |
| `BasePDFGraphicsView` | Frontend canvas/PDF viewer | `src-tauri/src/gui/pages/viewer/widgets/pdf_viewer.rs` | Рендер страниц, выделение, поиск |
| `BasePDFViewer` | Frontend виджет просмотра | `src-tauri/src/gui/pages/viewer/widgets/pdf_viewer.rs` | Обёртка над виджета просмотра |
| `IndexModeController` | `IndexModeController` | `src-tauri/src/gui/pages/viewer/index_mode/index_controller.rs` | Контроллер режима индексации |
| `IndexToolsPanel` | Frontend панель | `src-tauri/src/gui/pages/viewer/index_mode/index_panel.rs` | Панель инструментов индексации |
| `IndexTool` | Frontend инструмент выделения | `src-tauri/src/gui/pages/viewer/index_mode/index_tool.rs` | Инструмент рисования прямоугольников |
| `ReadModeController` | `ReadModeController` | `src-tauri/src/gui/pages/viewer/read_mode/read_controller.rs` | Контроллер режима чтения |
| `ReadToolsPanel` | Frontend панель | `src-tauri/src/gui/pages/viewer/read_mode/read_panel.rs` | Панель инструментов чтения |
| `ReadTool` | Frontend инструмент маркера | `src-tauri/src/gui/pages/viewer/read_mode/read_tool.rs` | Инструмент рисования маркером |
| `BaseTool` | `BaseTool` (trait) | `src-tauri/src/gui/pages/viewer/widgets/base_tool.rs` | Базовый трейт для инструментов |
| `ThumbnailWidget` | Frontend компонент | `src-tauri/src/gui/pages/viewer/widgets/viewer_for_scan.rs` | Миниатюра страницы |
| `DocumentGroup` | Frontend компонент | `src-tauri/src/gui/pages/viewer/widgets/viewer_for_scan.rs` | Группа страниц документа |
| `BatchPreviewWidget` | Frontend виджет | `src-tauri/src/gui/pages/viewer/widgets/viewer_for_scan.rs` | Предпросмотр партии |
| `pil_to_pixmap()` | `image_to_pixmap()` | `src-tauri/src/gui/pages/viewer/widgets/viewer_for_scan.rs` | Конвертация изображения |

## 4. Предлагаемая структура папок Rust (src-tauri)

```
src-tauri/
├── src/
│   ├── main.rs              # Точка входа Tauri
│   ├── lib.rs               # Библиотека Tauri
│   ├── constants.rs         # RENDER_DPI, OCR_DPI, SCAN_DPI
│   ├── cli.rs               # CLI (clap) — для режима --cli
│   ├── config/
│   │   ├── mod.rs
│   │   ├── models.rs        # Template, ScanProfile, Config (serde)
│   │   ├── repository.rs    # ConfigRepository (JSON)
│   │   └── service.rs       # ConfigService
│   ├── state/
│   │   ├── mod.rs
│   │   ├── models.rs        # AppState, SourceType
│   │   └── store.rs         # AppStateStore (Singleton)
│   ├── pdf/
│   │   ├── mod.rs
│   │   ├── models.rs        # BBox, CharInfo, WordInfo, PageInfo, DocumentInfo
│   │   ├── extractor.rs     # PDFTextExtractor
│   │   └── service.rs       # PDFViewerService
│   ├── scanning/
│   │   ├── mod.rs
│   │   ├── models.rs        # Page, Document, Batch, ScannerInfo, ScanRequest
│   │   ├── errors.rs        # ScannerError enum
│   │   ├── service.rs       # ScanService
│   │   └── drivers/
│   │       ├── mod.rs
│   │       ├── base.rs      # BaseScanner trait
│   │       ├── folder.rs    # FolderScanner
│   │       └── twain.rs     # TwainScanner (FFI)
│   ├── barcodes.rs          # process_page_batch, find_code39_pages_parallel, etc.
│   ├── collect_data.rs      # extract_metadata, scan_and_export
│   ├── extract_pages.rs     # extract_pages, process_all_pdfs
│   ├── indexing/
│   │   ├── mod.rs
│   │   ├── models.rs        # Region, RecognizedZone, OCRSession
│   │   ├── service.rs       # IndexingService
│   │   ├── ocr_engine.rs    # BoxToImg, ImgToText, OCREngine
│   │   ├── queue_service.rs # PDFQueueService
│   │   ├── storage.rs       # Storage, OcrToStorage
│   │   ├── structure.rs     # sanitize_segment, build_path_from_structure, structure_pdfs, preview_structure
│   │   ├── clear_path.rs    # DirectoryNormalizer
│   │   └── file_workflow.rs # RenameUpdateRecord
│   ├── manifest/
│   │   ├── mod.rs
│   │   ├── models.rs        # Manifest, FileRecord, Statistics, etc.
│   │   ├── repository.rs    # ManifestRepository (JSON + file lock)
│   │   └── service.rs       # ManifestService
│   ├── search/
│   │   ├── mod.rs
│   │   ├── models.rs        # SearchResult
│   │   └── service.rs       # SearchService
│   ├── reading/
│   │   └── service.rs       # ReadingService (stub)
│   └── gui/                 # Tauri команды для GUI (Frontend вызывает эти команды)
│       ├── mod.rs
│       ├── main_window.rs   # Управление окном
│       ├── resources.rs     # Пути к ресурсам, иконки
│       ├── activity_bar.rs  # Команды для навигационной панели
│       ├── primary_sidebar.rs
│       ├── right_sidebar.rs
│       ├── title_bar.rs
│       ├── dialogs/
│       │   ├── mod.rs
│       │   ├── export.rs
│       │   └── split.rs
│       └── pages/
│           ├── mod.rs
│           ├── dashboard.rs
│           ├── scan.rs
│           ├── settings.rs
│           └── viewer/
│               ├── mod.rs
│               ├── viewer.rs        # ViewerPage, OCRTask
│               ├── index_mode/
│               │   ├── mod.rs
│               │   ├── index_controller.rs
│               │   ├── index_panel.rs
│               │   └── index_tool.rs
│               ├── read_mode/
│               │   ├── mod.rs
│               │   ├── read_controller.rs
│               │   ├── read_panel.rs
│               │   └── read_tool.rs
│               └── widgets/
│                   ├── mod.rs
│                   ├── pdf_viewer.rs  # BasePDFGraphicsView, BasePDFViewer
│                   ├── base_tool.rs   # BaseTool trait
│                   └── viewer_for_scan.rs
├── Cargo.toml               # Зависимости
├── tauri.conf.json          # Конфигурация Tauri
└── ...                      # 其他 Tauri файлы
```

## 5. Frontend (Tauri webview)

Поскольку Tauri использует веб-интерфейс, весь PySide6 GUI переносится в frontend (HTML/TS/JS + CSS). Логика выводится в Rust-команды (`#[tauri::command]`), которые вызываются из frontend через `invoke`.

**Рекомендуемый стек frontend:** React/Vue/Svelte + TypeScript + Tailwind CSS (или обычный HTML/JS для простоты).

## 6. Ключевые решения по портированию

1. **PDF:** `pymupdf` → `pdfium-render`. PDFium рендерит страницы в pixmap, аналогично `page.get_pixmap()`.
2. **OCR:** `pytesseract` → `tesseract` crate. Требует установки Tesseract OCR в системе (аналогично Python).
3. **TWAIN:** `pytwain` → нет прямого аналога. Возможна FFI-обёртка к TWAIN API (Windows), либо оставить сканирование только из папки (`FolderScanner`).
4. **Штрихкоды:** `opencv` + `pyzbar` → `image` + `zbar`. Предобработка (CLAHE, grayscale) через `image` crate.
5. **Экспорт:** `pandas` + `openpyxl` → `polars` + `calamine` / `csv`.
6. **Валидация:** `pydantic` → `serde` + `validator` (или кастомная валидация в `impl` блоках).
7. **GUI:** `PySide6` → `Tauri`. Все виджеты становятся React/Vue компонентами, сигналы Qt — событиями Tauri (`emit`) и командами (`invoke`).

## 7. Последующие шаги (этап реализации)

1. Создать `src-tauri/` с `Cargo.toml` и `tauri.conf.json`
2. Перенести `constants.rs` — константы
3. Перенести `config/` — модели конфигурации, репозиторий, сервис
4. Перенести `state/` — AppState, AppStateStore
5. Перенести `pdf/` — PDFViewerService, PDFTextExtractor, модели
6. Перенести `scanning/` — ScanService, драйверы
7. Перенести `barcodes.rs`, `collect_data.rs`, `extract_pages.rs`
8. Перенести `indexing/` — весь блок индексации
9. Перенести `manifest/`, `search/`, `reading/`
10. Создать Tauri команды для GUI в `src/gui/`
11. Разработать frontend на выбранном веб-стеке