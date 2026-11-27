"""Extrator offline e seguro para arquivos Word (.docx), Excel (.xlsx/.xlsm) e Rich Text (.rtf)."""

from __future__ import annotations

import codecs
import datetime
import io
import re
import zipfile
from pathlib import Path
from typing import Iterable

WORD_MIME_TYPES = {
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-word.document.macroenabled.12",
}
EXCEL_MIME_TYPES = {
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-excel.sheet.macroenabled.12",
}
RTF_MIME_TYPES = {
    "application/rtf",
    "text/rtf",
    "application/x-rtf",
}
LEGACY_WORD_MIME_TYPES = {"application/msword"}
LEGACY_EXCEL_MIME_TYPES = {"application/vnd.ms-excel"}

WORD_EXTENSIONS = {".docx"}
EXCEL_EXTENSIONS = {".xlsx", ".xlsm"}
RTF_EXTENSIONS = {".rtf"}
LEGACY_OFFICE_EXTENSIONS = {".doc", ".xls"}

_RTF_IGNORED_DESTINATIONS = frozenset({
    "fonttbl", "colortbl", "stylesheet", "info", "pict", "object", "datafield",
    "fldinst", "header", "footer", "headerl", "headerr", "headerf",
    "footerl", "footerr", "footerf", "footnote", "latentstyles", "datastore",
    "themedata", "colorschememapping", "xmlnstbl", "mmathpr", "listtable",
    "listoverridetable", "rsidtbl", "pgdsctbl", "revtbl", "generator",
    "operator", "author", "company", "title", "subject", "keywords",
    "doccomm", "userprops", "xe", "tc", "rxe", "bkmkstart", "bkmkend",
    "nonshppict", "objdata", "objclass", "objname", "panose", "falt",
})

_RTF_SPECIAL_WORDS = {
    "par": "\n",
    "line": "\n",
    "tab": "\t",
    "row": "\n",
    "cell": " | ",
    "emdash": "\u2014",
    "endash": "\u2013",
    "emspace": " ",
    "enspace": " ",
    "qmspace": " ",
    "lquote": "\u2018",
    "rquote": "\u2019",
    "ldblquote": "\u201c",
    "rdblquote": "\u201d",
    "bullet": "\u2022",
}

DEFAULT_MAX_CHARS = 80000


def _rtf_codepage_to_encoding(codepage: int) -> str:
    if codepage == 65001:
        return "utf-8"
    candidate = f"cp{codepage}"
    try:
        codecs.lookup(candidate)
        return candidate
    except LookupError:
        return "cp1252"


