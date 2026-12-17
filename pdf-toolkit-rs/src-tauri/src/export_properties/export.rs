use anyhow::{bail, ensure, Context, Result};
use arboard::Clipboard;
use chrono::{DateTime, Local};
use lopdf::Document;
use rayon::prelude::*;
use rust_xlsxwriter::{Formula, Workbook};
use serde::Serialize;
use std::fs::{self, File};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::time::SystemTime;
use walkdir::WalkDir;

/// All supported columns in default order.
pub const ALL_COLUMNS: &[&str] = &[
    "id",
    "file_name",
    "parent_directory",
    "file_path",
    "file_size",
    "date_created",
    "date_modified",
    "pages",
    "file_extension",
    "file_name_hyperlink",
];

#[derive(Debug, Clone, Serialize)]
pub struct PdfMetadata {
    pub id: usize,
    pub file_name: String,
    pub parent_directory: String,
    pub file_path: String,
    pub file_size: u64,
    pub date_created: String,
    pub date_modified: String,
    pub pages: usize,
    pub file_extension: String,
    pub file_name_hyperlink: String,
}

impl PdfMetadata {
    /// Returns string representation of a field by column name.
    fn get_cell(&self, col: &str) -> String {
        match col {
            "id" => self.id.to_string(),
            "file_name" => self.file_name.clone(),
            "parent_directory" => self.parent_directory.clone(),
            "file_path" => self.file_path.clone(),
            "file_size" => self.file_size.to_string(),
            "date_created" => self.date_created.clone(),
            "date_modified" => self.date_modified.clone(),
            "pages" => self.pages.to_string(),
            "file_extension" => self.file_extension.clone(),
            "file_name_hyperlink" => self.file_name_hyperlink.clone(),
            _ => String::new(),
        }
    }
}

fn format_system_time(st: std::io::Result<SystemTime>) -> String {
    match st {
        Ok(time) => {
            let dt: DateTime<Local> = time.into();
            dt.format("%Y-%m-%dT%H:%M:%S").to_string()
        }
        Err(_) => String::new(),
    }
}

