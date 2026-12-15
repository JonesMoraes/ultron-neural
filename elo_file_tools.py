"""Operações de arquivo com resolução de caminhos e eventos fornecidos pelo ULTRON."""

import io
import os
from pathlib import Path
import shutil
from typing import Callable


ResolvePath = Callable[[str], Path]


def _paths_refer_to_same_entry(a: Path, b: Path) -> bool:
    """Verifica com segurança (inclusive em sistema de arquivos case-insensitive do Windows) se dois caminhos apontam para o mesmo item."""
    try:
        if a.exists() and b.exists():
            return os.path.samefile(a, b)
    except Exception:
        pass
    try:
        return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))
    except Exception:
        return False


def _is_same_or_descendant(candidate: Path, ancestor: Path) -> bool:
    """Retorna True se candidate for igual a ancestor ou estiver dentro de ancestor."""
    try:
        cand_norm = Path(os.path.normcase(str(candidate.resolve())))
        anc_norm = Path(os.path.normcase(str(ancestor.resolve())))
        return cand_norm == anc_norm or cand_norm.is_relative_to(anc_norm)
    except Exception:
        return False


def _extract_pdf_lines(pdf_path: Path) -> tuple[list[str], int, str]:
    """Extrai texto estruturado de PDF com PyMuPDF (fitz) ou pypdf."""
    raw_pdf = pdf_path.read_bytes()
    text_chunks: list[str] = []
    total_pages = 0
    engine_used = "pymupdf"

    try:
        try:
            import pymupdf as _fitz
        except ImportError:
            import fitz as _fitz  # type: ignore

        doc = _fitz.open(stream=raw_pdf, filetype="pdf")
        try:
            total_pages = len(doc)
            for idx, page in enumerate(doc):
                txt = (page.get_text("text") or "").strip()
                if txt:
                    text_chunks.append(f"--- [Página {idx + 1} de {total_pages}] ---")
                    text_chunks.extend(txt.splitlines())
                    text_chunks.append("")
        finally:
            doc.close()
    except Exception:
        text_chunks = []

    if not text_chunks:
        try:
            import pypdf

            reader = pypdf.PdfReader(io.BytesIO(raw_pdf))
            total_pages = len(reader.pages)
            engine_used = "pypdf"
            for idx, page in enumerate(reader.pages):
                txt = (page.extract_text() or "").strip()
                if txt:
                    text_chunks.append(f"--- [Página {idx + 1} de {total_pages}] ---")
                    text_chunks.extend(txt.splitlines())
                    text_chunks.append("")
        except Exception:
            pass

    return text_chunks, total_pages, engine_used


def create_folder(
    folder_path: str, *,
    resolve_path: ResolvePath, emit_effect: Callable, on_hud: Callable | None,
) -> str:
    try:
        path = resolve_path(folder_path)
    except PermissionError as exc:
        emit_effect("action.failed", "create_folder", folder_path, is_folder=True)
        return f"Erro: {exc}"
    try:
        if path.exists():
            if path.is_dir():
                return f"A pasta '{path}' já existe."
            emit_effect("action.failed", "create_folder", path.name, is_folder=True)
            return f"Erro: '{path}' já existe como um arquivo, não como diretório."

        path.mkdir(parents=True, exist_ok=True)
        emit_effect("action.succeeded", "create_folder", path.name, is_folder=True)

        if on_hud:
            try:
                on_hud("create_folder", {
                    "foldername": path.name,
                    "path": str(path),
                })
            except Exception:
                pass

        return f"Sucesso: Pasta criada em '{path}'."
    except Exception as exc:
        emit_effect("action.failed", "create_folder", folder_path, is_folder=True)
        return f"Erro ao criar pasta '{folder_path}': {exc}"