def extract_rtf_text(raw_bytes: bytes, filename: str = "documento.rtf", max_chars: int = DEFAULT_MAX_CHARS) -> str:
    """Extrai texto estruturado e legível de um arquivo Rich Text Format (.rtf) usando apenas stdlib."""
    if not raw_bytes:
        return f"[Aviso: O arquivo RTF '{filename}' está vazio (0 bytes).]"

    stripped = raw_bytes.lstrip(b"\xef\xbb\xbf \t\r\n")
    if not stripped.startswith(b"{\\rtf"):
        return (
            f"[Aviso: Não foi possível ler o arquivo RTF '{filename}'. "
            "Verifique se ele é um documento .rtf válido e não está corrompido.]"
        )

    raw_text = stripped.decode("latin-1", errors="ignore")
    n = len(raw_text)
    i = 0

    # Pilha por grupo: [uc_skip, encoding, skip_group]
    stack: list[list] = [[1, "cp1252", False]]
    out: list[str] = []
    hex_buf = bytearray()
    skip_fallback = 0
    ignorable = False

    def flush_hex() -> None:
        nonlocal hex_buf
        if hex_buf:
            if not stack[-1][2]:
                out.append(hex_buf.decode(stack[-1][1], errors="replace"))
            hex_buf.clear()

    def emit(ch: str) -> None:
        flush_hex()
        if not stack[-1][2]:
            out.append(ch)

    while i < n:
        ch = raw_text[i]
        if ch == "{":
            flush_hex()
            skip_fallback = 0
            ignorable = False
            top = stack[-1]
            stack.append([top[0], top[1], top[2]])
            i += 1
        elif ch == "}":
            flush_hex()
            skip_fallback = 0
            ignorable = False
            if len(stack) > 1:
                stack.pop()
            i += 1
        elif ch == "\\":
            i += 1
            if i >= n:
                break
            nxt = raw_text[i]
            if nxt == "'":
                hex_part = raw_text[i + 1:i + 3]
                if len(hex_part) == 2:
                    try:
                        byte_val = int(hex_part, 16)
                        if skip_fallback > 0:
                            skip_fallback -= 1
                        elif not stack[-1][2]:
                            hex_buf.append(byte_val)
                        i += 3
                        continue
                    except ValueError:
                        pass
                flush_hex()
                i += 1
                continue

            flush_hex()
            if nxt in ("\\", "{", "}"):
                if skip_fallback > 0:
                    skip_fallback -= 1
                else:
                    emit(nxt)
                i += 1
            elif nxt == "*":
                ignorable = True
                i += 1
            elif nxt == "~":
                if skip_fallback > 0:
                    skip_fallback -= 1
                else:
                    emit(" ")
                i += 1
            elif nxt == "_":
                if skip_fallback > 0:
                    skip_fallback -= 1
                else:
                    emit("-")
                i += 1
            elif nxt == "-":
                if skip_fallback > 0:
                    skip_fallback -= 1
                i += 1
            elif nxt in ("\r", "\n"):
                skip_fallback = 0
                if nxt == "\r" and i + 1 < n and raw_text[i + 1] == "\n":
                    i += 1
                emit("\n")
                i += 1
            elif nxt.isalpha():
                w_start = i
                while i < n and raw_text[i].isalpha():
                    i += 1
                word = raw_text[w_start:i]
                param = None
                if i < n and (raw_text[i].isdigit() or (raw_text[i] == "-" and i + 1 < n and raw_text[i + 1].isdigit())):
                    p_start = i
                    if raw_text[i] == "-":
                        i += 1
                    while i < n and raw_text[i].isdigit():
                        i += 1
                    try:
                        param = int(raw_text[p_start:i])
                    except ValueError:
                        param = None
                # Delimitador de espaço único após control word
                if i < n and raw_text[i] == " ":
                    i += 1

                word_lower = word.lower()
                if ignorable:
                    stack[-1][2] = True
                    ignorable = False
                elif word_lower in _RTF_IGNORED_DESTINATIONS:
                    stack[-1][2] = True

                if word_lower == "bin" and param is not None and param > 0:
                    i = min(n, i + param)
                    skip_fallback = 0
                elif word_lower == "ansicpg" and param is not None:
                    enc = _rtf_codepage_to_encoding(param)
                    stack[-1][1] = enc
                    stack[0][1] = enc
                elif word_lower == "mac":
                    stack[-1][1] = "mac_roman"
                    stack[0][1] = "mac_roman"
                elif word_lower == "pc":
                    stack[-1][1] = "cp437"
                    stack[0][1] = "cp437"
                elif word_lower == "pca":
                    stack[-1][1] = "cp850"
                    stack[0][1] = "cp850"
                elif word_lower == "uc" and param is not None and param >= 0:
                    stack[-1][0] = param
                elif word_lower == "u" and param is not None:
                    codepoint = param + 65536 if -32768 <= param < 0 else param
                    if 0 <= codepoint <= 0x10FFFF and not (0xD800 <= codepoint <= 0xDFFF):
                        emit(chr(codepoint))
                    skip_fallback = max(0, stack[-1][0])
                elif word_lower in _RTF_SPECIAL_WORDS:
                    skip_fallback = 0
                    emit(_RTF_SPECIAL_WORDS[word_lower])
                else:
                    skip_fallback = 0
            else:
                ignorable = False
                i += 1
        elif ch in ("\r", "\n"):
            i += 1
        else:
            ignorable = False
            if skip_fallback > 0:
                skip_fallback -= 1
                i += 1
                continue
            emit(ch)
            i += 1

    flush_hex()
    raw_extracted = "".join(out)
    cleaned_lines = [line.rstrip() for line in raw_extracted.splitlines()]
    normalized = "\n".join(cleaned_lines)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()

    if not normalized:
        return f"[Documento RTF '{filename}' não contém texto extraível.]"

    if len(normalized) > max_chars:
        return (
            normalized[:max_chars].rstrip()
            + f"\n\n[Aviso: Documento RTF '{filename}' truncado em {max_chars} caracteres de conteúdo textual extraído.]"
        )
    return normalized


