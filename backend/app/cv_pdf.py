"""Maqueta en PDF un CV generado. Texto real, legible por los filtros automáticos.

Por defecto, en una columna. Con una plantilla, sigue el `Diseno` deducido de ella.
"""

from html import escape
from pathlib import Path

from weasyprint import HTML

from .models import CvGenerado, Diseno

TITULOS = {
    "es": {
        "contacto": "Contacto",
        "resumen": "Perfil",
        "experiencia": "Experiencia",
        "proyectos": "Proyectos",
        "habilidades": "Conocimientos",
        "educacion": "Formación",
        "certificaciones": "Certificaciones",
        "idiomas": "Idiomas",
    },
    "en": {
        "contacto": "Contact",
        "resumen": "Profile",
        "experiencia": "Experience",
        "proyectos": "Projects",
        "habilidades": "Skills",
        "educacion": "Education",
        "certificaciones": "Certifications",
        "idiomas": "Languages",
    },
}

# Se incluyen las letras: así un CV sale igual en cualquier sistema.
LETRAS = "".join(
    f"@font-face {{ font-family: '{familia}'; font-weight: {peso};"
    f" src: url('{(Path(__file__).parent / 'fuentes' / archivo).as_uri()}'); }}\n"
    for familia, peso, archivo in (
        ("Lato", "normal", "Lato-Regular.ttf"),
        ("Lato", "bold", "Lato-Bold.ttf"),
        ("Liberation Serif", "normal", "LiberationSerif-Regular.ttf"),
        ("Liberation Serif", "bold", "LiberationSerif-Bold.ttf"),
    )
)

CSS = """
@page { size: A4; margin: 17mm 18mm; }
body { font: 9.8pt/1.45 Lato, Carlito, sans-serif; color: #1d2126; margin: 0; }
h1 { font-size: 22pt; line-height: 1.15; margin: 0; }
.titular { font-size: 12pt; color: #3d5266; margin: 1mm 0 0; }
.contacto { color: #4b5158; margin: 2mm 0 0; }
.contacto span { margin-right: 4mm; white-space: nowrap; }
h2 { font-size: 11.5pt; color: #3d5266; border-bottom: 0.6pt solid #b9c2cb;
     padding-bottom: 1mm; margin: 6mm 0 2.5mm; break-after: avoid; }
h3 { font-size: 10.3pt; margin: 0; }
p { margin: 0; }
.entrada { margin-bottom: 3.2mm; }
.cabecera { display: flex; justify-content: space-between; break-after: avoid; }
.periodo { color: #4b5158; white-space: nowrap; margin-left: 5mm; }
.lugar { color: #4b5158; break-after: avoid; }
ul { margin: 1mm 0 0; padding-left: 4.5mm; }
li { margin-bottom: 0.6mm; }
"""

COLOR = "#3d5266"
FUENTES = {
    "sans": "Lato, Carlito, sans-serif",
    "serif": "'Liberation Serif', 'Times New Roman', serif",
}


def _contraste(a: str, b: str) -> float:
    """Relación de contraste WCAG entre dos colores #rrggbb."""

    def luminancia(color: str) -> float:
        canales = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canales)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    claro, oscuro = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (claro + 0.05) / (oscuro + 0.05)


def _legible(color: str, fondo: str) -> str:
    """`color` si se lee sobre `fondo`; si no, blanco o casi negro."""
    if _contraste(color, fondo) >= 4.5:
        return color
    return max("#ffffff", "#1d2126", key=lambda c: _contraste(c, fondo))


def _css_diseno(d: Diseno, hay_lateral: bool) -> str:
    """Reglas que adaptan el CSS base. Los valores ya están validados: ninguno es texto libre."""
    color = d.color_principal or COLOR
    sobre_blanco = _legible(color, "#ffffff")
    css = f"body {{ font-family: {FUENTES[d.fuente]}; }} h2, .titular {{ color: {sobre_blanco}; }}"
    if d.titulos_mayusculas:
        css += "h2 { text-transform: uppercase; letter-spacing: 0.4pt; }"
    if not d.titulos_subrayados:
        css += "h2 { border-bottom: none; padding-bottom: 0; }"
    if d.cabecera_centrada:
        css += "header { text-align: center; } .contacto span { margin: 0 2mm; }"
    if hay_lateral:
        lado, otro = ("left", "right") if d.lado_lateral == "izquierda" else ("right", "left")
        css += (
            "@page { margin: 15mm 14mm; }"
            f"aside {{ float: {lado}; width: 50mm; overflow-wrap: anywhere; }}"
            f".columna {{ margin-{lado}: 60mm; }}"
            "aside p { margin-bottom: 1mm; } aside .cabecera { display: block; }"
            "aside .periodo { margin-left: 0; white-space: normal; }"
            "aside > h2:first-child, .columna > h2:first-child { margin-top: 0; }"
            "header { margin-bottom: 6mm; }"
        )
        if fondo := d.fondo_lateral:
            texto = _legible("#1d2126", fondo)
            css += (
                # El fondo de @page parte del área de contenido: se desplaza hasta el borde de la hoja.
                f"@page {{ background: linear-gradient(to {otro}, {fondo} 69mm, #ffffff 69mm)"
                " -14mm -15mm / 210mm 297mm no-repeat; }"
                f"aside, aside .periodo, aside .lugar {{ color: {texto}; }}"
                f"aside h2 {{ color: {_legible(color, fondo)}; }}"
            )
    if fondo := d.fondo_cabecera:
        lados = "15mm -14mm 7mm; padding: 11mm 14mm" if hay_lateral else "17mm -18mm 7mm; padding: 11mm 18mm"
        css += (
            f"header {{ background: {fondo}; margin: -{lados}; }}"
            f"header, header .titular, header .contacto {{ color: {_legible('#ffffff', fondo)}; }}"
        )
    return css