def move_or_rename(
    source_path: str, destination_path: str, overwrite: bool = True, *,
    resolve_path: ResolvePath, emit_effect: Callable, is_protected: Callable[[Path], bool],
) -> str:
    try:
        src = resolve_path(source_path)
        dst = resolve_path(destination_path)
    except PermissionError as exc:
        emit_effect("action.failed", "move", source_path)
        return f"Erro: {exc}"

    if not src.exists():
        emit_effect("action.failed", "move", src.name)
        return f"Erro: Origem não encontrada: '{src}'"

    if is_protected(src):
        emit_effect("action.failed", "move", src.name, is_folder=True)
        return f"Erro de segurança: não é permitido mover ou renomear a pasta base do sistema '{src}'."

    if _paths_refer_to_same_entry(src, dst):
        if src.name == dst.name:
            return f"Aviso: Origem e destino apontam para o mesmo item '{src}'. Nenhuma alteração foi feita."
        target = dst
    else:
        target = dst / src.name if dst.exists() and dst.is_dir() else dst
    if src.is_dir() and _is_same_or_descendant(target, src):
        emit_effect("action.failed", "move", src.name, is_folder=True)
        return f"Erro: Não é possível mover a pasta '{src.name}' para dentro dela mesma."
    if target.exists() and _paths_refer_to_same_entry(src, target):
        return f"Aviso: '{src.name}' já está no destino. Nenhuma alteração foi feita."
    if target.exists() and is_protected(target):
        emit_effect("action.failed", "move", target.name, is_folder=target.is_dir())
        return f"Erro de segurança: não é permitido substituir o item protegido '{target}'."
    if target.exists() and not overwrite:
        emit_effect("action.failed", "move", target.name, is_folder=src.is_dir())
        return f"Erro: O destino '{target}' já existe."
    try:
        import elo_file_guard
        plan = elo_file_guard.queue_file_operations([{
            'action': 'move', 'source': str(src), 'destination': str(target), 'overwrite': overwrite is True,
        }], title='Mover ou renomear arquivo', summary=f'{src.name} → {target}')
        if not plan.get('ok'):
            return f"Erro ao preparar a movimentação: {plan.get('error', 'operação inválida')}"
        effect_action = 'rename' if src.parent == target.parent else 'move'
        emit_effect('action.started', effect_action, target.name, is_folder=src.is_dir(),
            old_name=src.name if effect_action == 'rename' else '')
        return f"A movimentação de '{src.name}' está aguardando sua confirmação no cartão de arquivos."
    except Exception as exc:
        emit_effect("action.failed", "move", target.name, is_folder=src.is_dir())
        return f"Erro ao preparar a movimentação: {exc}"


def copy_file_or_folder(
    source_path: str, destination_path: str, *,
    resolve_path: ResolvePath, emit_effect: Callable,
) -> str:
    try:
        src = resolve_path(source_path)
        dst = resolve_path(destination_path)
    except PermissionError as exc:
        emit_effect("action.failed", "copy", source_path)
        return f"Erro: {exc}"

    if not src.exists():
        emit_effect("action.failed", "copy", src.name)
        return f"Erro: Origem não encontrada: '{src}'"

    try:
        src_is_dir = src.is_dir()
        if dst.exists() and _paths_refer_to_same_entry(src, dst):
            emit_effect("action.failed", "copy", src.name, is_folder=src_is_dir)
            return f"Erro: Origem e destino apontam para o mesmo item '{src}'. Informe um nome ou pasta diferente para copiar."

        if src_is_dir:
            if _is_same_or_descendant(dst, src):
                emit_effect("action.failed", "copy", src.name, is_folder=True)
                return f"Erro: Não é possível copiar a pasta '{src.name}' para dentro dela mesma."
            if dst.exists():
                dst = dst / src.name
            if _is_same_or_descendant(dst, src):
                emit_effect("action.failed", "copy", src.name, is_folder=True)
                return f"Erro: Não é possível copiar a pasta '{src.name}' para dentro dela mesma."
            shutil.copytree(str(src), str(dst))
            emit_effect("action.succeeded", "copy", src.name, is_folder=True)
            return f"Sucesso: Pasta '{src.name}' copiada para '{dst}'."
        else:
            if dst.exists() and dst.is_dir():
                dst = dst / src.name
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists() and _paths_refer_to_same_entry(src, dst):
                emit_effect("action.failed", "copy", src.name, is_folder=False)
                return f"Erro: Origem e destino apontam para o mesmo arquivo '{src}'."
            if dst.exists():
                return f"Erro: O destino '{dst}' já existe. Escolha outro nome para preservar o arquivo atual."
            shutil.copy2(str(src), str(dst))
            emit_effect("action.succeeded", "copy", src.name, is_folder=False)
            return f"Sucesso: Arquivo '{src.name}' copiado para '{dst}'."
    except Exception as exc:
        emit_effect("action.failed", "copy", source_path)
        return f"Erro ao copiar de '{source_path}' para '{destination_path}': {exc}"


def delete_file_or_folder(
    path: str, *,
    resolve_path: ResolvePath, emit_effect: Callable, is_protected: Callable[[Path], bool],
) -> str:
    try:
        target = resolve_path(path)
    except PermissionError as exc:
        emit_effect("action.failed", "delete", path)
        return f"Erro: {exc}"
    if is_protected(target):
        emit_effect("action.failed", "delete", target.name, is_folder=True)
        return f"Erro de segurança: não é permitido excluir a pasta base do sistema '{target}'."
    if not target.exists():
        return f"Aviso: O item '{target}' não existe."

    try:
        import elo_file_guard
        plan = elo_file_guard.queue_file_operations([{'action': 'delete', 'source': str(target)}],
            title='Excluir arquivo ou pasta', summary=f'Enviar {target.name} para a área de recuperação do ULTRON')
        if not plan.get('ok'):
            return f"Erro ao preparar a exclusão: {plan.get('error', 'operação inválida')}"
        emit_effect('action.started', 'delete', target.name, is_folder=target.is_dir())
        return f"A exclusão de '{target.name}' está aguardando sua confirmação no cartão de arquivos. O item poderá ser restaurado depois."
    except Exception as exc:
        emit_effect("action.failed", "delete", target.name, is_folder=target.is_dir())
        return f"Erro ao preparar a exclusão: {exc}"


