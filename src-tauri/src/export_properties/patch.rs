use std::collections::HashSet;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::thread;

use anyhow::{Context, Result, anyhow};
use clap::Parser;
use lopdf::Document as LopdfDocument;
use pdfium_render::prelude::{PdfRenderConfig, Pdfium};
use rayon::prelude::*;
use rxing::helpers::detect_multiple_in_luma_with_hints;
use rxing::{BarcodeFormat, DecodeHints, Exceptions};
use walkdir::WalkDir;

const CHUNK_SIZE: usize = 50;
const PARALLEL_THRESHOLD: usize = 100;
const ENV_PAGE_RANGE: &str = "PDF_CLI_PAGE_RANGE";
const ENV_NO_SPLIT: &str = "PDF_CLI_NO_SPLIT";

#[derive(Parser, Debug)]
pub struct Patch {
    #[arg(short = 'i', long)]
    pub input: PathBuf,

    #[arg(short = 'o', long)]
    pub output: Option<PathBuf>,

    #[arg(short = 'm', long, value_parser = ["patch1", "patch2", "patch3", "patch4", "patchT"])]
    pub mode: String,
}

struct BarcodeRecord {
    file: String,
    page: usize,
    format: String,
    text: String,
}

pub fn run(patch: Patch) -> Result<()> {
    let env_range = std::env::var(ENV_PAGE_RANGE).ok().filter(|s| !s.is_empty());
    let env_no_split = std::env::var(ENV_NO_SPLIT).is_ok();

    if env_range.is_none() && !env_no_split {
        if let Ok(total_pages) = count_pages(&patch.input) {
            if total_pages > PARALLEL_THRESHOLD {
                return run_parallel(&patch, total_pages);
            }
        }
    }

    let pdf_paths = collect_pdf_paths(&patch.input)?;
    let mut all_records = Vec::new();
    let mut created_files = Vec::new();

    for path in pdf_paths {
        let pages = find_barcode_pages(&path, &patch.mode, env_range.as_deref())?;
        if pages.is_empty() {
            continue;
        }

        let records = build_records(&path, &pages, &patch.mode);
        all_records.extend(records);

        if !env_no_split {
            let split_files = split_pdf_by_barcode(&path, &pages, patch.output.as_deref())?;
            created_files.extend(split_files);
        }
    }

    if let Some(output_dir) = &patch.output {
        fs::create_dir_all(output_dir).with_context(|| {
            format!("failed to create output directory {}", output_dir.display())
        })?;

        let out_path = output_dir.join(format!("barcodes_{}.txt", patch.mode));
        let mut content = String::new();
        for record in &all_records {
            content.push_str(&format!(
                "{}\t{}\t{}\t{}\n",
                record.file, record.page, record.format, record.text
            ));
        }
        fs::write(&out_path, content)
            .with_context(|| format!("failed to write {}", out_path.display()))?;
    } else {
        for record in &all_records {
            println!(
                "{}\t{}\t{}\t{}",
                record.file, record.page, record.format, record.text
            );
        }
    }

    for f in &created_files {
        println!("Created: {}", f);
    }

    Ok(())
}