def _entrada(titulo: str, lugar: str, periodo: str, puntos: list[str]) -> str:
    html = f'<div class="entrada"><div class="cabecera"><h3>{escape(titulo)}</h3>'
    html += f'<span class="periodo">{escape(periodo)}</span></div>'
    if lugar:
        html += f'<p class="lugar">{escape(lugar)}</p>'
    if puntos:
        html += f"<ul>{''.join(f'<li>{escape(p)}</li>' for p in puntos)}</ul>"
    return html + "</div>"


def crear_html(cv: CvGenerado) -> str:
    secciones = {
        "resumen": f"<p>{escape(cv.resumen)}</p>" if cv.resumen else "",
        "experiencia": "".join(
            _entrada(e.puesto, ", ".join(filter(None, (e.empresa, e.ubicacion))), e.periodo, e.logros)
            for e in cv.experiencia
        ),
        "proyectos": "".join(_entrada(p.nombre, p.descripcion, "", []) for p in cv.proyectos),
        "habilidades": "".join(
            f"<p><strong>{escape(h.categoria)}:</strong> {escape(', '.join(h.elementos))}</p>"
            for h in cv.habilidades
        ),
        "educacion": "".join(_entrada(e.titulo, e.centro, e.periodo, []) for e in cv.educacion),
        "certificaciones": "".join(f"<p>{escape(c)}</p>" for c in cv.certificaciones),
        "idiomas": f"<p>{escape(', '.join(cv.idiomas))}</p>" if cv.idiomas else "",
    }
    d = cv.diseno or Diseno()
    titulos = TITULOS[cv.idioma]
    # Las que indica el diseño, sin repetir, y después las que haya omitido: nada se pierde.
    orden = {x.clave: (x.titulo or titulos[x.clave], x.columna) for x in reversed(d.secciones)}
    orden = dict(reversed(orden.items()))
    for clave in secciones:
        orden.setdefault(clave, (titulos[clave], "principal"))

    contacto_lateral = orden.pop("contacto", ("", "principal"))
    en_lateral = contacto_lateral[1] == "lateral" and bool(cv.contacto)
    lateral = ""
    if en_lateral:
        lineas = "".join(f"<p>{escape(c)}</p>" for c in cv.contacto)
        lateral = f"<h2>{escape(contacto_lateral[0])}</h2>{lineas}"
    principal = ""
    for clave, (titulo, columna) in orden.items():
        if not secciones[clave]:
            continue
        bloque = f"<h2>{escape(titulo)}</h2>{secciones[clave]}"
        if columna == "lateral":
            lateral += bloque
        else:
            principal += bloque

    contacto = "".join(f"<span>{escape(c)}</span> " for c in cv.contacto)
    cabecera = f'<header><h1>{escape(cv.nombre)}</h1><p class="titular">{escape(cv.titular)}</p>'
    if not en_lateral:
        cabecera += f'<p class="contacto">{contacto}</p>'
    cabecera += "</header>"
    if not lateral:
        cuerpo = cabecera + principal
    elif d.fondo_lateral and not d.fondo_cabecera:
        # La banda lateral ocupa toda la altura: el nombre va a su lado, no encima.
        cuerpo = f'<aside>{lateral}</aside><div class="columna">{cabecera}{principal}</div>'
    else:
        cuerpo = f'{cabecera}<aside>{lateral}</aside><div class="columna">{principal}</div>'
    return (
        f'<!DOCTYPE html><html lang="{cv.idioma}"><head><meta charset="utf-8">'
        f"<title>CV {escape(cv.nombre)}</title>"
        f"<style>{LETRAS}{CSS}{_css_diseno(d, bool(lateral))}</style></head><body>{cuerpo}</body></html>"
    )


def crear_pdf(cv: CvGenerado) -> bytes:
    # Los metadatos se quedan con el título: el programa utilizado no aporta nada a quien lo recibe.
    return HTML(string=crear_html(cv)).write_pdf(finisher=lambda _, pdf: pdf.info.pop("Producer", None))
