from datetime import datetime
from pathlib import Path

import pandas as pd
import pymupdf


def extract_metadata(pdf_path: Path, record_id: int | None = None) -> dict:
    with pymupdf.open(pdf_path) as doc:
        pages = len(doc)
    
    stat = pdf_path.stat()
    return {
        'id': record_id,        
        'file_name': pdf_path.name,
        'parent_directory': str(pdf_path.parent),
        'file_path': str(pdf_path),
        'file_size': stat.st_size,
        'date_created': datetime.fromtimestamp(stat.st_ctime).isoformat(),
        'date_modified': datetime.fromtimestamp(stat.st_mtime).isoformat(),
        'pages': pages,
        'file_extension': pdf_path.suffix.lower(),
        'file_name_hyperlink': f'=HYPERLINK("{pdf_path}", "{pdf_path.name}")'
    }


def scan_and_export(input_path: str, output_path: str | None = None, export_format: str = 'xlsx', columns: list[str] | None = None)-> str:
    input_path = Path(input_path)
    
    if input_path.is_file() and input_path.suffix.lower() == '.pdf':
        pdf_files = [input_path]
    elif input_path.is_dir():
        pdf_files = list(input_path.rglob("*.pdf", case_sensitive=False))
    else:
        raise ValueError("Путь должен быть папкой или PDF файлом")
    
    if not pdf_files:
        raise ValueError("В указанном пути не найдено ни одного PDF файла")
    
    records = []
    for i, pdf in enumerate(pdf_files, 1):
        try:
            records.append(extract_metadata(pdf, i))
        except Exception as e:
            print(f"Ошибка {pdf.name}: {e}")
    
    if not records:
        raise ValueError("Не удалось извлечь данные ни из одного PDF файла")
    
    df = pd.DataFrame(records)
    
    if columns:
        available = df.columns.tolist()
        valid_columns = [col for col in columns if col in available]
        if valid_columns:
            df = df[valid_columns]
    
    if export_format == 'clipboard':
        df.to_clipboard(index=False, excel=True)
        return f"Данные ({len(df)} записей) скопированы в буфер обмена."

    if output_path:
        out_p = Path(output_path)
        if out_p.is_dir():
            out_p = out_p / f"pdf_export.{export_format}"
        elif out_p.suffix.lower() != f".{export_format}":
            out_p = out_p.with_suffix(f".{export_format}")
        final_path = out_p
    else:
        final_path = input_path.parent / f"pdf_export.{export_format}"

    exporters = {
        'xlsx': lambda: df.to_excel(final_path, index=False, engine='openpyxl'),
        'csv': lambda: df.to_csv(final_path, index=False, encoding='utf-8-sig'),
        'json': lambda: df.to_json(final_path, orient='records', force_ascii=False, indent=2),
        'xml': lambda: df.to_xml(final_path, index=False, pretty_print=True),
        'html': lambda: df.to_html(final_path, index=False),
        'markdown': lambda: df.to_markdown(final_path, index=False),
        'txt': lambda: df.to_string(final_path, index=False),
        'tsv': lambda: df.to_csv(final_path, sep='\t', index=False, encoding='utf-8-sig'),
    }
    
    if export_format not in exporters:
        raise ValueError(f"Неподдерживаемый формат: {export_format}")
    
    exporters[export_format]()
    return f"Успешно экспортировано {len(df)} записей в файл:\n{final_path}"