def read_file(
    file_path: str, start_line: int = 1, end_line: int = 250, *,
    resolve_path: ResolvePath, find_file: Callable, preview_file: Callable,
) -> str:
    try:
        path = resolve_path(file_path)
    except PermissionError as exc:
        return f"Erro: {exc}"
    except Exception:
        path = None

    if path is None or not path.exists():
        try:
            found = find_file(file_path, include_dirs=True)
        except PermissionError as exc:
            return f"Erro: {exc}"
        if found and found.exists():
            path = found

    if path is None or not path.exists():
        return f"Erro: Arquivo ou pasta '{file_path}' não encontrado no sistema."

    # 1. Tratamento para Pastas / Diretórios
    if path.is_dir():
        try:
            entries = sorted(list(path.iterdir()), key=lambda p: (not p.is_dir(), p.name.lower()))
        except PermissionError:
            return f"Erro: Sem permissão para ler o diretório '{path}'."
        except Exception as exc:
            return f"Erro ao acessar diretório '{path}': {exc}"

        total_items = len(entries)
        folders = [e for e in entries if e.is_dir()]
        files = [e for e in entries if e.is_file()]

        lines_dir = [
            f"=== Pasta: '{path.name}' ({total_items} itens: {len(folders)} subpastas, {len(files)} arquivos) ===",
            f"Caminho: {path}\n",
        ]
        for f in folders[:40]:
            lines_dir.append(f"📁 [PASTA] {f.name}")
        for f in files[:80]:
            try:
                sz = f.stat().st_size
                sz_str = f"{round(sz / 1024, 1)} KB" if sz >= 1024 else f"{sz} bytes"
            except Exception:
                sz_str = ""
            lines_dir.append(f"📄 {f.name} ({sz_str})")
        if total_items > 120:
            lines_dir.append(f"... (+ {total_items - 120} itens adicionais)")
        return "\n".join(lines_dir)

    # 2. Tratamento para Imagens (.png, .jpg, .jpeg, .webp, .bmp, .gif, .ico, .tiff)
    image_exts = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".ico", ".tiff"}
    if path.suffix.lower() in image_exts:
        try:
            from PIL import Image
            with Image.open(path) as img:
                w, h = img.size
                fmt = (img.format or path.suffix.lstrip(".")).upper()
                file_size_kb = round(path.stat().st_size / 1024, 1)
                try:
                    preview_file(str(path), open_file=False)
                    preview_note = "A miniatura visual foi projetada na tela (HUD holográfico)."
                except Exception:
                    preview_note = ""
                return (
                    f"=== Imagem: '{path.name}' ({fmt} • {w}x{h} px • {file_size_kb} KB) ===\n"
                    f"Caminho: {path}\n"
                    f"{preview_note}\n"
                    f"Para abrir a imagem em tamanho real no visualizador do Windows, peça 'abra a imagem'."
                )
        except Exception as exc:
            return f"Erro ao inspecionar imagem '{path.name}': {exc}"

    # 3. Tratamento para Documentos PDF (.pdf)
    if path.suffix.lower() == ".pdf":
        try:
            pdf_lines, total_pages, engine = _extract_pdf_lines(path)
            file_size_kb = round(path.stat().st_size / 1024, 1)
            if not pdf_lines:
                try:
                    preview_file(str(path), open_file=False)
                except Exception:
                    pass
                return (
                    f"=== Documento PDF: '{path.name}' ({total_pages} páginas • {file_size_kb} KB) ===\n"
                    f"[Aviso: Este PDF não possui texto selecionável ou é composto por páginas escaneadas/imagens. "
                    f"A miniatura da primeira página foi projetada na tela no HUD holográfico.]"
                )
            lines = pdf_lines
            used_enc = f"pdf-text ({engine}, {total_pages} pág)"
        except Exception as exc:
            return f"Erro ao extrair texto do PDF '{path.name}': {exc}"

    # 4. Tratamento para Documentos Office (.docx, .xlsx, .xlsm, .rtf, .doc, .xls)
    elif path.suffix.lower() in {".docx", ".xlsx", ".xlsm", ".rtf", ".doc", ".xls"}:
        try:
            import office_extractor
            if office_extractor.is_office_extension_supported(path.name):
                raw_bytes = path.read_bytes()
                _, extracted = office_extractor.extract_office_attachment(raw_bytes, filename=path.name)
                lines = extracted.splitlines()
                used_enc = "rtf-text" if path.suffix.lower() == ".rtf" else "office-openxml"
            else:
                lines = None
                used_enc = "utf-8"
        except PermissionError:
            return f"Erro: Sem permissão de leitura no arquivo '{path.name}'."
        except Exception as exc:
            lines = None
            used_enc = "utf-8"

    # 5. Tratamento para Arquivos de Texto, Markdown e Código (.txt, .md, .py, .csv, .json, etc.)
    else:
        lines = None
        used_enc = "utf-8"

    # Fallback de decodificação de texto puro
    if lines is None:
        encodings = ["utf-8", "utf-8-sig", "latin-1", "cp1252"]
        for enc in encodings:
            try:
                with open(path, "r", encoding=enc) as f:
                    lines = f.readlines()
                used_enc = enc
                break
            except (UnicodeDecodeError, PermissionError):
                continue

    if lines is None:
        return f"Erro: Não foi possível decodificar o arquivo '{path.name}' com as codificações suportadas."

    total_lines = len(lines)
    if total_lines == 0:
        return f"Arquivo '{path.name}' está vazio (0 linhas)."

    start = max(1, start_line)
    end = min(total_lines, max(start, end_line))

    output: list[str] = [f"=== {path.name} (linhas {start} a {end} de {total_lines}, formato: {used_enc}) ==="]
    for idx in range(start - 1, end):
        line_content = lines[idx]
        if hasattr(line_content, "rstrip"):
            line_content = line_content.rstrip()
        output.append(f"{idx + 1:4d} | {line_content}")

    return "\n".join(output)


