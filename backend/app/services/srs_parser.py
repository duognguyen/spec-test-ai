import io
from fastapi import HTTPException
from pypdf import PdfReader
from docx import Document

def extract_text_from_file(filename: str, content: bytes) -> str:
    ext = filename.lower().split(".")[-1]

    if ext in ("txt", "md"):
        return content.decode("utf-8", errors="ignore").strip()

    if ext == "pdf":
        reader = PdfReader(io.BytesIO(content))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages).strip()

    if ext == "docx":
        doc = Document(io.BytesIO(content))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        return "\n".join(paragraphs).strip()

    raise HTTPException(
        status_code=400,
        detail="Chỉ hỗ trợ file .pdf, .docx, .txt hoặc .md"
    )