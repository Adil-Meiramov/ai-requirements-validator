import os
from pathlib import Path

def load_document(file_path: str) -> str:
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Файл не найден: {file_path}")

    ext = path.suffix.lower()

    if ext in [".md", ".markdown", ".txt", ".rst"]:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()

    elif ext == ".pdf":
        return _load_pdf(path)

    else:
        # Пытаемся прочитать как текст
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                return f.read()
        except Exception as e:
            raise ValueError(f"Неподдерживаемый формат файла: {ext}. Ошибка: {e}")

def _load_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        text_parts = []
        for i, page in enumerate(reader.pages):
            page_text = page.extract_text()
            if page_text:
                text_parts.append(f"--- Страница {i + 1} ---\n{page_text}")
        return "\n\n".join(text_parts)
    except ImportError:
        try:
            import pdfplumber
            with pdfplumber.open(str(path)) as pdf:
                text_parts = []
                for i, page in enumerate(pdf.pages):
                    pt = page.extract_text()
                    if pt:
                        text_parts.append(f"--- Страница {i + 1} ---\n{pt}")
                return "\n\n".join(text_parts)
        except ImportError:
            raise RuntimeError("Для чтения PDF установите pypdf или pdfplumber (pip install pypdf)")
