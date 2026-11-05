from pathlib import Path

import pymupdf


def extract_pages(pdf_path, output_dir=None, mode='first', value=None, start=None, end=None, log_callback=None):
    def log(message):
        if log_callback:
            log_callback(message)

    pdf_name = Path(pdf_path).name

    try:
        with pymupdf.open(pdf_path) as pdf_document:
            total_pages = len(pdf_document)

            if mode in ('first', 'last'):
                if not value or value <= 0:
                    raise ValueError("Укажите положительное число страниц.")
                if value > total_pages:
                    raise ValueError(f"Запрошено {value} стр., но в файле всего {total_pages}.")
                
                if mode == 'first':
                    start_page, end_page, suffix = 0, value - 1, f"first_{value}_pages"
                else:
                    start_page, end_page, suffix = total_pages - value, total_pages - 1, f"last_{value}_pages"
            
            elif mode == 'range':
                if start is None or end is None:
                    raise ValueError("Укажите начальную и конечную страницу.")
                if start < 1 or end > total_pages or start > end:
                    raise ValueError(f"Некорректный диапазон. Допустимые страницы: 1..{total_pages}")
                start_page, end_page, suffix = start - 1, end - 1, f"pages_{start}-{end}"
            
            else:
                raise ValueError("Неизвестный режим работы.")

            output_path = Path(output_dir or Path(pdf_path).parent)
            output_path.mkdir(parents=True, exist_ok=True)
            final_file = output_path / f"{Path(pdf_path).stem}_{suffix}.pdf"

            with pymupdf.open() as new_pdf:
                new_pdf.insert_pdf(pdf_document, from_page=start_page, to_page=end_page)
                new_pdf.save(str(final_file))
            
            log(f"Сохранено: {final_file}")
            return final_file

    except ValueError:
        raise
    except Exception as e:
        raise RuntimeError(f"Ошибка при обработке {pdf_name}: {e}") from e


def process_all_pdfs(directory, output_base_dir=None, mode='first', value=None, start=None, end=None, log_callback=None):
    root = Path(directory).resolve()
    output_root = Path(output_base_dir).resolve() if output_base_dir else None

    pdf_files = []
    for p in root.rglob("*.pdf", case_sensitive=False):
        if not p.is_file():
            continue
        if output_root:
            try:
                p.relative_to(output_root)
                continue
            except ValueError:
                pass
        pdf_files.append(p)
    pdf_files.sort()

    if not pdf_files:
        if log_callback:
            log_callback("PDF файлы в указанной директории не найдены.")
        return []

    successful_files = []
    for pdf_path in pdf_files:
        if output_root:
            relative_parent = pdf_path.parent.relative_to(root)
            output_dir = output_root / relative_parent
        else:
            output_dir = pdf_path.parent

        try:
            out_file = extract_pages(str(pdf_path), output_dir, mode, value, start, end, log_callback)
            if out_file:
                successful_files.append(out_file)
        except Exception as e:
            if log_callback:
                log_callback(str(e))
    return successful_files