"""Formatação HTML e Word dos documentos do ULTRON."""

import html
from pathlib import Path
import re


def _markdown_to_document_html(text: str) -> str:
    """Converte markdown simples ou preserva blocos semânticos de HTML para documentos executivos."""
    if not text:
        return "<p></p>"

    if any(tag in text for tag in ("<div", "<section", "<article", "<p>", "<h1", "<h2", "<table")):
        return text

    lines = text.strip().split("\n")
    out = []
    in_list = False
    list_type = "ul"
    in_table = False
    in_code = False
    code_buf = []

    for line in lines:
        stripped = line.strip()

        if stripped.startswith("```"):
            if in_code:
                in_code = False
                code_content = html.escape("\n".join(code_buf))
                out.append(f"<pre><code>{code_content}</code></pre>")
                code_buf = []
            else:
                in_code = True
                code_buf = []
            continue

        if in_code:
            code_buf.append(line)
            continue

        if "|" in stripped and stripped.startswith("|") and stripped.endswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if all(set(c).issubset({"-", ":", " "}) for c in cells):
                continue
            if not in_table:
                in_table = True
                out.append("<table class=\"styled-table\"><thead><tr>")
                for c in cells:
                    out.append(f"<th>{html.escape(c)}</th>")
                out.append("</tr></thead><tbody>")
            else:
                out.append("<tr>")
                for c in cells:
                    out.append(f"<td>{html.escape(c)}</td>")
                out.append("</tr>")
            continue
        elif in_table:
            in_table = False
            out.append("</tbody></table>")

        if stripped.startswith("#### "):
            out.append(f"<h4>{html.escape(stripped[5:])}</h4>")
            continue
        elif stripped.startswith("### "):
            out.append(f"<h3>{html.escape(stripped[4:])}</h3>")
            continue
        elif stripped.startswith("## "):
            out.append(f"<h2>{html.escape(stripped[3:])}</h2>")
            continue
        elif stripped.startswith("# "):
            out.append(f"<h1>{html.escape(stripped[2:])}</h1>")
            continue

        if stripped in ("---", "***", "___"):
            out.append("<hr class=\"doc-divider\" />")
            continue

        if stripped.startswith(">"):
            quote_text = stripped.lstrip(">").strip()
            out.append(f"<blockquote>{html.escape(quote_text)}</blockquote>")
            continue

        if stripped.startswith(("- ", "* ", "• ")):
            if not in_list or list_type != "ul":
                if in_list:
                    out.append(f"</{list_type}>")
                in_list = True
                list_type = "ul"
                out.append("<ul>")
            item_text = stripped[2:].strip()
            item_text = html.escape(item_text)
            item_text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', item_text)
            item_text = re.sub(r'`(.+?)`', r'<code>\1</code>', item_text)
            out.append(f"<li>{item_text}</li>")
            continue
        elif re.match(r'^\d+\.\s', stripped):
            if not in_list or list_type != "ol":
                if in_list:
                    out.append(f"</{list_type}>")
                in_list = True
                list_type = "ol"
                out.append("<ol>")
            item_text = re.sub(r'^\d+\.\s', '', stripped).strip()
            item_text = html.escape(item_text)
            item_text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', item_text)
            item_text = re.sub(r'`(.+?)`', r'<code>\1</code>', item_text)
            out.append(f"<li>{item_text}</li>")
            continue
        else:
            if in_list:
                in_list = False
                out.append(f"</{list_type}>")

        if not stripped:
            continue

        p_text = html.escape(stripped)
        p_text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', p_text)
        p_text = re.sub(r'\*(.+?)\*', r'<em>\1</em>', p_text)
        p_text = re.sub(r'`(.+?)`', r'<code>\1</code>', p_text)
        out.append(f"<p>{p_text}</p>")

    if in_list:
        out.append(f"</{list_type}>")
    if in_table:
        out.append("</tbody></table>")

    return "\n".join(out)


