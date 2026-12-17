use anyhow::{ensure, Context, Result};
use lopdf::Document;
use rayon::prelude::*;
use std::collections::HashSet;
use std::fs;
use std::path::{Path, PathBuf};
use walkdir::WalkDir;

fn parse_pages_spec(spec: &str, total_pages: u32) -> Result<HashSet<u32>> {
    let spec = spec.replace(char::is_whitespace, "");
    ensure!(!spec.is_empty(), "No pages specified. See `split --help`.");

    let parse_prefix = |rest: &str| -> Result<u32> {
        let n: u32 = rest
            .parse()
            .context("Expected a number after 'f'/'l' (e.g., 'f2'). See `split --help`.")?;
        ensure!(
            n > 0 && n <= total_pages,
            "Requested {n} pages, but the file only has {total_pages}."
        );
        Ok(n)
    };

    if let Some(rest) = spec.strip_prefix(['f', 'F']) {
        return Ok((1..=parse_prefix(rest)?).collect());
    }
    if let Some(rest) = spec.strip_prefix(['l', 'L']) {
        let n = parse_prefix(rest)?;
        return Ok(((total_pages - n + 1)..=total_pages).collect());
    }

    let mut pages = HashSet::new();
    for part in spec.split(',').filter(|s| !s.is_empty()) {
        let (start, end): (u32, u32) = match part.split_once('-') {
            Some((a, b)) => (
                a.parse().with_context(|| {
                    format!("Invalid range start: '{a}'. See `split --help`.")
                })?,
                b.parse().with_context(|| {
                    format!("Invalid range end: '{b}'. See `split --help`.")
                })?,
            ),
            None => {
                let p = part.parse().with_context(|| {
                    format!("Invalid page number: '{part}'. See `split --help`.")
                })?;
                (p, p)
            }
        };

        ensure!(
            start >= 1 && end <= total_pages && start <= end,
            "Invalid range {start}-{end}. Valid pages: 1-{total_pages}."
        );
        pages.extend(start..=end);
    }

    ensure!(
        !pages.is_empty(),
        "No pages specified. See `split --help`."
    );

    Ok(pages)
}

pub fn extract_pages(
    pdf_path: &Path,
    output_dir: Option<&Path>,
    pages_spec: &str,
) -> Result<PathBuf> {
    let mut doc = Document::load(pdf_path)
        .with_context(|| format!("Failed to open PDF {:?}", pdf_path))?;

    let total_pages = doc.get_pages().len() as u32;
    ensure!(total_pages > 0, "File contains no pages.");

    let keep_pages = parse_pages_spec(pages_spec, total_pages)?;
    let remove_pages: Vec<u32> = (1..=total_pages)
        .filter(|p| !keep_pages.contains(p))
        .collect();

    if !remove_pages.is_empty() {
        doc.delete_pages(&remove_pages);
    }

    let out_dir = output_dir
        .or_else(|| pdf_path.parent().filter(|p| !p.as_os_str().is_empty()))
        .unwrap_or(Path::new("."));

    fs::create_dir_all(out_dir)
        .with_context(|| format!("Failed to create directory {:?}", out_dir))?;

    let stem = pdf_path
        .file_stem()
        .and_then(|s| s.to_str())
        .filter(|s| !s.is_empty())
        .unwrap_or("document");

    let clean_spec: String = pages_spec
        .chars()
        .filter(|c| !c.is_whitespace())
        .map(|c| if c == ',' { '_' } else { c })
        .collect();

    let suffix = if clean_spec.is_empty() {
        "extracted"
    } else {
        &clean_spec
    };
    let final_file = out_dir.join(format!("{stem}_{suffix}.pdf"));

    doc.save(&final_file)
        .with_context(|| format!("Failed to save file {:?}", final_file))?;

    println!("Saved: {}", final_file.display());
    Ok(final_file)
}

pub fn process_all_pdfs(
    directory: &Path,
    output_base_dir: Option<&Path>,
    pages_spec: &str,
) -> Result<Vec<PathBuf>> {
    let root = directory
        .canonicalize()
        .with_context(|| format!("Failed to read directory {:?}", directory))?;

    let output_root = output_base_dir
        .map(|p| p.canonicalize().or_else(|_| std::path::absolute(p)))
        .transpose()?;

    let pdf_files: Vec<PathBuf> = WalkDir::new(&root)
        .into_iter()
        .filter_map(|e| e.ok())
        .filter(|e| {
            e.path().is_file()
                && e.path()
                    .extension()
                    .is_some_and(|ext| ext.eq_ignore_ascii_case("pdf"))
        })
        .filter(|e| {
            output_root
                .as_ref()
                .is_none_or(|out_root| !e.path().starts_with(out_root))
        })
        .map(|e| e.path().to_path_buf())
        .collect();

    if pdf_files.is_empty() {
        println!("No PDF files found in the specified directory.");
        return Ok(Vec::new());
    }

    let successful_files: Vec<PathBuf> = pdf_files
        .par_iter()
        .filter_map(|pdf_path| {
            let output_dir = output_root.as_ref().map(|out_root| {
                let rel_parent = pdf_path
                    .parent()
                    .unwrap_or(&root)
                    .strip_prefix(&root)
                    .unwrap_or(Path::new(""));
                out_root.join(rel_parent)
            });

            match extract_pages(pdf_path, output_dir.as_deref(), pages_spec) {
                Ok(out_file) => Some(out_file),
                Err(e) => {
                    eprintln!("Error processing {:?}: {}", pdf_path, e);
                    None
                }
            }
        })
        .collect();

    Ok(successful_files)
}