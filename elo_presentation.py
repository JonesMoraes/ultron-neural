"""Build editable widescreen PowerPoint files from an explicit slide outline."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import tempfile


def _text(value, maximum, label, *, optional=False):
    if not isinstance(value, str):
        raise ValueError(f"{label} precisa ser texto.")
    value = value.strip()
    if (not value and not optional) or len(value) > maximum:
        raise ValueError(f"{label} deve ter até {maximum} caracteres.")
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", value):
        raise ValueError(f"{label} contém caracteres inválidos.")
    if not optional and ('\n' in value or '\r' in value):
        raise ValueError(f"{label} deve ficar em uma única linha.")
    return value


def parse_outline(title: str, slides_json: str, slide_count: int):
    title = _text(title, 100, "O título da apresentação")
    if type(slide_count) is not int or not 1 <= slide_count <= 30:
        raise ValueError("Informe uma quantidade de 1 a 30 slides.")
    if not isinstance(slides_json, str) or len(slides_json) > 180_000:
        raise ValueError("O conteúdo da apresentação é inválido ou muito longo.")
    try:
        slides = json.loads(slides_json)
    except (ValueError, RecursionError):
        raise ValueError("Informe os slides como uma lista JSON válida.") from None
    if not isinstance(slides, list) or len(slides) != slide_count:
        raise ValueError(f"A lista precisa conter exatamente {slide_count} slides.")
    outline = []
    for number, slide in enumerate(slides, 1):
        if not isinstance(slide, dict):
            raise ValueError(f"O slide {number} precisa ser um objeto.")
        heading = _text(slide.get("title"), 90, f"O título do slide {number}")
        bullets = slide.get("bullets")
        if not isinstance(bullets, list) or not 1 <= len(bullets) <= 6:
            raise ValueError(f"O slide {number} precisa ter de 1 a 6 tópicos.")
        points = [_text(bullet, 140, f"Um tópico do slide {number}") for bullet in bullets]
        notes = _text(slide.get("notes", ""), 3000, f"As notas do slide {number}", optional=True)
        outline.append((heading, points, notes))
    return title, outline


def write_presentation(path: Path, title: str, outline) -> None:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.text import MSO_AUTO_SIZE, MSO_VERTICAL_ANCHOR
    from pptx.util import Inches, Pt

    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13 + 1 / 3), Inches(7.5)
    deck.core_properties.title = title
    ink = RGBColor.from_string("14283B")
    muted = RGBColor.from_string("506171")
    blue = RGBColor.from_string("1869AE")

    def text_box(slide, value, bounds, size, color, *, bold=False):
        box = slide.shapes.add_textbox(*(Inches(dimension) for dimension in bounds))
        frame = box.text_frame
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
        frame.word_wrap = True
        frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
        frame.vertical_anchor = MSO_VERTICAL_ANCHOR.MIDDLE
        paragraph = frame.paragraphs[0]
        paragraph.text = value
        paragraph.font.name = "Aptos"
        paragraph.font.size = Pt(size)
        paragraph.font.bold = bold
        paragraph.font.color.rgb = color
        return box

    for index, (heading, bullets, notes) in enumerate(outline, 1):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = RGBColor.from_string("F6F8FA")
        heading_size = 40 if len(heading) <= 42 else 34 if len(heading) <= 62 else 29
        text_box(slide, heading, (.9, .48, 11.55, 1.5), heading_size, ink, bold=True)
        spacing = min(1.05, 4.7 / len(bullets))
        for row, point in enumerate(bullets):
            top = 2.12 + row * spacing
            text_box(slide, "•", (.93, top, .27, spacing - .08), 23, blue, bold=True)
            point_size = 20 if len(bullets) >= 5 else 22
            text_box(slide, point, (1.28, top, 11.1, spacing - .08), point_size, ink)
        text_box(slide, title, (.9, 7.03, 10.65, .28), 11, muted)
        if len(outline) > 1:
            text_box(slide, f"{index}/{len(outline)}", (11.78, 7.03, .65, .28), 11, muted)
        if notes:
            slide.notes_slide.notes_text_frame.text = notes

    with tempfile.TemporaryDirectory(dir=path.parent) as temporary:
        pending = Path(temporary) / path.name
        deck.save(pending)
        if len(Presentation(pending).slides) != len(outline):
            raise OSError("O arquivo PowerPoint não passou na validação.")
        # A hard link publishes the completed file without replacing an existing destination.
        os.link(pending, path)
