import argparse
import os
import sys
from pathlib import Path
import subprocess

from backend.barcodes import process_directory, process_single_pdf_file
from backend.indexing.clear_path import DirectoryNormalizer


def get_rust_bin_path() -> Path:
    env_path = os.environ.get("PDF_CLI_BIN")
    if env_path:
        return Path(env_path)

    project_root = Path(__file__).resolve().parent.parent
    rust_bin = project_root / "pdf-toolkit-rs" / "src-tauri" / "target" / "release" / "pdf-cli"
    if sys.platform == "win32":
        rust_bin = rust_bin.with_suffix(".exe")
    return rust_bin


def run_rust_cli(subargs: list[str], logger) -> None:
    rust_bin = get_rust_bin_path()
    if not rust_bin.is_file():
        sys.exit(f"Бинарник Rust не найден: {rust_bin}")

    cmd = [str(rust_bin), *subargs]
    logger(subprocess.list2cmdline(cmd))
    res = subprocess.run(cmd)
    sys.exit(res.returncode)


def main():
    parser = argparse.ArgumentParser(description="PDF-Toolkit: Универсальная утилита для работы с PDF.")
    subparsers = parser.add_subparsers(dest="action", required=True, help="Доступные модули")

    # ПОДКОМАНДА 1: разделение пдф (Rust CLI)
    split_parser = subparsers.add_parser("split", help="Модуль извлечения/разделения страниц PDF")
    split_parser.add_argument("-i", "--input", required=True, help="Путь к PDF-файлу или папке")
    split_parser.add_argument("-o", "--output", help="Папка для сохранения (по умолчанию — рядом с исходным файлом)")
    split_parser.add_argument(
        "-p", "--pages",
        required=True,
        help="Спецификация страниц: '1,3,5-8', 'f2' (первые 2), 'l4' (последние 4)",
    )

    # ПОДКОМАНДА 2: экспорт метаданных (Rust CLI)
    export_parser = subparsers.add_parser("export", help="Модуль экспорта метаданных пдф")
    export_parser.add_argument("-i", "--input", required=True, help="Путь к PDF-файлу или папке")
    export_parser.add_argument("-o", "--output", help="Путь к итоговому файлу или папке")
    export_parser.add_argument(
        "-f", "--format",
        choices=["excel", "xlsx", "csv", "tsv", "json", "xml", "html", "markdown", "md", "text", "txt", "clipboard"],
        default="excel",
        help="Формат экспорта (по умолчанию — excel)",
    )
    export_parser.add_argument(
        "-c", "--columns",
        help="Нужные колонки через запятую: id, file_name, parent_directory, file_path, file_size, date_created, date_modified, pages, file_extension, file_name_hyperlink",
    )

    # ПОДКОМАНДА 3: приведение директории в порядок перед индексацией + индексация
    index_parser = subparsers.add_parser("index", help="Модуль индексации PDF файлов")
    index_parser.add_argument("-i", "--input", required=True, help="Исходная ПАПКА для сканирования PDF файлов")

    # ПОДКОМАНДА 4: ocr
    ocr_parser = subparsers.add_parser("ocr", help="Модуль извлечения текста")
    ocr_parser.add_argument("-i", "--input", help="Путь к PDF-файлу или папке")
    ocr_parser.add_argument("--ocr", help="Путь к движку распознавания текста (.exe, в будущем обработка нейронок)")
    ocr_parser.add_argument("-r", "--region", help="Координаты области в формате: x,y,w,h,page")
    ocr_parser.add_argument("-t", "--template", help="Использовать сохраненный шаблон")

    # ПОДКОМАНДА 5: разделение по штрихкодам
    patch_parser = subparsers.add_parser("patch", help="Модуль разделения PDF по штрихкодам")
    patch_parser.add_argument("-i", "--input", required=True, help="Путь к PDF-файлу или папке")
    patch_parser.add_argument("-o", "--output", help="Папка для сохранения")
    patch_parser.add_argument(
        "-m", "--mode",
        choices=["patch1", "patch2", "patch3", "patch4", "patchT"],
        required=True,
        help="Режим",
    )

    args = parser.parse_args()

    def cli_logger(msg: str) -> None:
        if not getattr(args, "quiet", False):
            print(f"[CLI LOG] {msg}")

    if args.action == "split":
        subargs = ["split", "-i", args.input, "-p", args.pages]
        if args.output:
            subargs.extend(["-o", args.output])
        run_rust_cli(subargs, cli_logger)

    elif args.action == "export":
        subargs = ["export", "-i", args.input, "-f", args.format]
        if args.output:
            subargs.extend(["-o", args.output])
        if args.columns:
            subargs.extend(["-c", args.columns])
        run_rust_cli(subargs, cli_logger)

    elif args.action == "index":
        try:
            normalizer = DirectoryNormalizer(args.input)
            normalizer.normalize_structure()
        except Exception as e:
            index_parser.error(str(e))

    elif args.action == "ocr":
        pass

    elif args.action == "patch":
        input_path = args.input
        output_dir = args.output if args.output else None
        mode = args.mode

        if not os.path.exists(input_path):
            patch_parser.error(f"Ошибка: Путь '{input_path}' не существует")

        target_codes = [mode]

        if os.path.isfile(input_path) and input_path.lower().endswith(".pdf"):
            created_files = process_single_pdf_file(input_path, target_codes, output_dir)
            if created_files:
                print(f"Создано файлов: {len(created_files)}")
                for f in created_files:
                    print(f"  {f}")
            else:
                print(f"Штрихкод {mode} не найден")

        elif os.path.isdir(input_path):
            result = process_directory(input_path, target_codes, output_dir)
            total_processed = 0
            total_created = 0

            for pdf_path, created_files in result["results"].items():
                if created_files:
                    total_processed += 1
                    total_created += len(created_files)
                    print(f"{Path(pdf_path).name}: создано {len(created_files)} файлов")

            print(f"\nОбработано PDF: {total_processed}")
            print(f"Создано файлов: {total_created}")
        else:
            patch_parser.error(f"Ошибка: '{input_path}' не является файлом PDF или папкой")


if __name__ == "__main__":
    main()