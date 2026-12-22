use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StructureResult {
    pub moved: usize,
    pub errors: usize,
    pub details: Vec<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub error: Option<String>,
}

pub fn sanitize_segment(segment: &str) -> String {
    let filtered: String = segment
        .chars()
        .filter(|c| {
            c.is_ascii_alphanumeric()
                || matches!(c, 'а'..='я' | 'А'..='Я' | 'ё' | 'Ё' | '-')
                || c.is_whitespace()
        })
        .collect();
    filtered.split_whitespace().collect::<Vec<_>>().join(" ")
}

pub fn build_path_from_structure(structure_template: &str, zone_texts: &[String]) -> PathBuf {
    let mut path_str = structure_template.to_string();
    for (i, text) in zone_texts.iter().enumerate() {
        path_str = path_str.replace(&format!("{{zone{i}}}"), text);
    }

    let mut out = PathBuf::new();
    for raw in path_str.split('/') {
        if raw.trim().is_empty() {
            continue;
        }
        let cleaned = sanitize_segment(raw);
        if !cleaned.is_empty() {
            out.push(cleaned);
        }
    }
    out
}

fn resolve_manifest_path(base_dir: &Path) -> Option<PathBuf> {
    let direct = base_dir.join("manifest.json");
    if direct.exists() {
        return Some(direct);
    }
    let dir_name = base_dir.file_name()?.to_str()?;
    let hardlink_manifest = base_dir
        .with_file_name(format!("{dir_name}_hardlink"))
        .join("manifest.json");
    if hardlink_manifest.exists() {
        return Some(hardlink_manifest);
    }
    None
}

fn move_file(from: &Path, to: &Path) -> Result<(), String> {
    if fs::rename(from, to).is_ok() {
        return Ok(());
    }
    fs::copy(from, to).map_err(|e| e.to_string())?;
    fs::remove_file(from).map_err(|e| e.to_string())
}

pub fn structure_pdfs(base_dir: &Path, pending_ids: &[String]) -> StructureResult {
    let Some(manifest_path) = resolve_manifest_path(base_dir) else {
        let dir_name = base_dir
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or_default();
        return StructureResult {
            moved: 0,
            errors: 0,
            details: Vec::new(),
            error: Some(format!(
                "manifest.json не найден ни в {}, ни в {dir_name}_hardlink",
                base_dir.display()
            )),
        };
    };

    let mut service = super::open_manifest_service(&manifest_path);
    if !matches!(service.load(), Ok(Some(_))) {
        return StructureResult {
            moved: 0,
            errors: 0,
            details: Vec::new(),
            error: Some("Не удалось загрузить манифест".to_string()),
        };
    }

    let actual_base_dir = manifest_path
        .parent()
        .map(Path::to_path_buf)
        .unwrap_or_else(|| base_dir.to_path_buf());

    let mut moved = 0usize;
    let mut errors = 0usize;
    let mut details = Vec::new();

    for record_id in pending_ids {
        let Some(record) = service.get_record_mut(record_id) else {
            errors += 1;
            details.push(format!("Запись с ID {record_id} не найдена"));
            continue;
        };

        if !record.ocr.is_recognized || record.structure.structured {
            continue;
        }

        let Some(structure_template) = record.structure.used_structure.clone() else {
            continue;
        };
        let zone_texts = record.ocr.zone_texts.clone();
        if structure_template.is_empty() || zone_texts.is_empty() {
            continue;
        }

        let rel_path = build_path_from_structure(&structure_template, &zone_texts);
        if rel_path.as_os_str().is_empty() {
            details.push(format!("Пустой путь для {}, пропускаем", record.filename));
            continue;
        }

        let source_file = actual_base_dir.join(&record.filename);
        if !source_file.exists() {
            errors += 1;
            details.push(format!("Файл не найден: {}", source_file.display()));
            continue;
        }

        let target_dir = actual_base_dir.join(&rel_path);
        if let Err(e) = fs::create_dir_all(&target_dir) {
            errors += 1;
            details.push(format!("Ошибка перемещения {}: {e}", record.filename));
            continue;
        }

        let Some(file_name) = source_file.file_name().map(|n| n.to_os_string()) else {
            errors += 1;
            details.push(format!("Некорректное имя файла: {}", record.filename));
            continue;
        };
        let target_file = target_dir.join(&file_name);

        match move_file(&source_file, &target_file) {
            Ok(()) => {
                moved += 1;
                record.structure.structured = true;
                let moved_rel = target_file
                    .strip_prefix(&actual_base_dir)
                    .unwrap_or(&target_file)
                    .to_string_lossy()
                    .replace('\\', "/");
                record.structure.moved_to = Some(moved_rel);
                details.push(format!(
                    "Перемещён: {} → {}",
                    file_name.to_string_lossy(),
                    target_file.display()
                ));
            }
            Err(e) => {
                errors += 1;
                details.push(format!(
                    "Ошибка перемещения {}: {e}",
                    file_name.to_string_lossy()
                ));
            }
        }
    }

    let _ = service.save();
    StructureResult {
        moved,
        errors,
        details,
        error: None,
    }
}

#[derive(Default)]
struct TreeNode {
    files: usize,
    children: BTreeMap<String, TreeNode>,
}

fn render_tree(node: &TreeNode, indent: usize, out: &mut Vec<String>) {
    let len = node.children.len();
    for (i, (key, child)) in node.children.iter().enumerate() {
        let is_last = i + 1 == len;
        let branch = if is_last { "└── " } else { "├── " };
        let prefix = format!("{}{branch}", "    ".repeat(indent));
        let line = if child.files > 0 {
            format!("{prefix}{key}/ ({} files)", child.files)
        } else {
            format!("{prefix}{key}/")
        };
        out.push(line);
        render_tree(child, indent + 1, out);
    }
}

pub fn preview_structure(base_dir: &Path) -> String {
    let Some(manifest_path) = resolve_manifest_path(base_dir) else {
        return "manifest.json не найден.".to_string();
    };

    let mut service = super::open_manifest_service(&manifest_path);
    let Ok(Some(manifest)) = service.load() else {
        return "Не удалось загрузить манифест.".to_string();
    };

    let mut paths = Vec::new();
    for record in manifest.records.values() {
        if record.structure.structured || !record.ocr.is_recognized {
            continue;
        }
        let Some(ref structure_template) = record.structure.used_structure else {
            continue;
        };
        if structure_template.is_empty() || record.ocr.zone_texts.is_empty() {
            continue;
        }
        let rel_path = build_path_from_structure(structure_template, &record.ocr.zone_texts);
        let parts: Vec<String> = rel_path
            .components()
            .map(|c| c.as_os_str().to_string_lossy().to_string())
            .collect();
        if !parts.is_empty() {
            paths.push(parts);
        }
    }

    if paths.is_empty() {
        return "Нет файлов для структуризации (все уже обработаны или нет шаблона структуры)."
            .to_string();
    }

    let mut root = TreeNode::default();
    for parts in paths {
        let mut current = &mut root;
        for part in parts {
            current = current.children.entry(part).or_default();
        }
        current.files += 1;
    }

    let mut lines = Vec::new();
    render_tree(&root, 0, &mut lines);
    lines.join("\n")
}
