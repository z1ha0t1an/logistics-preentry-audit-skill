from __future__ import annotations

import subprocess
from pathlib import Path


class PdfTextError(RuntimeError):
    pass



def extract_text(path: str | Path) -> str:
    pdf_path = Path(path)
    result = subprocess.run(
        ["pdftotext", "-layout", str(pdf_path), "-"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise PdfTextError(result.stderr.strip() or f"pdftotext failed for {pdf_path}")
    text = result.stdout
    if not text.strip():
        raise PdfTextError(f"No extractable text layer found in {pdf_path}")
    return text
