"""Lectura de los PDF: su texto y, para la plantilla, una imagen de las primeras páginas."""

from pathlib import Path

import pypdfium2


def texto(ruta: Path) -> str:
    """Texto de todas las páginas. Vacío si el PDF no contiene texto, por ejemplo si está escaneado."""
    with pypdfium2.PdfDocument(ruta) as pdf:
        paginas = [pagina.get_textpage().get_text_bounded() for pagina in pdf]
    # PDFium marca con U+FFFE el guion que parte una palabra al final de una línea.
    completo = "\n\n".join(paginas).replace("\r\n", "\n").replace("￾", "-").replace("\0", "")
    return completo.rstrip() if completo.strip() else ""


def imagenes(ruta: Path, destino: Path, maximo: int = 2, ppp: int = 80) -> list[Path]:
    """Guarda como PNG las primeras páginas y devuelve sus rutas."""
    rutas = []
    with pypdfium2.PdfDocument(ruta) as pdf:
        for n in range(min(maximo, len(pdf))):
            rutas.append(destino / f"plantilla-{n + 1}.png")
            pdf[n].render(scale=ppp / 72).to_pil().save(rutas[-1])
    return rutas