fn run_parallel(patch: &Patch, total_pages: usize) -> Result<()> {
    let exe = std::env::current_exe()?;

    let mut ranges: Vec<(usize, usize)> = Vec::new();
    let mut start = 1usize;
    while start <= total_pages {
        let end = (start + CHUNK_SIZE - 1).min(total_pages);
        ranges.push((start, end));
        start = end + 1;
    }

    let mut handles = Vec::new();
    for (start, end) in ranges {
        let exe = exe.clone();
        let input = patch.input.clone();
        let mode = patch.mode.clone();

        let handle = thread::spawn(move || -> Result<Vec<usize>> {
            let output = Command::new(&exe)
                .arg("patch")
                .arg("-i")
                .arg(&input)
                .arg("-m")
                .arg(&mode)
                .env(ENV_PAGE_RANGE, format!("{}-{}", start, end))
                .env(ENV_NO_SPLIT, "1")
                .output()
                .with_context(|| "failed to spawn worker process")?;

            let stdout = String::from_utf8_lossy(&output.stdout);
            let mut pages = Vec::new();
            for line in stdout.lines() {
                let parts: Vec<&str> = line.split('\t').collect();
                if parts.len() >= 2 {
                    if let Ok(page) = parts[1].parse::<usize>() {
                        pages.push(page);
                    }
                }
            }
            Ok(pages)
        });

        handles.push(handle);
    }

    let mut all_pages = Vec::new();
    for handle in handles {
        let pages = handle
            .join()
            .map_err(|_| anyhow!("worker thread panicked"))??;
        all_pages.extend(pages);
    }

    all_pages.sort();
    all_pages.dedup();

    if all_pages.is_empty() {
        return Ok(());
    }

    let records = build_records(&patch.input, &all_pages, &patch.mode);
    if let Some(output_dir) = &patch.output {
        fs::create_dir_all(output_dir)?;
        let out_path = output_dir.join(format!("barcodes_{}.txt", patch.mode));
        let mut content = String::new();
        for record in &records {
            content.push_str(&format!(
                "{}\t{}\t{}\t{}\n",
                record.file, record.page, record.format, record.text
            ));
        }
        fs::write(&out_path, content)?;
    } else {
        for record in &records {
            println!(
                "{}\t{}\t{}\t{}",
                record.file, record.page, record.format, record.text
            );
        }
    }

    let split_files = split_pdf_by_barcode(&patch.input, &all_pages, patch.output.as_deref())?;
    for f in &split_files {
        println!("Created: {}", f);
    }

    Ok(())
}

fn count_pages(input: &Path) -> Result<usize> {
    let doc = LopdfDocument::load(input)
        .with_context(|| format!("failed to load PDF {}", input.display()))?;
    Ok(doc.get_pages().len() as usize)
}

fn parse_page_range(spec: &str) -> Result<(usize, usize)> {
    let parts: Vec<&str> = spec.split('-').collect();
    if parts.len() != 2 {
        return Err(anyhow!("invalid page range: {}", spec));
    }
    let start = parts[0]
        .parse::<usize>()
        .map_err(|_| anyhow!("invalid start page"))?;
    let end = parts[1]
        .parse::<usize>()
        .map_err(|_| anyhow!("invalid end page"))?;
    if start == 0 || end < start {
        return Err(anyhow!("invalid page range: {}", spec));
    }
    Ok((start, end))
}

fn collect_pdf_paths(input: &Path) -> Result<Vec<PathBuf>> {
    if input.is_file() {
        let is_pdf = input
            .extension()
            .and_then(|e| e.to_str())
            .map(|e| e.eq_ignore_ascii_case("pdf"))
            .unwrap_or(false);
        if !is_pdf {
            return Err(anyhow!("input file is not a PDF: {}", input.display()));
        }
        return Ok(vec![input.to_path_buf()]);
    }

    if input.is_dir() {
        let mut paths = Vec::new();
        for entry in WalkDir::new(input) {
            let entry = entry.context("failed to read directory entry")?;
            let path = entry.path();
            let is_pdf = path
                .extension()
                .and_then(|e| e.to_str())
                .map(|e| e.eq_ignore_ascii_case("pdf"))
                .unwrap_or(false);
            if path.is_file() && is_pdf {
                paths.push(path.to_path_buf());
            }
        }
        return Ok(paths);
    }

    Err(anyhow!("input path does not exist: {}", input.display()))
}

