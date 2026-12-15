"""Seleção de navegador, destinos de navegação e pesquisa nas lojas."""

import os
from pathlib import Path
import shutil
import urllib.parse
import urllib.request
from typing import Callable


def find_chrome_executable() -> str | None:
    """Localiza o executável real do Google Chrome instalado no Windows."""
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%PROGRAMFILES%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe"),
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    which_chrome = shutil.which("chrome.exe") or shutil.which("chrome")
    if which_chrome and os.path.isfile(which_chrome):
        return which_chrome
    return None


def find_edge_executable() -> str | None:
    """Localiza o executável do Microsoft Edge no Windows."""
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        os.path.expandvars(r"%PROGRAMFILES(X86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%PROGRAMFILES%\Microsoft\Edge\Application\msedge.exe"),
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    which_edge = shutil.which("msedge.exe") or shutil.which("msedge")
    if which_edge and os.path.isfile(which_edge):
        return which_edge
    return None


def browser_target(
    url: str, query: str, *, location: str | None, shortcuts: dict[str, str],
    authorize_path: Callable[[str], Path],
) -> str:
    """Resolve atalhos, consultas e URLs locais antes de montar o comando."""
    raw_target = (url or "").strip()
    clean_lower = raw_target.lower()

    if clean_lower in ("maps", "google maps", "mapa", "mapas"):
        loc = location or "Brasil"
        target = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(loc)}"
    elif clean_lower in shortcuts:
        target = shortcuts[clean_lower]
    elif not raw_target and query:
        encoded = urllib.parse.quote(query.strip())
        target = f"https://www.google.com/search?q={encoded}"
    elif not raw_target or clean_lower in ("chrome", "google chrome", "navegador", "browser", "abrir chrome", "abrir navegador", "novo", "nova aba"):
        if location:
            target = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(location)}"
        else:
            target = "https://www.google.com"
    elif clean_lower.startswith("file:"):
        try:
            parsed = urllib.parse.urlsplit(raw_target)
            if parsed.netloc.lower() not in ("", "localhost") or not parsed.path.startswith("/"):
                raise PermissionError("use uma URL de arquivo local absoluta.")
            local = urllib.request.url2pathname(parsed.path)
            if local.startswith(("//", "\\\\")) or not Path(local).is_absolute():
                raise PermissionError("use uma URL de arquivo local absoluta.")
            target = authorize_path(local).as_uri()
        except PermissionError:
            raise
        except (OSError, ValueError, RuntimeError):
            raise ValueError("URL de arquivo local inválida.") from None
    elif clean_lower.startswith(("http://", "https://")):
        target = raw_target
    elif "." in raw_target and " " not in raw_target:
        target = f"https://{raw_target}"
    else:
        encoded = urllib.parse.quote(raw_target)
        target = f"https://www.google.com/search?q={encoded}"

    # A URL entra numa linha de comando: aspas e controles não podem escapar do argumento.
    target = "".join(ch for ch in target if ch.isprintable()).replace('"', "%22")
    return target


def browser_command(
    target: str, browser: str, chrome: str | None, edge: str | None,
) -> tuple[str, str, tuple[str, ...]]:
    """Seleciona o comando, o nome visível e os processos da janela a ativar."""
    if browser.lower() in ("chrome", "google chrome", "") and chrome and os.path.isfile(chrome):
        return f'"{chrome}" "{target}"', "Google Chrome", ("chrome.exe",)
    if edge and os.path.isfile(edge):
        return f'"{edge}" "{target}"', "Microsoft Edge", ("msedge.exe",)
    return f'rundll32.exe url.dll,FileProtocolHandler {target}', "Navegador do Sistema", ()


def search_app_store(
    app_name: str, store: str = "google", *, open_url: Callable, on_hud: Callable | None,
) -> str:
    clean_app = (app_name or "").strip()
    if not clean_app:
        return "Por favor, indique qual aplicativo você deseja pesquisar na loja."

    clean_store = (store or "google").strip().lower()
    encoded = urllib.parse.quote(clean_app)

    if any(k in clean_store for k in ("microsoft", "windows", "pc", "ms")):
        try:
            os.startfile(f"ms-windows-store://search/?query={encoded}")
            if on_hud:
                try:
                    on_hud("search_store", {
                        "app_name": clean_app,
                        "store": "Microsoft Store",
                        "target": f"ms-windows-store://search/?query={encoded}",
                    })
                except Exception:
                    pass
            return f"Pesquisei '{clean_app}' na Microsoft Store e abri a loja do Windows para você! 💙"
        except Exception:
            url = f"https://apps.microsoft.com/search?query={encoded}"
            open_url(url, browser="chrome")
            return f"Pesquisei '{clean_app}' na Microsoft Store e abri a página da loja para você! 💙"
    else:
        url = f"https://play.google.com/store/search?q={encoded}&c=apps"
        open_url(url, browser="chrome")
        return f"Pesquisei '{clean_app}' na Google Play Store e abri a página oficial de aplicativos para você conferir! 💙"
