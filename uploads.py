from zipfile import ZipFile

import pdfplumber
from docx import Document


def read_resume(upload):
    file = upload.file
    extension = upload.filename.rsplit(".", 1)[-1].lower()
    if extension not in {"txt", "docx", "pdf"}:
        raise ValueError("Choose a PDF, DOCX or UTF-8 text file.")
    if file.seek(0, 2) > 5 * 1024 * 1024:
        raise ValueError("Choose a file up to 5 MB.")
    file.seek(0)
    try:
        if extension == "txt":
            text = file.read().decode("utf-8-sig")
        elif extension == "docx":
            with ZipFile(file) as archive:
                if sum(item.file_size for item in archive.infolist()) > 30_000_000:
                    raise ValueError
            doc = Document(file)
            lines = [p.text for p in doc.paragraphs]
            for table in doc.tables:
                for row in table.rows:
                    lines.extend(cell.text for cell in row.cells)
            text = "\n".join(lines)
        else:
            with pdfplumber.open(file) as pdf:
                if len(pdf.pages) > 20:
                    raise ValueError
                text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    except Exception as exc:
        raise ValueError("Cannot read this file. Try an unlocked document under 21 pages or paste its text.") from exc
    if not text.strip() or "\x00" in text:
        raise ValueError("No readable text found. For scanned documents, paste the resume text.")
    return text.strip()
