from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader


class PdfTextError(RuntimeError):
    pass


def _open_reader(path: str | Path) -> tuple[Path, PdfReader]:
    pdf_path = Path(path)
    try:
        reader = PdfReader(str(pdf_path))
    except Exception as exc:
        raise PdfTextError(f"Failed to open PDF {pdf_path}: {exc}") from exc
    return pdf_path, reader


def extract_text_default(path: str | Path) -> str:
    pdf_path, reader = _open_reader(path)
    chunks: list[str] = []
    for page_index, page in enumerate(reader.pages, start=1):
        try:
            page_text = page.extract_text() or ""
        except Exception as exc:
            raise PdfTextError(f"Failed to extract text from {pdf_path} page {page_index}: {exc}") from exc
        chunks.append(page_text)

    text = "\n".join(chunks)
    if not text.strip():
        raise PdfTextError(f"No extractable text layer found in {pdf_path}")
    return text


def extract_text(path: str | Path) -> str:
    pdf_path, reader = _open_reader(path)
    chunks: list[str] = []
    for page_index, page in enumerate(reader.pages, start=1):
        try:
            page_text = page.extract_text(extraction_mode="layout") or page.extract_text() or ""
        except Exception as exc:
            raise PdfTextError(f"Failed to extract text from {pdf_path} page {page_index}: {exc}") from exc
        chunks.append(page_text)

    text = "\n".join(chunks)
    if not text.strip():
        raise PdfTextError(f"No extractable text layer found in {pdf_path}")
    return text
