"""Lay out a generated CV as a PDF. Real text, readable by automatic filters.

One column by default. With a template, it follows the `Design` deduced from it.
"""

from html import escape
from pathlib import Path

from weasyprint import HTML

from .models import Design, GeneratedCv

# Section titles are in the language of the CV, not the language of the interface.
TITLES = {
    "es": {
        "contact": "Contacto",
        "summary": "Perfil",
        "experience": "Experiencia",
        "projects": "Proyectos",
        "skills": "Conocimientos",
        "education": "Formación",
        "certifications": "Certificaciones",
        "languages": "Idiomas",
    },
    "en": {
        "contact": "Contact",
        "summary": "Profile",
        "experience": "Experience",
        "projects": "Projects",
        "skills": "Skills",
        "education": "Education",
        "certifications": "Certifications",
        "languages": "Languages",
    },
}

# The fonts ship with the app so a CV looks the same on any system.
FONT_FACES = "".join(
    f"@font-face {{ font-family: '{family}'; font-weight: {weight};"
    f" src: url('{(Path(__file__).parent / 'fonts' / file).as_uri()}'); }}\n"
    for family, weight, file in (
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
.headline { font-size: 12pt; color: #3d5266; margin: 1mm 0 0; }
.contact { color: #4b5158; margin: 2mm 0 0; }
.contact span { margin-right: 4mm; white-space: nowrap; }
h2 { font-size: 11.5pt; color: #3d5266; border-bottom: 0.6pt solid #b9c2cb;
     padding-bottom: 1mm; margin: 6mm 0 2.5mm; break-after: avoid; }
h3 { font-size: 10.3pt; margin: 0; }
p { margin: 0; }
.entry { margin-bottom: 3.2mm; }
.entry-header { display: flex; justify-content: space-between; break-after: avoid; }
.period { color: #4b5158; white-space: nowrap; margin-left: 5mm; }
.place { color: #4b5158; break-after: avoid; }
ul { margin: 1mm 0 0; padding-left: 4.5mm; }
li { margin-bottom: 0.6mm; }
"""

COLOR = "#3d5266"
FONTS = {
    "sans": "Lato, Carlito, sans-serif",
    "serif": "'Liberation Serif', 'Times New Roman', serif",
}


def _contrast(a: str, b: str) -> float:
    """WCAG contrast ratio between two #rrggbb colors."""

    def luminance(color: str) -> float:
        channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    lighter, darker = sorted((luminance(a), luminance(b)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def _readable(color: str, background: str) -> str:
    """`color` if it reads on `background`; otherwise white or near black."""
    if _contrast(color, background) >= 4.5:
        return color
    return max("#ffffff", "#1d2126", key=lambda c: _contrast(c, background))


def _design_css(d: Design, has_sidebar: bool) -> str:
    """Rules that adapt the base CSS. Values are already validated: none is free text."""
    color = d.accent_color or COLOR
    on_white = _readable(color, "#ffffff")
    css = f"body {{ font-family: {FONTS[d.font]}; }} h2, .headline {{ color: {on_white}; }}"
    if d.uppercase_headings:
        css += "h2 { text-transform: uppercase; letter-spacing: 0.4pt; }"
    if not d.underlined_headings:
        css += "h2 { border-bottom: none; padding-bottom: 0; }"
    if d.centered_header:
        css += "header { text-align: center; } .contact span { margin: 0 2mm; }"
    if has_sidebar:
        side, other = ("left", "right") if d.sidebar_side == "left" else ("right", "left")
        css += (
            "@page { margin: 15mm 14mm; }"
            f"aside {{ float: {side}; width: 50mm; overflow-wrap: anywhere; }}"
            f".column {{ margin-{side}: 60mm; }}"
            "aside p { margin-bottom: 1mm; } aside .entry-header { display: block; }"
            "aside .period { margin-left: 0; white-space: normal; }"
            "aside > h2:first-child, .column > h2:first-child { margin-top: 0; }"
            "header { margin-bottom: 6mm; }"
        )
        if background := d.sidebar_background:
            text = _readable("#1d2126", background)
            css += (
                # The @page background starts at the content area: shift it out to the sheet edge.
                f"@page {{ background: linear-gradient(to {other}, {background} 69mm, #ffffff 69mm)"
                " -14mm -15mm / 210mm 297mm no-repeat; }"
                f"aside, aside .period, aside .place {{ color: {text}; }}"
                f"aside h2 {{ color: {_readable(color, background)}; }}"
            )
    if background := d.header_background:
        sides = "15mm -14mm 7mm; padding: 11mm 14mm" if has_sidebar else "17mm -18mm 7mm; padding: 11mm 18mm"
        css += (
            f"header {{ background: {background}; margin: -{sides}; }}"
            f"header, header .headline, header .contact {{ color: {_readable('#ffffff', background)}; }}"
        )
    return css


def _entry(title: str, place: str, period: str, bullets: list[str]) -> str:
    html = f'<div class="entry"><div class="entry-header"><h3>{escape(title)}</h3>'
    html += f'<span class="period">{escape(period)}</span></div>'
    if place:
        html += f'<p class="place">{escape(place)}</p>'
    if bullets:
        html += f"<ul>{''.join(f'<li>{escape(b)}</li>' for b in bullets)}</ul>"
    return html + "</div>"


def render_html(cv: GeneratedCv) -> str:
    sections = {
        "summary": f"<p>{escape(cv.summary)}</p>" if cv.summary else "",
        "experience": "".join(
            _entry(e.title, ", ".join(filter(None, (e.company, e.location))), e.period, e.achievements)
            for e in cv.experience
        ),
        "projects": "".join(_entry(p.name, p.description, "", []) for p in cv.projects),
        "skills": "".join(
            f"<p><strong>{escape(s.category)}:</strong> {escape(', '.join(s.items))}</p>" for s in cv.skills
        ),
        "education": "".join(_entry(e.degree, e.institution, e.period, []) for e in cv.education),
        "certifications": "".join(f"<p>{escape(c)}</p>" for c in cv.certifications),
        "languages": f"<p>{escape(', '.join(cv.languages))}</p>" if cv.languages else "",
    }
    d = cv.design or Design()
    titles = TITLES[cv.language]
    # The sections the design lists, without repeats, then any it left out: nothing is lost.
    order = {x.key: (x.title or titles[x.key], x.column) for x in reversed(d.sections)}
    order = dict(reversed(order.items()))
    for key in sections:
        order.setdefault(key, (titles[key], "main"))

    sidebar_contact = order.pop("contact", ("", "main"))
    contact_in_sidebar = sidebar_contact[1] == "sidebar" and bool(cv.contact)
    sidebar = ""
    if contact_in_sidebar:
        lines = "".join(f"<p>{escape(c)}</p>" for c in cv.contact)
        sidebar = f"<h2>{escape(sidebar_contact[0])}</h2>{lines}"
    main = ""
    for key, (title, column) in order.items():
        if not sections[key]:
            continue
        block = f"<h2>{escape(title)}</h2>{sections[key]}"
        if column == "sidebar":
            sidebar += block
        else:
            main += block

    contact = "".join(f"<span>{escape(c)}</span> " for c in cv.contact)
    header = f'<header><h1>{escape(cv.name)}</h1><p class="headline">{escape(cv.headline)}</p>'
    if not contact_in_sidebar:
        header += f'<p class="contact">{contact}</p>'
    header += "</header>"
    if not sidebar:
        body = header + main
    elif d.sidebar_background and not d.header_background:
        # The sidebar band takes the full height: the name goes beside it, not above.
        body = f'<aside>{sidebar}</aside><div class="column">{header}{main}</div>'
    else:
        body = f'{header}<aside>{sidebar}</aside><div class="column">{main}</div>'
    return (
        f'<!DOCTYPE html><html lang="{cv.language}"><head><meta charset="utf-8">'
        f"<title>CV {escape(cv.name)}</title>"
        f"<style>{FONT_FACES}{CSS}{_design_css(d, bool(sidebar))}</style></head><body>{body}</body></html>"
    )


def render_pdf(cv: GeneratedCv) -> bytes:
    # Metadata keeps only the title: the producing program means nothing to the recipient.
    return HTML(string=render_html(cv)).write_pdf(finisher=lambda _, pdf: pdf.info.pop("Producer", None))
