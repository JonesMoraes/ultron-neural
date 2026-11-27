"""Operações locais com Excel e PDF para as ferramentas nativas do ULTRON."""
import json
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

import tool_policy


def _path(value, suffix):
    path = tool_policy.authorize_path(value.strip().strip('"'))
    if path.suffix.lower() != suffix:
        raise ValueError(f"O caminho precisa terminar em {suffix}.")
    return path


def _save(path, write):
    if path.exists():
        raise FileExistsError(f"Já existe um arquivo em {path}. Escolha outro nome.")
    with NamedTemporaryFile(dir=path.parent, suffix=path.suffix, delete=False) as temp:
        temporary = Path(temp.name)
    try:
        write(temporary)
        if os.name == "nt":
            temporary.rename(path)
        else:
            os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return f"Arquivo salvo em {path}"


def _add_sheet(book, name, rows, literal=False):
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    if not name.strip() or len(name) > 31 or not isinstance(rows, list) or not rows:
        raise ValueError("Informe um nome de aba de até 31 caracteres e uma lista não vazia de linhas.")
    if any(sheet.title.casefold() == name.casefold() for sheet in book):
        raise ValueError("Os nomes das abas precisam ser únicos.")
    sheet = book.create_sheet(name)
    widths = {}
    for row_number, row in enumerate(rows, 1):
        if not isinstance(row, list):
            raise ValueError("Cada linha deve ser uma lista de valores.")
        for column, value in enumerate(row, 1):
            cell = sheet.cell(row_number, column, value)
            if literal and isinstance(value, str):
                cell.data_type = "s"
            if row_number == 1:
                cell.fill = PatternFill("solid", fgColor="17365D")
                cell.font = Font(color="FFFFFF", bold=True)
                cell.alignment = Alignment(wrap_text=True)
            length = 12 if cell.data_type == "f" else len(str(value or ""))
            widths[column] = max(widths.get(column, 10), min(60, length + 3))
    for column, width in widths.items():
        sheet.column_dimensions[get_column_letter(column)].width = width
    sheet.freeze_panes = "A2"


def criar_planilha_excel(output_path: str, sheets_json: str) -> str:
    """Cria e formata um Excel .xlsx. Informe caminho de saída e JSON com cada aba e uma lista de linhas. A primeira linha vira cabeçalho. Fórmulas começam com = e usam nomes Excel em inglês, como =SUM(B2:B10)."""
    from openpyxl import Workbook

    path = _path(output_path, ".xlsx")
    sheets = json.loads(sheets_json)
    if not isinstance(sheets, dict) or not sheets:
        raise ValueError("Informe um objeto JSON com as abas e suas linhas.")
    with_book = Workbook()
    with_book.remove(with_book.active)
    for name, rows in sheets.items():
        _add_sheet(with_book, name, rows)
    return _save(path, with_book.save)


def editar_planilha_excel(input_path: str, output_path: str, changes_json: str) -> str:
    """Edita valores e fórmulas em células de um .xlsx e grava em um novo arquivo. JSON esperado: {"Gastos":{"B2":120,"B4":"=SUM(B2:B3)"}}. Use null para limpar uma célula."""
    from openpyxl import load_workbook

    source = _path(input_path, ".xlsx")
    output = _path(output_path, ".xlsx")
    changes = json.loads(changes_json)
    if not isinstance(changes, dict) or not changes:
        raise ValueError("Informe um objeto JSON com as abas e as células a editar.")
    book = load_workbook(source)
    try:
        for name, cells in changes.items():
            if name not in book.sheetnames or not isinstance(cells, dict) or not cells:
                raise ValueError(f"Aba inexistente ou sem alterações: {name}.")
            for address, value in cells.items():
                if not re.fullmatch(r"[A-Za-z]{1,3}[1-9][0-9]{0,6}", address):
                    raise ValueError(f"Endereço de célula inválido: {address}.")
                book[name][address.upper()] = value
        return _save(output, book.save)
    finally:
        book.close()


def juntar_pdfs(input_paths_json: str, output_path: str) -> str:
    """Junta PDFs na ordem de uma lista JSON de caminhos e salva em um novo .pdf."""
    from pypdf import PdfWriter

    paths = json.loads(input_paths_json)
    if not isinstance(paths, list) or len(paths) < 2 or not all(isinstance(p, str) for p in paths):
        raise ValueError("Informe uma lista JSON com pelo menos dois caminhos PDF.")
    sources = [_path(path, ".pdf") for path in paths]
    output = _path(output_path, ".pdf")
    writer = PdfWriter()
    try:
        for source in sources:
            writer.append(source)
        return _save(output, writer.write)
    finally:
        writer.close()


def separar_paginas_pdf(input_path: str, pages: str, output_path: str) -> str:
    """Extrai páginas para um novo PDF. Informe números e intervalos começando em 1, como 1,3-5,8."""
    from pypdf import PdfReader, PdfWriter

    source = _path(input_path, ".pdf")
    output = _path(output_path, ".pdf")
    writer = PdfWriter()
    try:
        with source.open("rb") as handle:
            reader = PdfReader(handle)
            for token in pages.split(","):
                match = re.fullmatch(r"([1-9][0-9]*)(?:\s*-\s*([1-9][0-9]*))?", token.strip())
                if not match:
                    raise ValueError(f"Página ou intervalo inválido: {token}.")
                start, end = int(match[1]), int(match[2] or match[1])
                if not start <= end <= len(reader.pages):
                    raise ValueError(f"Intervalo fora do PDF: {token}.")
                writer.append(reader, pages=(start - 1, end), import_outline=False)
            return _save(output, writer.write)
    finally:
        writer.close()


def extrair_tabelas_pdf_para_excel(input_path: str, output_path: str) -> str:
    """Extrai tabelas detectáveis de um PDF com texto e grava uma aba .xlsx por tabela. PDFs digitalizados precisam de OCR antes."""
    import pymupdf
    from openpyxl import Workbook

    source = _path(input_path, ".pdf")
    output = _path(output_path, ".xlsx")
    book = Workbook()
    book.remove(book.active)
    with pymupdf.open(source) as pdf:
        for page_number, page in enumerate(pdf, 1):
            for index, table in enumerate(page.find_tables().tables, 1):
                rows = table.extract()
                if rows:
                    _add_sheet(book, f"Pág {page_number} Tabela {index}", rows, literal=True)
    if not book.worksheets:
        raise ValueError("Nenhuma tabela detectável. Se o PDF for digitalizado, aplique OCR antes.")
    return _save(output, book.save)