def replace_in_file(
    file_path: str, target_text: str, replacement_text: str, *,
    resolve_path: ResolvePath,
) -> str:
    try:
        path = resolve_path(file_path)
    except PermissionError as exc:
        return f"Erro: {exc}"
    if not path.exists() or not path.is_file():
        return f"Erro: Arquivo '{file_path}' não encontrado para edição."

    encodings = ["utf-8", "utf-8-sig", "latin-1", "cp1252"]
    content = None
    used_enc = "utf-8"
    for enc in encodings:
        try:
            with open(path, "r", encoding=enc) as f:
                content = f.read()
            used_enc = enc
            break
        except (UnicodeDecodeError, PermissionError):
            continue

    if content is None:
        return f"Erro: Não foi possível abrir '{file_path}' para leitura."

    occurrences = content.count(target_text)
    if occurrences == 0:
        return f"Aviso: O trecho procurado não foi encontrado dentro de '{path.name}'."

    new_content = content.replace(target_text, replacement_text, 1)
    try:
        with open(path, "w", encoding=used_enc, newline="\n") as f:
            f.write(new_content)
        return f"Sucesso: 1 ocorrência substituída com precisão em '{path.name}' (total prévio era {occurrences})."
    except Exception as exc:
        return f"Erro ao salvar alterações em '{file_path}': {exc}"


def list_directory(
    directory_path: str = ".", max_depth: int = 2, *,
    resolve_path: ResolvePath,
) -> str:
    try:
        root = resolve_path(directory_path)
    except PermissionError as exc:
        return f"Erro: {exc}"
    if not root.exists():
        return f"Erro: Diretório '{directory_path}' não existe no caminho: {root}"
    if not root.is_dir():
        return f"Erro: '{directory_path}' não é um diretório."

    entries: list[str] = [f"=== Conteúdo de: {root} ==="]

    def _walk(current: Path, depth: int, prefix: str = "") -> None:
        if depth > max_depth:
            return
        try:
            items = sorted(list(current.iterdir()), key=lambda x: (not x.is_dir(), x.name.lower()))
        except PermissionError:
            entries.append(f"{prefix}[Acesso negado]")
            return

        for idx, item in enumerate(items):
            is_last = idx == len(items) - 1
            connector = "└── " if is_last else "├── "
            child_prefix = "    " if is_last else "│   "

            if item.is_dir():
                if item.name in {".git", "node_modules", "__pycache__", ".venv", ".venv-gemini"}:
                    entries.append(f"{prefix}{connector}📁 {item.name}/ [conteúdo ocultado]")
                else:
                    entries.append(f"{prefix}{connector}📁 {item.name}/")
                    _walk(item, depth + 1, prefix + child_prefix)
            else:
                try:
                    size = item.stat().st_size
                    if size < 1024:
                        size_str = f"{size} B"
                    elif size < 1024 * 1024:
                        size_str = f"{size / 1024:.1f} KB"
                    else:
                        size_str = f"{size / (1024 * 1024):.1f} MB"
                except Exception:
                    size_str = "? B"
                entries.append(f"{prefix}{connector}📄 {item.name} ({size_str})")

    _walk(root, 1)
    return "\n".join(entries)
