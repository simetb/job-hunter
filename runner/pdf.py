"""Reading PDFs: their text and, for the template, an image of the first pages."""

from pathlib import Path

import pypdfium2


def extract_text(path: Path) -> str:
    """Text of all pages. Empty if the PDF has no text, for example when it is scanned."""
    with pypdfium2.PdfDocument(path) as pdf:
        pages = [page.get_textpage().get_text_bounded() for page in pdf]
    # PDFium marks with U+FFFE the hyphen that splits a word at the end of a line.
    full = "\n\n".join(pages).replace("\r\n", "\n").replace("￾", "-").replace("\0", "")
    return full.rstrip() if full.strip() else ""


def render_pages(path: Path, target: Path, limit: int = 2, dpi: int = 80) -> list[Path]:
    """Save the first pages as PNG and return their paths."""
    paths = []
    with pypdfium2.PdfDocument(path) as pdf:
        for n in range(min(limit, len(pdf))):
            paths.append(target / f"template-{n + 1}.png")
            pdf[n].render(scale=dpi / 72).to_pil().save(paths[-1])
    return paths
