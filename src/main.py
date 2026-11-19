import argparse
import multiprocessing
import sys

from PySide6.QtCore import QLockFile, QStandardPaths, QDir


def _acquire_single_instance_lock() -> QLockFile | None:
    temp_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.TempLocation)
    lock_path = QDir(temp_dir).filePath("PDF-Toolkit.lock")

    lock = QLockFile(lock_path)
    lock.setStaleLockTime(0)

    if lock.tryLock(100):
        return lock

    return None

def main():
    parser = argparse.ArgumentParser(description="PDF-Toolkit - универсальный инструмент для работы с PDF")
    parser.add_argument("--gui", action="store_true", help="Запустить графический интерфейс")
    parser.add_argument("--cli", action="store_true", help="Запустить командную строку")

    args, cli_args = parser.parse_known_args()

    if args.cli:
        mode = "cli"
    elif args.gui or len(sys.argv) == 1:
        mode = "gui"
    else:
        print("Использование:\n  python main.py --gui\n  python main.py --cli <args>")
        return

    lock = None
    if mode == "gui":
        lock = _acquire_single_instance_lock()
        if lock is None:
            print("PDF-Toolkit уже запущен.")
            sys.exit(0)

    try:
        if mode == "cli":
            from cli import main as cli_main
            sys.argv = [sys.argv[0]] + cli_args
            sys.exit(cli_main())
        else:
            from gui.gui import run_gui
            run_gui()

    except ImportError as e:
        print(f"Ошибка загрузки {mode.upper()}: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"Ошибка в {mode.upper()}: {e}")
        sys.exit(1)


if __name__ == "__main__":
    multiprocessing.freeze_support()   
    main()