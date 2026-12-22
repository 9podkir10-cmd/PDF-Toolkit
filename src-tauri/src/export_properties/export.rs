use anyhow::{Context, Result, bail, ensure};
use arboard::Clipboard;
use chrono::{DateTime, Local};
use lopdf::Document;
use rayon::prelude::*;
use rust_xlsxwriter::{Formula, Workbook};
use serde::Serialize;
use std::borrow::Cow;
use std::fmt::Write as FmtWrite;
use std::fs::{self, File};
use std::io::{BufWriter, Write};
use std::path::{Path, PathBuf};
use std::time::SystemTime;
use walkdir::WalkDir;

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
}

impl PdfMetadata {
    fn build_hyperlink(&self) -> String {
        format!(
            r#"=HYPERLINK("{}", "{}")"#,
            self.file_path.replace('"', "\"\""),
            self.file_name.replace('"', "\"\"")
        )
    }

    fn get_cell(&self, col: &str) -> Cow<'_, str> {
        match col {
            "id" => Cow::Owned(self.id.to_string()),
            "file_name" => Cow::Borrowed(&self.file_name),
            "parent_directory" => Cow::Borrowed(&self.parent_directory),
            "file_path" => Cow::Borrowed(&self.file_path),
            "file_size" => Cow::Owned(self.file_size.to_string()),
            "date_created" => Cow::Borrowed(&self.date_created),
            "date_modified" => Cow::Borrowed(&self.date_modified),
            "pages" => Cow::Owned(self.pages.to_string()),
            "file_extension" => Cow::Borrowed(&self.file_extension),
            "file_name_hyperlink" => Cow::Owned(self.build_hyperlink()),
            _ => Cow::Borrowed(""),
        }
    }
}

fn format_system_time(st: std::io::Result<SystemTime>) -> String {
    st.map(|time| {
        DateTime::<Local>::from(time)
            .format("%Y-%m-%dT%H:%M:%S")
            .to_string()
    })
    .unwrap_or_default()
}

fn is_pdf(path: &Path) -> bool {
    path.is_file()
        && path
            .extension()
            .is_some_and(|ext| ext.eq_ignore_ascii_case("pdf"))
}

pub fn extract_metadata(pdf_path: &Path, record_id: usize) -> Result<PdfMetadata> {
    let pdf_meta = Document::load_metadata(pdf_path)
        .with_context(|| format!("Failed to read PDF metadata {:?}", pdf_path))?;

    let fs_meta = fs::metadata(pdf_path)
        .with_context(|| format!("Failed to read file metadata {:?}", pdf_path))?;

    let clean_path_str = pdf_path
        .to_string_lossy()
        .trim_start_matches(r"\\?\")
        .to_string();
    let clean_path = Path::new(&clean_path_str);

    let file_name = clean_path
        .file_name()
        .unwrap_or_default()
        .to_string_lossy()
        .into_owned();

    let parent_directory = clean_path
        .parent()
        .unwrap_or_else(|| Path::new(""))
        .to_string_lossy()
        .into_owned();

    let file_extension = clean_path
        .extension()
        .map(|ext| format!(".{}", ext.to_string_lossy().to_lowercase()))
        .unwrap_or_default();

    Ok(PdfMetadata {
        id: record_id,
        file_name,
        parent_directory,
        file_path: clean_path_str,
        file_size: fs_meta.len(),
        date_created: format_system_time(fs_meta.created()),
        date_modified: format_system_time(fs_meta.modified()),
        pages: pdf_meta.page_count as usize,
        file_extension,
    })
}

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

    let mut pdf_files: Vec<PathBuf> = if is_pdf(input_path) {
        vec![input_path.to_path_buf()]
    } else if input_path.is_dir() {
        WalkDir::new(input_path)
            .into_iter()
            .filter_map(Result::ok)
            .filter(|e| is_pdf(e.path()))
            .map(|e| e.into_path())
            .collect()
    } else {
        bail!(
            "Input path must be a directory or a PDF file: {}",
            input_path.display()
        );
    };

    ensure!(
        !pdf_files.is_empty(),
        "No PDF files found in the specified path."
    );
    pdf_files.sort_unstable();

    let mut records: Vec<PdfMetadata> = pdf_files
        .par_iter()
        .filter_map(|pdf| match extract_metadata(pdf, 0) {
            Ok(meta) => Some(meta),
            Err(e) => {
                eprintln!("[ERROR] {}: {:#}", pdf.display(), e);
                None
            }
        })
        .collect();

    ensure!(
        !records.is_empty(),
        "Failed to extract metadata from any PDF file."
    );

    for (idx, rec) in records.iter_mut().enumerate() {
        rec.id = idx + 1;
    }

    let active_cols: Vec<&str> = columns
        .map(|cols| {
            cols.iter()
                .filter_map(|c| ALL_COLUMNS.iter().copied().find(|&all| all == c.trim()))
                .collect::<Vec<_>>()
        })
        .filter(|v| !v.is_empty())
        .unwrap_or_else(|| ALL_COLUMNS.to_vec());

    if normalized_fmt == "clipboard" {
        let tsv_content = render_delimited(&records, &active_cols, b'\t')?;
        Clipboard::new()
            .context("Failed to initialize system clipboard")?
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
        "csv" => write_delimited_file(&final_path, &records, &active_cols, b',')?,
        "tsv" => write_delimited_file(&final_path, &records, &active_cols, b'\t')?,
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
        Some(p) if p.is_dir() => p.join(format!("pdf_export.{ext}")),
        Some(p) if p.extension().is_some_and(|e| e.eq_ignore_ascii_case(ext)) => p.to_path_buf(),
        Some(p) => p.with_extension(ext),
        None => {
            let base = if input_path.is_dir() {
                input_path
            } else {
                input_path.parent().unwrap_or_else(|| Path::new("."))
            };
            base.join(format!("pdf_export.{ext}"))
        }
    }
}

