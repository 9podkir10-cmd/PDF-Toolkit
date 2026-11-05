import argparse
import multiprocessing
import sys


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