use anyhow::{bail, Result};
use clap::{Parser, Subcommand};
use std::path::PathBuf;

use pdf_toolkit_lib::export_properties::export::scan_and_export;
use pdf_toolkit_lib::export_properties::patch::{run, Patch as PatchArgs};
use pdf_toolkit_lib::export_properties::split::{extract_pages, process_all_pdfs};
use pdf_toolkit_lib::export_properties::dedup::DirectoryNormalizer;

#[derive(Parser)]
#[command(
    name = "pdf-toolkit",
    version = "0.1.0",
    about = "local DMS for batch scanning, indexing and document processing"
)]
struct Cli {
    #[command(subcommand)]
    command: Commands,
}

#[derive(Subcommand)]
enum Commands {
    /// Split or extract pages from PDF files
    Split {
        /// Path to a PDF file or directory
        #[arg(short = 'i', long)]
        input: PathBuf,

        /// Output directory (defaults to the source file's directory)
        #[arg(short = 'o', long)]
        output: Option<PathBuf>,

        /// Page specification: "1-3,5,7-9", "f2" (first 2), "l4" (last 4)
        #[arg(short = 'p', long)]
        pages: String,
    },
    /// Export PDF metadata to various formats
    Export {
        /// Path to a PDF file or directory
        #[arg(short = 'i', long)]
        input: PathBuf,

        /// Output file path or directory (defaults to pdf_export.<ext> next to input)
        #[arg(short = 'o', long)]
        output: Option<PathBuf>,

        /// Export format: excel, csv, tsv, json, xml, html, markdown, txt, clipboard
        #[arg(short = 'f', long, default_value = "excel")]
        format: String,

        /// Comma-separated list of columns: id, file_name, parent_directory, file_path, file_size, date_created, date_modified, pages, file_extension, file_name_hyperlink
        #[arg(short = 'c', long, value_delimiter = ',')]
        columns: Option<Vec<String>>,
    },
    /// Модуль дедупликации и нормализации PDF файлов
    Dedup {
        /// Исходная папка для сканирования PDF файлов
        #[arg(short = 'i', long = "input")]
        input: PathBuf,
    },
    /// Module for splitting PDFs by barcodes
    Patch {
        /// Path to the PDF file or folder
        #[arg(short = 'i', long)]
        input: PathBuf,

        /// Output folder
        #[arg(short = 'o', long)]
        output: Option<PathBuf>,

        /// Mode (patch1, patch2, patch3, patch4, patchT)
        #[arg(short = 'm', long, value_parser = ["patch1", "patch2", "patch3", "patch4", "patchT"])]
        mode: String,
    },
}

fn main() -> Result<()> {
    let cli = Cli::parse();

    match cli.command {
        Commands::Split {
            input,
            output,
            pages,
        } => {
            if input.is_dir() {
                let files = process_all_pdfs(&input, output.as_deref(), &pages)?;
                println!("Успешно обработано файлов: {}", files.len());
            } else if input.is_file() {
                extract_pages(&input, output.as_deref(), &pages)?;
            } else {
                bail!("Путь не существует: {}", input.display());
            }
        }
        Commands::Export {
            input,
            output,
            format,
            columns,
        } => {
            let status_msg = scan_and_export(
                &input,
                output.as_deref(),
                &format,
                columns.as_deref(),
            )?;
            println!("{status_msg}");
        }
        Commands::Patch {
            input,
            output,
            mode,
        } => {
            run(PatchArgs { input, output, mode })?;
        }
        Commands::Dedup { input } => {
            let mut normalizer = DirectoryNormalizer::new(&input)?;
            let result = normalizer.normalize_structure()?;

            println!(
                "Готово! Всего файлов: {}, уникальных: {}, дубликатов: {}",
                result.stats.total, result.stats.unique, result.stats.duplicates
            );
            println!("Манифест сохранен: {}", result.structure.manifest_path);
        }
    }

    Ok(())
}