def _build_professional_docx(
    docx_path: Path,
    title: str,
    content: str,
    author: str,
    recipient: str,
    location: str,
    data_formatada: str,
    theme: str = "executive",
) -> None:
    """Gera documento Word (.docx) profissional via python-docx (empacotado no instalador, sem dependências externas)."""
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls
    from docx.shared import Cm, Pt, RGBColor

    palette_map = {
        "executive": (RGBColor(15, 23, 42), RGBColor(180, 83, 9), "0F172A", "FEF3C7"),
        "modern": (RGBColor(15, 23, 42), RGBColor(2, 132, 199), "0369A1", "E0F2FE"),
        "minimalist": (RGBColor(17, 24, 39), RGBColor(55, 65, 81), "1F2937", "F3F4F6"),
        "dark": (RGBColor(15, 23, 42), RGBColor(124, 58, 237), "3B0764", "F3E8FF"),
    }
    primary_rgb, accent_rgb, tbl_hdr_hex, callout_hex = palette_map.get(
        (theme or "executive").lower().strip(),
        palette_map["executive"],
    )

    doc = Document()
    for section in doc.sections:
        section.top_margin = Cm(2.2)
        section.bottom_margin = Cm(2.0)
        section.left_margin = Cm(2.4)
        section.right_margin = Cm(2.4)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(11)
    normal_style.font.color.rgb = RGBColor(30, 41, 59)
    normal_style.paragraph_format.space_after = Pt(6)
    normal_style.paragraph_format.line_spacing = 1.22

    # Cabeçalho institucional
    eyebrow = doc.add_paragraph()
    eyebrow.paragraph_format.space_after = Pt(2)
    run_eye = eyebrow.add_run(f"DOCUMENTO OFICIAL  •  {author.upper()}")
    run_eye.bold = True
    run_eye.font.size = Pt(8.5)
    run_eye.font.color.rgb = accent_rgb

    h_title = doc.add_paragraph()
    h_title.paragraph_format.space_before = Pt(0)
    h_title.paragraph_format.space_after = Pt(4)
    r_title = h_title.add_run(title)
    r_title.bold = True
    r_title.font.size = Pt(22)
    r_title.font.color.rgb = primary_rgb

    meta_p = doc.add_paragraph()
    meta_p.paragraph_format.space_after = Pt(10)
    r_meta = meta_p.add_run(f"Preparado para: {recipient}   |   {data_formatada}   |   {location}")
    r_meta.font.size = Pt(9.5)
    r_meta.font.color.rgb = RGBColor(100, 116, 139)

    # Linha divisória elegante sob o cabeçalho
    pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="12" w:space="6" w:color="{tbl_hdr_hex}"/></w:pBdr>')
    meta_p._p.get_or_add_pPr().append(pBdr)

    def _add_inline_runs(paragraph, raw_text: str, base_color=None) -> None:
        # Suporta **negrito**, *itálico* e `código`
        tokens = re.split(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)", raw_text)
        for tok in tokens:
            if not tok:
                continue
            if tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
                r = paragraph.add_run(tok[2:-2])
                r.bold = True
            elif tok.startswith("`") and tok.endswith("`") and len(tok) > 2:
                r = paragraph.add_run(tok[1:-1])
                r.font.name = "Consolas"
                r.font.size = Pt(10)
            elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
                r = paragraph.add_run(tok[1:-1])
                r.italic = True
            else:
                r = paragraph.add_run(tok)
            if base_color is not None:
                r.font.color.rgb = base_color

    def _shade_cell(cell, hex_color: str) -> None:
        shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
        cell._tc.get_or_add_tcPr().append(shd)

    def _flush_table(rows_raw: list[list[str]]) -> None:
        if not rows_raw:
            return
        num_cols = max(len(r) for r in rows_raw)
        tbl = doc.add_table(rows=len(rows_raw), cols=num_cols)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.style = "Table Grid"
        for r_idx, row_vals in enumerate(rows_raw):
            row_cells = tbl.rows[r_idx].cells
            for c_idx in range(num_cols):
                val = row_vals[c_idx].strip() if c_idx < len(row_vals) else ""
                cell = row_cells[c_idx]
                p = cell.paragraphs[0]
                p.paragraph_format.space_before = Pt(3)
                p.paragraph_format.space_after = Pt(3)
                if r_idx == 0:
                    _shade_cell(cell, tbl_hdr_hex)
                    r = p.add_run(re.sub(r"\*\*|\*|`|__", "", val))
                    r.bold = True
                    r.font.size = Pt(10)
                    r.font.color.rgb = RGBColor(255, 255, 255)
                else:
                    if r_idx % 2 == 0:
                        _shade_cell(cell, "F8FAFC")
                    _add_inline_runs(p, val)
                    for run in p.runs:
                        run.font.size = Pt(10)
        spacer = doc.add_paragraph()
        spacer.paragraph_format.space_after = Pt(4)

    # Normaliza caso o modelo tenha enviado HTML em vez de Markdown
    text_src = content.strip()
    if re.search(r"<(h[1-3]|p|ul|ol|li|table|tr|div|br)\b", text_src, re.IGNORECASE):
        text_src = re.sub(r"<br\s*/?>", "\n", text_src, flags=re.IGNORECASE)
        text_src = re.sub(r"</?(h1)[^>]*>", lambda m: "\n# " if not m.group(0).startswith("</") else "\n", text_src, flags=re.IGNORECASE)
        text_src = re.sub(r"</?(h2)[^>]*>", lambda m: "\n## " if not m.group(0).startswith("</") else "\n", text_src, flags=re.IGNORECASE)
        text_src = re.sub(r"</?(h3)[^>]*>", lambda m: "\n### " if not m.group(0).startswith("</") else "\n", text_src, flags=re.IGNORECASE)
        text_src = re.sub(r"<li[^>]*>", "\n- ", text_src, flags=re.IGNORECASE)
        text_src = re.sub(r"</(p|div|li|tr)>", "\n", text_src, flags=re.IGNORECASE)
        text_src = html.unescape(re.sub(r"<[^>]+>", "", text_src))

    lines = text_src.splitlines()
    table_buf: list[list[str]] = []

    for raw_line in lines:
        line = raw_line.strip()
        # Detecção de tabela Markdown (| col1 | col2 |)
        if line.startswith("|") and line.endswith("|") and line.count("|") >= 2:
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(re.match(r"^:?-{2,}:?$", c.replace(" ", "")) for c in cells if c):
                continue
            table_buf.append(cells)
            continue
        elif table_buf:
            _flush_table(table_buf)
            table_buf = []

        if not line:
            continue
        if re.match(r"^[-_*]{3,}$", line):
            hr = doc.add_paragraph()
            hr.paragraph_format.space_before = Pt(4)
            hr.paragraph_format.space_after = Pt(6)
            hr._p.get_or_add_pPr().append(
                parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="4" w:color="CBD5E1"/></w:pBdr>')
            )
            continue
        if line.startswith("### "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(10)
            p.paragraph_format.space_after = Pt(3)
            r = p.add_run(re.sub(r"\*\*|\*", "", line[4:].strip()))
            r.bold = True
            r.font.size = Pt(12.5)
            r.font.color.rgb = primary_rgb
        elif line.startswith("## "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(14)
            p.paragraph_format.space_after = Pt(4)
            r = p.add_run(re.sub(r"\*\*|\*", "", line[3:].strip()))
            r.bold = True
            r.font.size = Pt(14.5)
            r.font.color.rgb = accent_rgb
        elif line.startswith("# "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(16)
            p.paragraph_format.space_after = Pt(5)
            r = p.add_run(re.sub(r"\*\*|\*", "", line[2:].strip()))
            r.bold = True
            r.font.size = Pt(16.5)
            r.font.color.rgb = primary_rgb
            p._p.get_or_add_pPr().append(
                parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="3" w:color="E2E8F0"/></w:pBdr>')
            )
        elif line.startswith("> "):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.7)
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(6)
            p._p.get_or_add_pPr().append(
                parse_xml(f'<w:shd {nsdecls("w")} w:fill="{callout_hex}"/>')
            )
            p._p.get_or_add_pPr().append(
                parse_xml(f'<w:pBdr {nsdecls("w")}><w:left w:val="single" w:sz="18" w:space="8" w:color="{tbl_hdr_hex}"/></w:pBdr>')
            )
            _add_inline_runs(p, line[2:].strip(), base_color=primary_rgb)
        elif re.match(r"^[-*•]\s+", line):
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(3)
            _add_inline_runs(p, re.sub(r"^[-*•]\s+", "", line))
        elif re.match(r"^\d+[.)]\s+", line):
            p = doc.add_paragraph(style="List Number")
            p.paragraph_format.space_after = Pt(3)
            _add_inline_runs(p, re.sub(r"^\d+[.)]\s+", "", line))
        else:
            p = doc.add_paragraph()
            _add_inline_runs(p, line)

    if table_buf:
        _flush_table(table_buf)

    # Rodapé institucional em todas as páginas
    footer = doc.sections[0].footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    rf = fp.add_run(f"Gerado localmente por {author}  •  {recipient}  •  {location}")
    rf.font.size = Pt(8.5)
    rf.font.color.rgb = RGBColor(148, 163, 184)

    doc.save(str(docx_path))