def _sanitize_cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Verdadeiro" if value else "Falso"
    if isinstance(value, datetime.datetime):
        if value.hour == 0 and value.minute == 0 and value.second == 0:
            return value.date().isoformat()
        return value.isoformat(sep=" ", timespec="seconds")
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, datetime.time):
        return value.isoformat(timespec="seconds")
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return str(round(value, 10)).rstrip("0").rstrip(".") if "e" not in str(value).lower() else str(value)
    text = str(value).replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    text = text.replace("|", "\\|").strip()
    return text


def _heading_prefix(style_name: str | None) -> str:
    if not style_name:
        return ""
    lower = style_name.strip().lower()
    if lower in ("title", "título", "titulo"):
        return "# "
    for level in range(1, 7):
        if lower == f"heading {level}" or lower == f"título {level}" or lower == f"titulo {level}":
            return ("#" * level) + " "
    return ""


def _format_markdown_table(rows: list[list[str]]) -> list[str]:
    if not rows:
        return []
    width = max(len(r) for r in rows)
    if width == 0:
        return []
    padded = [r + [""] * (width - len(r)) for r in rows]
    lines: list[str] = []
    lines.append("| " + " | ".join(padded[0]) + " |")
    lines.append("| " + " | ".join(["---"] * width) + " |")
    for row in padded[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return lines


def _extract_docx_table_rows(table) -> list[list[str]]:
    rows: list[list[str]] = []
    for row in table.rows:
        cells = [_sanitize_cell(cell.text) for cell in row.cells]
        if any(cells):
            rows.append(cells)
    return rows


def extract_word_text(raw_bytes: bytes, filename: str = "documento.docx", max_chars: int = DEFAULT_MAX_CHARS) -> str:
    """Extrai texto estruturado (títulos, parágrafos, tabelas, cabeçalhos) de um arquivo .docx."""
    if not raw_bytes:
        return f"[Aviso: O arquivo Word '{filename}' está vazio (0 bytes).]"

    try:
        from docx import Document
        from docx.oxml.table import CT_Tbl
        from docx.oxml.text.paragraph import CT_P
        from docx.table import Table
        from docx.text.paragraph import Paragraph

        doc = Document(io.BytesIO(raw_bytes))
    except Exception:
        return (
            f"[Aviso: Não foi possível ler o documento Word '{filename}'. "
            "Verifique se o arquivo não está corrompido, protegido por senha ou salvo no formato antigo .doc.]"
        )

    chunks: list[str] = []
    seen_headers_footers: set[str] = set()

    for section in doc.sections:
        for hf in (section.header, section.footer):
            if hf is None:
                continue
            for p in hf.paragraphs:
                txt = " ".join(p.text.split()).strip()
                if txt and txt not in seen_headers_footers:
                    seen_headers_footers.add(txt)

    if seen_headers_footers:
        chunks.append("Cabeçalho/Rodapé: " + " | ".join(sorted(seen_headers_footers)))

    total_len = sum(len(c) + 2 for c in chunks)
    truncated = False

    body = doc.element.body
    for child in body.iterchildren():
        block_text = ""
        if isinstance(child, CT_P):
            para = Paragraph(child, doc)
            text = para.text.strip()
            if text:
                prefix = _heading_prefix(para.style.name if para.style else None)
                block_text = f"{prefix}{text}"
        elif isinstance(child, CT_Tbl):
            tbl = Table(child, doc)
            tbl_rows = _extract_docx_table_rows(tbl)
            if tbl_rows:
                block_text = "\n".join(_format_markdown_table(tbl_rows))

        if not block_text:
            continue

        added_len = len(block_text) + 2
        if total_len + added_len > max_chars:
            remaining = max(0, max_chars - total_len)
            if remaining > 40:
                chunks.append(block_text[:remaining])
            truncated = True
            break

        chunks.append(block_text)
        total_len += added_len

    if not chunks:
        return (
            f"[Documento Word '{filename}' não contém texto ou tabelas extraíveis "
            "(pode estar vazio ou conter apenas imagens).]"
        )

    result = "\n\n".join(chunks)
    if truncated:
        result += (
            f"\n\n[Aviso: Documento Word '{filename}' truncado em {max_chars} caracteres "
            "de conteúdo textual extraído.]"
        )
    return result


def _workbook_has_formula_tags(raw_bytes: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
            for name in zf.namelist():
                if name.startswith("xl/worksheets/") and name.endswith(".xml"):
                    data = zf.read(name)
                    if b"<f>" in data or b"<f " in data:
                        return True
    except Exception:
        return False
    return False


def _trim_trailing_none(row: Iterable[object]) -> list[object]:
    values = list(row)
    while values and values[-1] is None:
        values.pop()
    return values


def extract_excel_text(raw_bytes: bytes, filename: str = "planilha.xlsx", max_chars: int = DEFAULT_MAX_CHARS) -> str:
    """Extrai todas as abas e células de uma planilha .xlsx/.xlsm em Markdown estruturado."""
    if not raw_bytes:
        return f"[Aviso: A planilha Excel '{filename}' está vazia (0 bytes).]"

    has_formulas = _workbook_has_formula_tags(raw_bytes)
    wb_val = None
    wb_formula = None

    try:
        import openpyxl

        wb_val = openpyxl.load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
        if has_formulas:
            wb_formula = openpyxl.load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=False)
    except Exception:
        if wb_val is not None:
            try:
                wb_val.close()
            except Exception:
                pass
        if wb_formula is not None:
            try:
                wb_formula.close()
            except Exception:
                pass
        return (
            f"[Aviso: Não foi possível ler a planilha Excel '{filename}'. "
            "Verifique se o arquivo não está corrompido, protegido por senha ou salvo no formato antigo .xls.]"
        )

    try:
        sheetnames = list(wb_val.sheetnames)
        if not sheetnames:
            return f"[Planilha Excel '{filename}' não possui abas visíveis.]"

        lines: list[str] = []
        total_len = 0
        truncated = False
        omitted_sheets: list[str] = []
        truncated_in_sheet = ""
        omitted_rows_in_sheet = 0

        for idx, sheet_name in enumerate(sheetnames):
            header = f"## Aba: {sheet_name}"
            if total_len + len(header) + 4 > max_chars:
                omitted_sheets = sheetnames[idx:]
                truncated = True
                break

            ws_val = wb_val[sheet_name]
            ws_form = wb_formula[sheet_name] if wb_formula and sheet_name in wb_formula.sheetnames else None

            sheet_rows: list[list[str]] = []
            max_cols = 0

            val_iter = ws_val.iter_rows(values_only=True)
            if ws_form is not None:
                form_iter = ws_form.iter_rows(values_only=True)
                from itertools import zip_longest

                paired_iter = zip_longest(val_iter, form_iter, fillvalue=())
            else:
                paired_iter = ((r, ()) for r in val_iter)

            for raw_val_row, raw_form_row in paired_iter:
                merged_vals: list[object] = []
                row_len = max(len(raw_val_row), len(raw_form_row))
                for col_i in range(row_len):
                    val_cell = raw_val_row[col_i] if col_i < len(raw_val_row) else None
                    if val_cell is None and col_i < len(raw_form_row):
                        form_cell = raw_form_row[col_i]
                        if isinstance(form_cell, str) and form_cell.startswith("="):
                            val_cell = form_cell
                    merged_vals.append(val_cell)

                trimmed = _trim_trailing_none(merged_vals)
                sanitized = [_sanitize_cell(v) for v in trimmed]
                if not any(sanitized):
                    continue
                max_cols = max(max_cols, len(sanitized))
                sheet_rows.append(sanitized)

            lines.append(header)
            total_len += len(header) + 1

            if not sheet_rows:
                empty_note = "(aba sem dados preenchidos)"
                lines.append(empty_note)
                lines.append("")
                total_len += len(empty_note) + 2
                continue

            padded_rows = [r + [""] * (max_cols - len(r)) for r in sheet_rows]
            md_lines: list[str] = [
                "| " + " | ".join(padded_rows[0]) + " |",
                "| " + " | ".join(["---"] * max_cols) + " |",
            ]
            for row in padded_rows[1:]:
                md_lines.append("| " + " | ".join(row) + " |")

            for line_idx, md_line in enumerate(md_lines):
                if total_len + len(md_line) + 2 > max_chars:
                    truncated = True
                    truncated_in_sheet = sheet_name
                    omitted_rows_in_sheet = max(0, len(md_lines) - line_idx)
                    omitted_sheets = sheetnames[idx + 1 :]
                    break
                lines.append(md_line)
                total_len += len(md_line) + 1

            lines.append("")
            total_len += 1

            if truncated:
                break

        result = "\n".join(lines).strip()
        if truncated:
            details: list[str] = []
            if truncated_in_sheet:
                details.append(
                    f"{omitted_rows_in_sheet} linha(s) restante(s) omitida(s) na aba '{truncated_in_sheet}'"
                )
            if omitted_sheets:
                details.append("abas omitidas: " + ", ".join(omitted_sheets))
            detail_str = "; ".join(details) if details else "parte do conteúdo foi omitida"
            result += (
                f"\n\n[Aviso: Planilha Excel '{filename}' truncada no limite de {max_chars} caracteres "
                f"({detail_str}).]"
            )
        return result
    finally:
        try:
            wb_val.close()
        except Exception:
            pass
        if wb_formula is not None:
            try:
                wb_formula.close()
            except Exception:
                pass


def is_office_extension_supported(filename: str, mime: str = "") -> bool:
    ext = Path(filename).suffix.lower()
    clean_mime = (mime or "").lower()
    return (
        ext in WORD_EXTENSIONS
        or ext in EXCEL_EXTENSIONS
        or ext in RTF_EXTENSIONS
        or ext in LEGACY_OFFICE_EXTENSIONS
        or clean_mime in WORD_MIME_TYPES
        or clean_mime in EXCEL_MIME_TYPES
        or clean_mime in RTF_MIME_TYPES
        or clean_mime in LEGACY_WORD_MIME_TYPES
        or clean_mime in LEGACY_EXCEL_MIME_TYPES
    )


def extract_office_attachment(
    raw_bytes: bytes,
    filename: str,
    mime: str = "",
    max_chars: int = DEFAULT_MAX_CHARS,
) -> tuple[bool, str]:
    """Detecta e extrai texto de anexos Office (Word/Excel/RTF).

    Retorna (True, texto_ou_orientacao) se for arquivo Word/Excel/RTF conhecido,
    ou (False, "") para outros formatos.
    """
    ext = Path(filename).suffix.lower()
    clean_mime = (mime or "").lower()

    if ext in WORD_EXTENSIONS or clean_mime in WORD_MIME_TYPES:
        return True, extract_word_text(raw_bytes, filename=filename, max_chars=max_chars)

    if ext in EXCEL_EXTENSIONS or clean_mime in EXCEL_MIME_TYPES:
        return True, extract_excel_text(raw_bytes, filename=filename, max_chars=max_chars)

    if ext in RTF_EXTENSIONS or clean_mime in RTF_MIME_TYPES:
        return True, extract_rtf_text(raw_bytes, filename=filename, max_chars=max_chars)

    if (
        ext in LEGACY_OFFICE_EXTENSIONS
        or clean_mime in LEGACY_WORD_MIME_TYPES
        or clean_mime in LEGACY_EXCEL_MIME_TYPES
    ):
        suggested = ".docx" if ext == ".doc" or clean_mime in LEGACY_WORD_MIME_TYPES else ".xlsx"
        return True, (
            f"[Aviso: O arquivo '{filename}' está no formato legado do Office 97–2003 ({ext or clean_mime}), "
            f"que não é suportado diretamente para leitura binária. Peça ao usuário para salvar/exportar "
            f"como {suggested} ou .pdf e enviar novamente.]"
        )

    return False, ""