fn write_xlsx(path: &Path, records: &[PdfMetadata], cols: &[&str]) -> Result<()> {
    let mut workbook = Workbook::new();
    let worksheet = workbook.add_worksheet();

    for (col_idx, &col_name) in cols.iter().enumerate() {
        worksheet.write_string(0, col_idx as u16, col_name)?;
    }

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
                    worksheet.write_formula(row, col, Formula::new(rec.build_hyperlink()))?;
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
        .from_writer(Vec::with_capacity(records.len() * 128));

    wtr.write_record(cols)?;
    let mut row = Vec::with_capacity(cols.len());
    for rec in records {
        row.clear();
        row.extend(cols.iter().map(|&c| rec.get_cell(c)));
        wtr.write_record(row.iter().map(|s| s.as_bytes()))?;
    }

    Ok(String::from_utf8(wtr.into_inner()?)?)
}

fn write_delimited_file(
    path: &Path,
    records: &[PdfMetadata],
    cols: &[&str],
    delimiter: u8,
) -> Result<()> {
    let content = render_delimited(records, cols, delimiter)?;
    let mut writer = BufWriter::new(File::create(path)?);
    writer.write_all(b"\xEF\xBB\xBF")?;
    writer.write_all(content.as_bytes())?;
    writer.flush()?;
    Ok(())
}

fn write_json(path: &Path, records: &[PdfMetadata], cols: &[&str]) -> Result<()> {
    let json_rows: Vec<serde_json::Map<String, serde_json::Value>> = records
        .iter()
        .map(|rec| {
            cols.iter()
                .map(|&col| {
                    let val = match col {
                        "id" => serde_json::json!(rec.id),
                        "file_size" => serde_json::json!(rec.file_size),
                        "pages" => serde_json::json!(rec.pages),
                        _ => serde_json::json!(rec.get_cell(col)),
                    };
                    (col.to_string(), val)
                })
                .collect()
        })
        .collect();

    let writer = BufWriter::new(File::create(path)?);
    serde_json::to_writer_pretty(writer, &json_rows)?;
    Ok(())
}

fn escape_xml(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for ch in s.chars() {
        match ch {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            '"' => out.push_str("&quot;"),
            '\'' => out.push_str("&apos;"),
            _ => out.push(ch),
        }
    }
    out
}

fn write_xml(path: &Path, records: &[PdfMetadata], cols: &[&str]) -> Result<()> {
    let mut out = String::with_capacity(records.len() * 256);
    out.push_str("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<records>\n");

    for rec in records {
        out.push_str("  <record>\n");
        for &col in cols {
            let _ = writeln!(out, "    <{col}>{}</{col}>", escape_xml(&rec.get_cell(col)));
        }
        out.push_str("  </record>\n");
    }
    out.push_str("</records>\n");
    fs::write(path, out)?;
    Ok(())
}

fn write_html(path: &Path, records: &[PdfMetadata], cols: &[&str]) -> Result<()> {
    let mut out = String::with_capacity(records.len() * 256);
    out.push_str("<!DOCTYPE html>\n<html>\n<head>\n<meta charset=\"utf-8\">\n<title>PDF Export</title>\n</head>\n<body>\n<table border=\"1\">\n  <tr>\n    ");

    for &col in cols {
        let _ = write!(out, "<th>{}</th>", escape_xml(col));
    }
    out.push_str("\n  </tr>\n");

    for rec in records {
        out.push_str("  <tr>\n    ");
        for &col in cols {
            let _ = write!(out, "<td>{}</td>", escape_xml(&rec.get_cell(col)));
        }
        out.push_str("\n  </tr>\n");
    }

    out.push_str("</table>\n</body>\n</html>\n");
    fs::write(path, out)?;
    Ok(())
}

fn write_markdown(path: &Path, records: &[PdfMetadata], cols: &[&str]) -> Result<()> {
    let mut out = String::with_capacity(records.len() * 128);
    let _ = writeln!(out, "| {} |", cols.join(" | "));
    let _ = writeln!(out, "|{}|", " --- |".repeat(cols.len()));

    for rec in records {
        out.push('|');
        for &col in cols {
            let cell = rec.get_cell(col);
            let _ = write!(out, " {} |", cell.replace('|', "\\|"));
        }
        out.push('\n');
    }
    fs::write(path, out)?;
    Ok(())
}

fn write_plain_text(path: &Path, records: &[PdfMetadata], cols: &[&str]) -> Result<()> {
    let mut widths: Vec<usize> = cols.iter().map(|c| c.chars().count()).collect();
    let rows: Vec<Vec<Cow<'_, str>>> = records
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

    let mut out = String::with_capacity((records.len() + 1) * 128);
    for (i, &c) in cols.iter().enumerate() {
        if i > 0 {
            out.push_str("  ");
        }
        let _ = write!(out, "{:<width$}", c, width = widths[i]);
    }
    out.push('\n');

    for row in rows {
        for (i, val) in row.iter().enumerate() {
            if i > 0 {
                out.push_str("  ");
            }
            let _ = write!(out, "{:<width$}", val, width = widths[i]);
        }
        out.push('\n');
    }

    fs::write(path, out)?;
    Ok(())
}
