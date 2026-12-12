use clap::{Parser, Subcommand};
use std::path::PathBuf;

use pdf_toolkit::export_properties::split::{extract_pages, process_all_pdfs};

#[derive(Parser)]
#[command(
    name = "pdf-toolkit",
    version = "0.1.0",
    about = "Универсальная утилита для работы с PDF"
)]
struct Cli {
    #[command(subcommand)]
    command: Commands,
}

#[derive(Subcommand)]
enum Commands {
    /// Разделение/извлечение страниц PDF
    Split {
        #[arg(short, long)]
        input: PathBuf,
        #[arg(short, long)]
        output: Option<PathBuf>,
        /// Спецификация страниц: "1-3,5,7-9", "f2" (первые 2), "l4" (последние 4)
        #[arg(short = 'p', long, default_value = "")]
        pages: String,
    },
    /// Экспорт метаданных (заглушка)
    Export {
        #[arg(short, long)]
        input: PathBuf,
    },
    /// Нормализация папки (заглушка)
    Index {
        #[arg(short, long)]
        input: PathBuf,
    },
    /// OCR распознавание (заглушка)
    Ocr {
        #[arg(short, long)]
        input: PathBuf,
    },
    /// Разделение по штрихкодам (заглушка)
    Patch {
        #[arg(short, long)]
        input: PathBuf,
        #[arg(short, long)]
        mode: String,
    },
}

fn main() {
    let cli = Cli::parse();

    match cli.command {
        Commands::Split {
            input,
            output,
            pages,
        } => {
            if input.is_dir() {
                match process_all_pdfs(&input, output.as_deref(), &pages) {
                    Ok(files) => println!("Успешно обработано файлов: {}", files.len()),
                    Err(e) => {
                        eprintln!("Ошибка: {}", e);
                        std::process::exit(1);
                    }
                }
            } else if input.is_file() {
                match extract_pages(&input, output.as_deref(), &pages) {
                    Ok(_) => {}
                    Err(e) => {
                        eprintln!("Ошибка: {}", e);
                        std::process::exit(1);
                    }
                }
            } else {
                eprintln!("Путь не существует: {:?}", input);
                std::process::exit(1);
            }
        }
        Commands::Export { .. } => {
            eprintln!("Функционал экспорта еще не перенесен на Rust.");
            std::process::exit(1);
        }
        Commands::Index { .. } => {
            eprintln!("Функционал индексации еще не перенесен на Rust.");
            std::process::exit(1);
        }
        Commands::Ocr { .. } => {
            eprintln!("Функционал OCR еще не перенесен на Rust.");
            std::process::exit(1);
        }
        Commands::Patch { .. } => {
            eprintln!("Функционал разделения по штрихкодам еще не перенесен на Rust.");
            std::process::exit(1);
        }
    }
}
