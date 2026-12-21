import argparse
import os
import subprocess
import sys
from pathlib import Path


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

    # ПОДКОМАНДА 3: дедупликация и нормализация директории (Rust CLI)
    dedup_parser = subparsers.add_parser("dedup", help="Модуль дедупликации и нормализации PDF файлов")
    dedup_parser.add_argument("-i", "--input", required=True, help="Исходная ПАПКА для сканирования PDF файлов")

    # ПОДКОМАНДА 4: разделение по штрихкодам (Rust CLI)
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

    elif args.action == "dedup":
        run_rust_cli(["dedup", "-i", args.input], cli_logger)

    elif args.action == "patch":
        subargs = ["patch", "-i", args.input, "-m", args.mode]
        if args.output:
            subargs.extend(["-o", args.output])
        run_rust_cli(subargs, cli_logger)


if __name__ == "__main__":
    main()