/// Extracts metadata from a single PDF file.
pub fn extract_metadata(pdf_path: &Path, record_id: usize) -> Result<PdfMetadata> {
    let doc = Document::load(pdf_path)
        .with_context(|| format!("Failed to open PDF {:?}", pdf_path))?;
    let pages = doc.get_pages().len();

    let meta = fs::metadata(pdf_path)
        .with_context(|| format!("Failed to read file metadata {:?}", pdf_path))?;

    // Clean path without Windows verbatim `\\?\` prefix for cleaner Excel hyperlinks and tables
    let clean_path_str = pdf_path
        .to_string_lossy()
        .trim_start_matches(r"\\?\")
        .to_string();
    let clean_path = Path::new(&clean_path_str);

    let file_name = clean_path
        .file_name()
        .unwrap_or_default()
        .to_string_lossy()
        .to_string();

    let parent_directory = clean_path
        .parent()
        .unwrap_or_else(|| Path::new(""))
        .to_string_lossy()
        .to_string();

    let file_extension = clean_path
        .extension()
        .map(|ext| format!(".{}", ext.to_string_lossy().to_lowercase()))
        .unwrap_or_default();

    let escaped_path = clean_path_str.replace('"', "\"\"");
    let escaped_name = file_name.replace('"', "\"\"");
    let file_name_hyperlink = format!(r#"=HYPERLINK("{escaped_path}", "{escaped_name}")"#);

    Ok(PdfMetadata {
        id: record_id,
        file_name,
        parent_directory,
        file_path: clean_path_str,
        file_size: meta.len(),
        date_created: format_system_time(meta.created()),
        date_modified: format_system_time(meta.modified()),
        pages,
        file_extension,
        file_name_hyperlink,
    })
}

/// Scans a file or directory for PDFs and exports their metadata in the requested format.
pub fn scan_and_export(
    input_path: &Path,
    output_path: Option<&Path>,
    export_format: &str,
    columns: Option<&[String]>,
) -> Result<String> {
    let fmt = export_format.trim().to_lowercase();
    let normalized_fmt = match fmt.as_str() {
        "excel" | "xlsx" => "xlsx",
        "md" | "markdown" => "markdown",
        "text" | "txt" => "txt",
        other @ ("csv" | "tsv" | "json" | "xml" | "html" | "clipboard") => other,
        _ => bail!("Unsupported export format: '{export_format}'"),
    };

    let mut pdf_files: Vec<PathBuf> = if input_path.is_file()
        && input_path
            .extension()
            .is_some_and(|ext| ext.eq_ignore_ascii_case("pdf"))
    {
        vec![input_path.to_path_buf()]
    } else if input_path.is_dir() {
        WalkDir::new(input_path)
            .into_iter()
            .filter_map(|e| e.ok())
            .filter(|e| {
                e.path().is_file()
                    && e.path()
                        .extension()
                        .is_some_and(|ext| ext.eq_ignore_ascii_case("pdf"))
            })
            .map(|e| e.path().to_path_buf())
            .collect()
    } else {
        bail!("Input path must be a directory or a PDF file: {}", input_path.display());
    };

    ensure!(
        !pdf_files.is_empty(),
        "No PDF files found in the specified path."
    );

    // Sort paths deterministically before parallel processing so IDs are predictable
    pdf_files.sort();

    let mut records: Vec<PdfMetadata> = pdf_files
        .par_iter()
        .filter_map(|pdf| match extract_metadata(pdf, 0) {
            Ok(meta) => Some(meta),
            Err(e) => {
                println!("[ERROR] {}: {:#}", pdf.display(), e);
                None
            }
        })
        .collect();

    ensure!(
        !records.is_empty(),
        "Failed to extract metadata from any PDF file."
    );

    // Assign sequential 1-based IDs after parallel extraction
    for (idx, rec) in records.iter_mut().enumerate() {
        rec.id = idx + 1;
    }

    // Filter requested columns while preserving user-specified order
    let active_cols: Vec<&str> = match columns {
        Some(cols) if !cols.is_empty() => {
            let valid: Vec<&str> = cols
                .iter()
                .filter_map(|c| ALL_COLUMNS.iter().copied().find(|&all| all == c.trim()))
                .collect();
            if valid.is_empty() {
                ALL_COLUMNS.to_vec()
            } else {
                valid
            }
        }
        _ => ALL_COLUMNS.to_vec(),
    };

    if normalized_fmt == "clipboard" {
        let tsv_content = render_delimited(&records, &active_cols, b'\t')?;
        let mut clipboard = Clipboard::new().context("Failed to initialize system clipboard")?;
        clipboard
            .set_text(tsv_content)
            .context("Failed to copy data to clipboard")?;
        return Ok(format!(
            "Copied {} records to the clipboard.",
            records.len()
        ));
    }

    let final_path = resolve_output_path(input_path, output_path, normalized_fmt);
    if let Some(parent) = final_path.parent().filter(|p| !p.as_os_str().is_empty()) {
        fs::create_dir_all(parent)
            .with_context(|| format!("Failed to create output directory {:?}", parent))?;
    }

    match normalized_fmt {
        "xlsx" => write_xlsx(&final_path, &records, &active_cols)?,
        "csv" => write_delimited_file(&final_path, &records, &active_cols, b',', true)?,
        "tsv" => write_delimited_file(&final_path, &records, &active_cols, b'\t', true)?,
        "json" => write_json(&final_path, &records, &active_cols)?,
        "xml" => write_xml(&final_path, &records, &active_cols)?,
        "html" => write_html(&final_path, &records, &active_cols)?,
        "markdown" => write_markdown(&final_path, &records, &active_cols)?,
        "txt" => write_plain_text(&final_path, &records, &active_cols)?,
        _ => unreachable!(),
    }

    Ok(format!(
        "Successfully exported {} records to:\n{}",
        records.len(),
        final_path.display()
    ))
}

fn resolve_output_path(input_path: &Path, output_path: Option<&Path>, ext: &str) -> PathBuf {
    match output_path {
        Some(out_p) if out_p.is_dir() => out_p.join(format!("pdf_export.{ext}")),
        Some(out_p) => {
            if out_p
                .extension()
                .is_some_and(|e| e.eq_ignore_ascii_case(ext))
            {
                out_p.to_path_buf()
            } else {
                out_p.with_extension(ext)
            }
        }
        None => {
            let base_dir = if input_path.is_dir() {
                input_path
            } else {
                input_path.parent().unwrap_or_else(|| Path::new("."))
            };
            base_dir.join(format!("pdf_export.{ext}"))
        }
    }
}

fn write_xlsx(path: &Path, records: &[PdfMetadata], cols: &[&str]) -> Result<()> {
    let mut workbook = Workbook::new();
    let worksheet = workbook.add_worksheet();

    // Write headers
    for (col_idx, &col_name) in cols.iter().enumerate() {
        worksheet.write_string(0, col_idx as u16, col_name)?;
    }

    // Write rows with proper types (numbers as numbers, hyperlinks as Excel formulas)
    for (row_idx, rec) in records.iter().enumerate() {
        let row = (row_idx + 1) as u32;
        for (col_idx, &col_name) in cols.iter().enumerate() {
            let col = col_idx as u16;
            match col_name {
                "id" => {
                    worksheet.write_number(row, col, rec.id as f64)?;
                }
                "file_size" => {
                    worksheet.write_number(row, col, rec.file_size as f64)?;
                }
                "pages" => {
                    worksheet.write_number(row, col, rec.pages as f64)?;
                }
                "file_name_hyperlink" => {
                    worksheet.write_formula(row, col, Formula::new(&rec.file_name_hyperlink))?;
                }
                _ => {
                    worksheet.write_string(row, col, rec.get_cell(col_name))?;
                }
            }
        }
    }

    workbook
        .save(path)
        .with_context(|| format!("Failed to save XLSX file {:?}", path))?;
    Ok(())
}

fn render_delimited(records: &[PdfMetadata], cols: &[&str], delimiter: u8) -> Result<String> {
    let mut wtr = csv::WriterBuilder::new()
        .delimiter(delimiter)
        .from_writer(Vec::new());

    wtr.write_record(cols)?;
    for rec in records {
        let row: Vec<String> = cols.iter().map(|&c| rec.get_cell(c)).collect();
        wtr.write_record(&row)?;
    }

    let bytes = wtr.into_inner()?;
    Ok(String::from_utf8(bytes)?)
}

fn write_delimited_file(
    path: &Path,
    records: &[PdfMetadata],
    cols: &[&str],
    delimiter: u8,
    with_utf8_bom: bool,
) -> Result<()> {
    let content = render_delimited(records, cols, delimiter)?;
    let mut file = File::create(path)?;
    if with_utf8_bom {
        // UTF-8 BOM ensures Excel opens Cyrillic characters properly
        file.write_all(b"\xEF\xBB\xBF")?;
    }
    file.write_all(content.as_bytes())?;
    Ok(())
}

fn write_json(path: &Path, records: &[PdfMetadata], cols: &[&str]) -> Result<()> {
    let json_rows: Vec<serde_json::Map<String, serde_json::Value>> = records
        .iter()
        .map(|rec| {
            let mut map = serde_json::Map::new();
            for &col in cols {
                let val = match col {
                    "id" => serde_json::json!(rec.id),
                    "file_size" => serde_json::json!(rec.file_size),
                    "pages" => serde_json::json!(rec.pages),
                    _ => serde_json::json!(rec.get_cell(col)),
                };
                map.insert(col.to_string(), val);
            }
            map
        })
        .collect();

    let file = File::create(path)?;
    serde_json::to_writer_pretty(file, &json_rows)?;
    Ok(())
}

fn escape_xml(s: &str) -> String {
    s.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
        .replace('\'', "&apos;")
}

fn write_xml(path: &Path, records: &[PdfMetadata], cols: &[&str]) -> Result<()> {
    let mut out = String::from("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<records>\n");
    for rec in records {
        out.push_str("  <record>\n");
        for &col in cols {
            let val = escape_xml(&rec.get_cell(col));
            out.push_str(&format!("    <{col}>{val}</{col}>\n"));
        }
        out.push_str("  </record>\n");
    }
    out.push_str("</records>\n");
    fs::write(path, out)?;
    Ok(())
}

fn write_html(path: &Path, records: &[PdfMetadata], cols: &[&str]) -> Result<()> {
    let mut out = String::from(
        "<!DOCTYPE html>\n<html>\n<head><meta charset=\"utf-8\"><title>PDF Export</title></head>\n<body>\n<table border=\"1\">\n  <thead>\n    <tr>",
    );
    for &col in cols {
        out.push_str(&format!("<th>{}</th>", escape_xml(col)));
    }
    out.push_str("</tr>\n  </thead>\n  <tbody>\n");

    for rec in records {
        out.push_str("    <tr>");
        for &col in cols {
            out.push_str(&format!("<td>{}</td>", escape_xml(&rec.get_cell(col))));
        }
        out.push_str("</tr>\n");
    }
    out.push_str("  </tbody>\n</table>\n</body>\n</html>\n");
    fs::write(path, out)?;
    Ok(())
}

fn write_markdown(path: &Path, records: &[PdfMetadata], cols: &[&str]) -> Result<()> {
    let mut out = String::new();
    out.push_str(&format!("| {} |\n", cols.join(" | ")));
    let separators: Vec<&str> = cols.iter().map(|_| "---").collect();
    out.push_str(&format!("| {} |\n", separators.join(" | ")));

    for rec in records {
        let cells: Vec<String> = cols
            .iter()
            .map(|&c| rec.get_cell(c).replace('|', "\\|"))
            .collect();
        out.push_str(&format!("| {} |\n", cells.join(" | ")));
    }
    fs::write(path, out)?;
    Ok(())
}

fn write_plain_text(path: &Path, records: &[PdfMetadata], cols: &[&str]) -> Result<()> {
    // Calculate max width for each column for clean alignment (like pandas to_string)
    let mut widths: Vec<usize> = cols.iter().map(|c| c.chars().count()).collect();
    let rows: Vec<Vec<String>> = records
        .iter()
        .map(|rec| {
            cols.iter()
                .enumerate()
                .map(|(i, &c)| {
                    let val = rec.get_cell(c);
                    widths[i] = widths[i].max(val.chars().count());
                    val
                })
                .collect()
        })
        .collect();

    let mut out = String::new();
    let header_line: Vec<String> = cols
        .iter()
        .enumerate()
        .map(|(i, &c)| format!("{:<width$}", c, width = widths[i]))
        .collect();
    out.push_str(&header_line.join("  "));
    out.push('\n');

    for row in rows {
        let line: Vec<String> = row
            .iter()
            .enumerate()
            .map(|(i, val)| format!("{:<width$}", val, width = widths[i]))
            .collect();
        out.push_str(&line.join("  "));
        out.push('\n');
    }

    fs::write(path, out)?;
    Ok(())
}