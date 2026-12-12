use anyhow::{Context, Result};
use lopdf::Document;
use rayon::prelude::*;
use std::collections::HashSet;
use std::fs;
use std::path::{Path, PathBuf};
use walkdir::WalkDir;


fn parse_page_spec(spec: &str, total_pages: u32) -> Result<Vec<u32>> {
    let spec = spec.trim().replace(' ', "");
    if spec.is_empty() {
        return Ok((1..=total_pages).collect());
    }
    if spec.starts_with('f') || spec.starts_with('F') {
        let n: u32 = spec[1..]
            .parse()
            .context("После 'f' должно быть число (например, f3)")?;
        if n == 0 || n > total_pages {
            anyhow::bail!("Запрошено {} стр., но в файле всего {}.", n, total_pages);
        }
        return Ok((1..=n).collect());
    }
    if spec.starts_with('l') || spec.starts_with('L') {
        let n: u32 = spec[1..]
            .parse()
            .context("После 'l' должно быть число (например, l2)")?;
        if n == 0 || n > total_pages {
            anyhow::bail!("Запрошено {} стр., но в файле всего {}.", n, total_pages);
        }
        return Ok(((total_pages - n + 1)..=total_pages).collect());
    }

    let mut pages = Vec::new();
    for part in spec.split(',') {
        let part = part.trim();
        if part.is_empty() {
            continue;
        }
        if let Some((start_str, end_str)) = part.split_once('-') {
            let start: u32 = start_str
                .parse()
                .with_context(|| format!("Некорректное начало диапазона: {}", start_str))?;
            let end: u32 = end_str
                .parse()
                .with_context(|| format!("Некорректный конец диапазона: {}", end_str))?;
            if start < 1 || end > total_pages || start > end {
                anyhow::bail!(
                    "Некорректный диапазон {}-{}. Допустимые страницы: 1..{}",
                    start,
                    end,
                    total_pages
                );
            }
            pages.extend(start..=end);
        } else {
            let page: u32 = part
                .parse()
                .with_context(|| format!("Некорректный номер страницы: {}", part))?;
            if page < 1 || page > total_pages {
                anyhow::bail!(
                    "Страница {} вне допустимого диапазона 1..{}",
                    page,
                    total_pages
                );
            }
            pages.push(page);
        }
    }

    if pages.is_empty() {
        anyhow::bail!("Не указано ни одной страницы.");
    }

    let mut seen = HashSet::new();
    pages.retain(|&p| seen.insert(p));
    Ok(pages)
}

pub fn extract_pages(
    pdf_path: &Path,
    output_dir: Option<&Path>,
    pages_spec: &str,
) -> Result<PathBuf> {
    let mut doc = Document::load(pdf_path)
        .with_context(|| format!("Ошибка при открытии PDF {:?}", pdf_path))?;

    let total_pages = doc.get_pages().len() as u32;
    if total_pages == 0 {
        anyhow::bail!("PDF-файл не содержит страниц.");
    }

    let keep_pages = parse_page_spec(pages_spec, total_pages)?;
    let all_pages: Vec<u32> = (1..=total_pages).collect();
    let remove_pages: Vec<u32> = all_pages
        .into_iter()
        .filter(|p| !keep_pages.contains(p))
        .collect();

    if !remove_pages.is_empty() {
        doc.delete_pages(&remove_pages);
    }

    // doc.prune_objects() удален, чтобы не ломать косвенные ссылки на ресурсы (шрифты, картинки)

    let out_dir = output_dir.map(|p| p.to_path_buf()).unwrap_or_else(|| {
        pdf_path
            .parent()
            .unwrap_or_else(|| Path::new("."))
            .to_path_buf()
    });

    fs::create_dir_all(&out_dir)
        .with_context(|| format!("Не удалось создать папку {:?}", out_dir))?;

    let stem = pdf_path.file_stem().unwrap_or_default().to_string_lossy();
    let suffix = pages_spec.replace([' ', ','], "_").replace("--", "-");
    let final_suffix = if suffix.is_empty() {
        "extracted".to_string()
    } else {
        suffix
    };
    let final_file = out_dir.join(format!("{}_{}.pdf", stem, final_suffix));

    // Используем стандартный save() вместо save_with_options для корректного XRef
    doc.save(&final_file)
        .with_context(|| format!("Ошибка при сохранении файла {:?}", final_file))?;

    println!("Сохранено: {:?}", final_file);
    Ok(final_file)
}

pub fn process_all_pdfs(
    directory: &Path,
    output_base_dir: Option<&Path>,
    pages_spec: &str,
) -> Result<Vec<PathBuf>> {
    let root = directory
        .canonicalize()
        .with_context(|| format!("Не удалось прочитать директорию {:?}", directory))?;

    let output_root = output_base_dir.map(|p| p.canonicalize().unwrap_or_else(|_| p.to_path_buf()));

    let pdf_files: Vec<PathBuf> = WalkDir::new(&root)
        .into_iter()
        .filter_map(|e| e.ok())
        .filter(|e| {
            e.path().is_file()
                && e.path()
                    .extension()
                    .map_or(false, |ext| ext.to_string_lossy().to_lowercase() == "pdf")
        })
        .filter(|e| {
            if let Some(ref out_root) = output_root {
                !e.path().starts_with(out_root)
            } else {
                true
            }
        })
        .map(|e| e.path().to_path_buf())
        .collect();

    if pdf_files.is_empty() {
        println!("PDF файлы в указанной директории не найдены.");
        return Ok(Vec::new());
    }

    let successful_files: Vec<PathBuf> = pdf_files
        .par_iter()
        .filter_map(|pdf_path| {
            let output_dir = if let Some(ref out_root) = output_root {
                let rel_parent = pdf_path
                    .parent()
                    .unwrap_or(&root)
                    .strip_prefix(&root)
                    .unwrap_or(Path::new(""));
                Some(out_root.join(rel_parent))
            } else {
                None
            };

            match extract_pages(pdf_path, output_dir.as_deref(), pages_spec) {
                Ok(out_file) => Some(out_file),
                Err(e) => {
                    eprintln!("Ошибка при обработке {:?}: {}", pdf_path, e);
                    None
                }
            }
        })
        .collect();

    Ok(successful_files)
}