fn find_barcode_pages(path: &Path, mode: &str, page_range: Option<&str>) -> Result<Vec<usize>> {
    let pdfium = Pdfium::default();
    let document = pdfium
        .load_pdf_from_file(path, None)
        .with_context(|| format!("failed to load PDF {}", path.display()))?;

    let render_config = PdfRenderConfig::new()
        .set_target_width(1240)
        .set_maximum_height(1754);

    let target = mode.to_uppercase().replace(' ', "");

    let range = match page_range {
        Some(spec) => Some(parse_page_range(spec)?),
        None => None,
    };

    let mut page_images: Vec<(usize, image::GrayImage)> = Vec::new();
    for (page_index, page) in document.pages().iter().enumerate() {
        let page_num = page_index + 1;
        if let Some((start, end)) = range {
            if page_num < start || page_num > end {
                continue;
            }
        }
        match page.render_with_config(&render_config) {
            Ok(img) => {
                let as_img = img.as_image();
                let luma = as_img.to_luma8();
                page_images.push((page_num, luma));
            }
            Err(_) => continue,
        }
    }

    let found_pages: Vec<usize> = page_images
        .into_par_iter()
        .filter_map(|(page_num, luma)| {
            let (width, height) = luma.dimensions();
            let raw = luma.into_raw();

            let mut hints = DecodeHints {
                TryHarder: Some(true),
                PossibleFormats: Some(HashSet::from([BarcodeFormat::CODE_39])),
                ..Default::default()
            };

            let results = match detect_multiple_in_luma_with_hints(raw, width, height, &mut hints) {
                Ok(r) => r,
                Err(Exceptions::NotFoundException(_)) => return None,
                Err(_) => return None,
            };

            for result in results {
                let text = result.getText().replace(' ', "").to_uppercase();
                if text == target {
                    return Some(page_num);
                }
            }
            None
        })
        .collect();

    Ok(found_pages)
}

fn build_records(path: &Path, pages: &[usize], mode: &str) -> Vec<BarcodeRecord> {
    pages
        .iter()
        .map(|&page| BarcodeRecord {
            file: path.display().to_string(),
            page,
            format: "CODE_39".to_string(),
            text: mode.to_uppercase().replace(' ', ""),
        })
        .collect()
}

fn split_pdf_by_barcode(
    path: &Path,
    barcode_pages: &[usize],
    output_dir: Option<&Path>,
) -> Result<Vec<String>> {
    if barcode_pages.is_empty() {
        return Ok(Vec::new());
    }

    let pdf_file = Path::new(path);
    let out_dir = match output_dir {
        Some(dir) => dir.to_path_buf(),
        None => pdf_file.parent().unwrap().join(format!(
            "{}_split",
            pdf_file.file_stem().unwrap().to_string_lossy()
        )),
    };
    fs::create_dir_all(&out_dir)?;

    let doc = LopdfDocument::load(path)?;
    let total_pages = doc.get_pages().len() as usize;

    let mut separators: Vec<usize> = barcode_pages.to_vec();
    separators.sort();
    separators.dedup();

    let mut ranges: Vec<(usize, usize)> = Vec::new();
    let mut start = 1usize;
    for &sep in &separators {
        if sep > start {
            ranges.push((start, sep - 1));
        }
        start = sep + 1;
    }
    if start <= total_pages {
        ranges.push((start, total_pages));
    }

    let mut created = Vec::new();
    for (idx, &(start_page, end_page)) in ranges.iter().enumerate() {
        let part = idx + 1;
        let mut new_doc = doc.clone();

        let mut to_delete: Vec<u32> = (1..=total_pages as u32)
            .filter(|p| !(start_page as u32..=end_page as u32).contains(p))
            .collect();
        to_delete.sort();
        to_delete.reverse();

        if !to_delete.is_empty() {
            new_doc.delete_pages(&to_delete);
        }

        let filename = out_dir.join(format!(
            "{}_part{}.pdf",
            pdf_file.file_stem().unwrap().to_string_lossy(),
            part
        ));
        new_doc.save(&filename)?;
        created.push(filename.display().to_string());
    }

    Ok(created)
}
