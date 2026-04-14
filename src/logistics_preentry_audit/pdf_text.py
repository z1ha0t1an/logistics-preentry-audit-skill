from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader


class PdfTextError(RuntimeError):
    pass



def extract_text(path: str | Path) -> str:
    pdf_path = Path(path)
    try:
        reader = PdfReader(str(pdf_path))
    except Exception as exc:
        raise PdfTextError(f"Failed to open PDF {pdf_path}: {exc}") from exc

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
