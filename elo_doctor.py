"""ULTRON Doctor — motor de diagnóstico local/rede e gerador de prompt/relatório Markdown."""
from __future__ import annotations

from datetime import datetime, timezone, timedelta
try:
    import zoneinfo
    BRASILIA_TZ = zoneinfo.ZoneInfo("America/Sao_Paulo")
except Exception:
    BRASILIA_TZ = timezone(timedelta(hours=-3))
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import sys
from typing import Any
import tempfile

from commercial_paths import get_data_dir
import elo_config


def _temp_ultron_dir(subfolder: str = "doctor") -> Path:
    """Retorna uma pasta temporária do Windows (%TEMP%\\Ultron\\<subfolder>).

    Usada para relatórios e incidentes do ULTRON Doctor, evitando gravar
    arquivos na Área de Trabalho do usuário.
    """
    return Path(tempfile.gettempdir()) / "Ultron" / subfolder


_SECRET_PATTERNS = (
    re.compile(r"AIza[0-9A-Za-z\-_]{12,}"),
    re.compile(r"AQ\.[0-9A-Za-z\-_\.]{16,}"),
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9\-\._~\+\/]+=*"),
    re.compile(r"(?i)((?:api[_\-]?key|token|secret|password|authorization)\s*[:=]\s*['\"]?)([^\s'\",;}{]{6,})"),
)


def redact_secrets(text: str, extra_secrets: list[str] | None = None) -> str:
    """Remove chaves Google/Gemini, tokens Bearer e variáveis sensíveis antes de gravar ou exibir."""
    if not text:
        return ""
    sanitized = str(text)
    for secret_val in extra_secrets or ():
        clean = str(secret_val or "").strip()
        if len(clean) >= 6:
            sanitized = sanitized.replace(clean, "[REDACTED]")
    for pat in _SECRET_PATTERNS:
        if pat.groups >= 2:
            sanitized = pat.sub(r"\1[REDACTED]", sanitized)
        elif pat.groups == 1:
            sanitized = pat.sub(r"\1[REDACTED]", sanitized)
        else:
            sanitized = pat.sub("[REDACTED]", sanitized)
    return sanitized


def _collect_known_secrets() -> list[str]:
    secrets_list: list[str] = []
    try:
        raw = elo_config.read_secrets()
        if raw.get("google_key"):
            secrets_list.append(str(raw["google_key"]))
        for entry in raw.get("api_keys") or []:
            if isinstance(entry, dict) and entry.get("key"):
                secrets_list.append(str(entry["key"]))
    except Exception:
        pass
    try:
        cfg = elo_config._read_config_json()
        for srv in cfg.get("mcp_servers") or []:
            if isinstance(srv, dict) and isinstance(srv.get("env"), dict):
                for val in srv["env"].values():
                    if isinstance(val, str) and len(val.strip()) >= 6:
                        secrets_list.append(val.strip())
    except Exception:
        pass
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "ELO_GOOGLE_API_KEY"):
        val = os.environ.get(env_name, "").strip()
        if val:
            secrets_list.append(val)
    return secrets_list


def _make_check(
    check_id: str,
    title: str,
    status: str,
    detail: str,
    likely_cause: str = "",
    fix_steps: list[str] | None = None,
    panel_tab: str = "general",
    panel_highlight: str = "",
    file_hint: str = "",
) -> dict[str, Any]:
    return {
        "id": check_id,
        "title": title,
        "status": status,  # "ok" | "warning" | "critical"
        "detail": detail,
        "likely_cause": likely_cause,
        "fix_steps": list(fix_steps or []),
        "panel_tab": panel_tab,
        "panel_highlight": panel_highlight,
        "file_hint": file_hint,
    }


def _check_api_keys() -> dict[str, Any]:
    try:
        cfg = elo_config.get_config(mask_secrets=True)
    except Exception as exc:
        return _make_check(
            "api_key_bank",
            "Banco de Chaves Google Gemini",
            "critical",
            f"Falha ao ler configuração do banco de chaves: {redact_secrets(str(exc))}",
            "Arquivo secrets.dpapi ausente, corrompido ou ilegível neste perfil do Windows.",
            [
                "Abra o Painel de Controle > Geral & Chave e cadastre novamente sua chave Gemini.",
                "Se mudou de usuário no Windows, reimporte a chave pois a criptografia DPAPI é vinculada ao usuário atual.",
            ],
            panel_tab="general",
            panel_highlight="setting-api-key",
            file_hint=str(elo_config.get_data_dir() / "secrets.dpapi"),
        )

    bank = cfg.get("api_key_bank") or {}
    total = int(bank.get("total", 0) or 0)
    keys = bank.get("keys") or []
    active = next((k for k in keys if k.get("active")), None)

    if not cfg.get("has_api_key") or total == 0:
        return _make_check(
            "api_key_bank",
            "Banco de Chaves Google Gemini",
            "critical",
            "Nenhuma chave da API Google Gemini está cadastrada.",
            "Instalação nova ou o cofre DPAPI ainda não recebeu uma chave API.",
            [
                "Clique em 'Gerar chave grátis no Google AI Studio' no Painel de Controle > Geral & Chave.",
                "Cole a chave no campo de API, clique em 'Adicionar ao Banco' e depois em 'Testar Chave'.",
            ],
            panel_tab="general",
            panel_highlight="setting-api-key",
            file_hint=str(elo_config.get_data_dir() / "secrets.dpapi"),
        )

    active_status = (active or {}).get("status", "untested")
    usable_count = sum(1 for k in keys if k.get("status") in ("available", "untested"))
    if active_status == "invalid" or usable_count == 0:
        return _make_check(
            "api_key_bank",
            "Banco de Chaves Google Gemini",
            "critical",
            f"{total} chave(s) no banco, mas nenhuma válida/disponível (ativa: {active_status}).",
            "Chave revogada, copiada incompleta ou com restrições/cota esgotada no Google AI Studio.",
            [
                "Teste a chave ativa em 'Testar Chave' ou gere uma nova chave em https://aistudio.google.com/apikey.",
                "Adicione uma segunda chave reserva para failover automático.",
            ],
            panel_tab="general",
            panel_highlight="setting-api-key",
            file_hint=str(elo_config.get_data_dir() / "secrets.dpapi"),
        )

    if active_status == "rate_limit":
        return _make_check(
            "api_key_bank",
            "Banco de Chaves Google Gemini",
            "warning",
            f"A chave ativa está marcada com limite de cota (rate_limit); há {usable_count} chave(s) utilizável(is).",
            "Excesso recente de requisições ou indisponibilidade temporária do endpoint Gemini.",
            [
                "Clique em 'Testar Chave' no Painel ou ative outra chave do banco.",
            ],
            panel_tab="general",
            panel_highlight="setting-api-key",
        )

    return _make_check(
        "api_key_bank",
        "Banco de Chaves Google Gemini",
        "ok",
        f"{total} chave(s) cadastrada(s); chave ativa com status '{active_status}'.",
        panel_tab="general",
        panel_highlight="setting-api-key",
    )


def _check_config_and_storage() -> dict[str, Any]:
    data_dir = get_data_dir()
    cfg_path = elo_config.CONFIG_PATH

    writable = False
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        probe = data_dir / ".doctor_write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        writable = True
    except OSError:
        writable = False

    if not writable:
        return _make_check(
            "config_and_storage",
            "Diretório de Dados e config.json",
            "critical",
            f"Sem permissão de escrita em '{data_dir}'.",
            "Antivírus bloqueando escrita em AppData ou pasta protegida somente-leitura.",
            [
                f"Libere escrita na pasta '{data_dir}' ou execute com permissões normais do usuário.",
            ],
            file_hint=str(cfg_path),
        )

    if cfg_path.is_file():
        try:
            raw_obj = json.loads(cfg_path.read_text(encoding="utf-8"))
            if not isinstance(raw_obj, dict):
                raise ValueError("config.json não é um objeto JSON.")
        except Exception as exc:
            return _make_check(
                "config_and_storage",
                "Diretório de Dados e config.json",
                "critical",
                f"config.json inválido/corrompido: {exc}",
                "Edição manual incompleta ou desligamento abrupto durante gravação.",
                [
                    "Faça backup do config.json e clique em 'Salvar Alterações' no Painel para regenerá-lo.",
                ],
                file_hint=str(cfg_path),
            )

    return _make_check(
        "config_and_storage",
        "Diretório de Dados e config.json",
        "ok",
        f"Diretório '{data_dir}' gravável e configuração íntegra.",
        file_hint=str(cfg_path),
    )


def _check_permissions() -> dict[str, Any]:
    cfg = elo_config.get_config(mask_secrets=True)
    perms = cfg.get("permissions") or {}
    disabled = [k for k, v in perms.items() if v is not True]
    if disabled:
        return _make_check(
            "tool_permissions",
            "Permissões de Ferramentas",
            "warning",
            f"Permissões desativadas: {', '.join(disabled)}.",
            "Desmarque manual pelo usuário ou perfil herdado de instalação anterior.",
            [
                "Se quiser autonomia completa do ULTRON, abra Geral & Chave > Permissões das ferramentas e reative os itens desejados.",
            ],
            panel_tab="general",
            panel_highlight=f"permission-{disabled[0]}",
            file_hint=str(elo_config.CONFIG_PATH),
        )
    return _make_check(
        "tool_permissions",
        "Permissões de Ferramentas",
        "ok",
        "Todas as 6 permissões principais estão habilitadas.",
        panel_tab="general",
        panel_highlight="permission-files",
    )


def _check_allowed_paths() -> dict[str, Any]:
    cfg = elo_config.get_config(mask_secrets=True)
    allowed = cfg.get("allowed_paths") or []
    if not allowed:
        return _make_check(
            "allowed_paths",
            "Pastas Autorizadas",
            "ok",
            "Nenhuma restrição extra definida em allowed_paths (operação livre dentro da configuração atual).",
            panel_tab="general",
            panel_highlight="setting-allowed-paths",
        )
    missing = [p for p in allowed if not Path(p).exists()]
    if missing:
        return _make_check(
            "allowed_paths",
            "Pastas Autorizadas",
            "warning",
            f"{len(missing)} pasta(s) autorizada(s) não existem mais no disco: {', '.join(missing[:3])}.",
            "Pasta foi movida, renomeada, removida ou pertence a outro computador/usuário.",
            [
                "Abra Geral & Chave > Pastas autorizadas e atualize ou remova caminhos inexistentes.",
            ],
            panel_tab="general",
            panel_highlight="setting-allowed-paths",
            file_hint=str(elo_config.CONFIG_PATH),
        )
    return _make_check(
        "allowed_paths",
        "Pastas Autorizadas",
        "ok",
        f"{len(allowed)} pasta(s) autorizada(s) válida(s) no disco.",
        panel_tab="general",
        panel_highlight="setting-allowed-paths",
    )


def _check_location() -> dict[str, Any]:
    cfg = elo_config.get_config(mask_secrets=True)
    loc = cfg.get("location") or {}
    confirmed = bool(loc.get("confirmed"))
    lat = loc.get("latitude")
    lon = loc.get("longitude")
    city = str(loc.get("city") or "").strip()

    if not confirmed or lat is None or lon is None or not city:
        return _make_check(
            "location_weather",
            "Localização e Previsão do Tempo",
            "warning",
            f"Localização ainda não confirmada ({city or 'sem cidade'}; lat={lat}, lon={lon}).",
            "Coordenadas não confirmadas impedem o atalho 'clima aqui' de usar sua cidade exata automaticamente.",
            [
                "Abra Painel de Controle > Localização & Clima, busque/preencha sua cidade, marque a confirmação e salve.",
            ],
            panel_tab="location",
            panel_highlight="setting-city",
            file_hint=str(elo_config.CONFIG_PATH),
        )
    return _make_check(
        "location_weather",
        "Localização e Previsão do Tempo",
        "ok",
        f"Localização confirmada: {city}, {loc.get('state', '')} ({loc.get('country', '')}).",
        panel_tab="location",
        panel_highlight="setting-city",
    )


def _probe_tcp(host: str, port: int, timeout: float = 1.5) -> tuple[bool, str]:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, ""
    except OSError as exc:
        return False, str(exc)


def _detect_configured_dns_servers() -> list[str]:
    if os.name != "nt":
        return []
    servers: list[str] = []
    try:
        import winreg
        base = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as root:
            idx = 0
            while True:
                try:
                    sub_name = winreg.EnumKey(root, idx)
                    idx += 1
                except OSError:
                    break
                try:
                    with winreg.OpenKey(root, sub_name) as iface:
                        for value_name in ("NameServer", "DhcpNameServer"):
                            try:
                                raw, _ = winreg.QueryValueEx(iface, value_name)
                            except OSError:
                                raw = ""
                            if isinstance(raw, str) and raw.strip():
                                for token in re.split(r"[\s,;]+", raw.strip()):
                                    if token and token not in servers:
                                        servers.append(token)
                except OSError:
                    continue
    except Exception:
        pass
    return servers


def _check_dns_and_network(include_network: bool = True) -> dict[str, Any]:
    if not include_network:
        return _make_check(
            "dns_and_network",
            "DNS e Conectividade com Internet / Gemini",
            "ok",
            "Verificação de rede ignorada nesta execução offline.",
        )

    issues: list[str] = []
    causes: list[str] = []
    fixes: list[str] = []

    dns_servers = _detect_configured_dns_servers()
    if dns_servers:
        primary = dns_servers[0]
        if primary in ("127.0.0.1", "::1"):
            ok_dns, _ = _probe_tcp("127.0.0.1", 53, timeout=0.8)
            if not ok_dns:
                issues.append(f"DNS primário aponta para loopback ({primary}:53), que não está respondendo")
                causes.append("DNS local (ex.: AdGuard/Pi-hole/Hermes local) parado provoca atraso ou falha na resolução de nomes")
                fixes.append("Inicie o serviço de DNS local ou altere o DNS da placa de rede no Windows para 1.1.1.1 / 8.8.8.8")

    targets = [
        ("generativelanguage.googleapis.com", 443, "API Google Gemini"),
        ("api.met.no", 443, "MET Norway (Clima)"),
    ]
    for host, port, label in targets:
        try:
            socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except OSError as exc:
            issues.append(f"Falha ao resolver DNS para {host} ({label}): {exc}")
            causes.append("Sem acesso à internet, bloqueio por firewall/VPN/proxy ou servidor DNS indisponível.")
            continue
        ok_tcp, tcp_err = _probe_tcp(host, port, timeout=1.8)
        if not ok_tcp:
            issues.append(f"Sem conexão TCP com {host}:{port} ({label}): {tcp_err}")
            causes.append("Firewall corporativo, proxy ou falta de acesso HTTPS externo na máquina.")

    if issues:
        if not fixes:
            fixes = [
                "Verifique conexão de internet, VPN, firewall do Windows ou configurações de DNS (ex.: 1.1.1.1 / 8.8.8.8).",
            ]
        return _make_check(
            "dns_and_network",
            "DNS e Conectividade com Internet / Gemini",
            "critical" if any("generativelanguage.googleapis.com" in i for i in issues) else "warning",
            "; ".join(issues),
            "; ".join(dict.fromkeys(causes)),
            fixes,
            panel_tab="general",
            panel_highlight="setting-api-key",
        )

    return _make_check(
        "dns_and_network",
        "DNS e Conectividade com Internet / Gemini",
        "ok",
        "Resolução DNS e alcance TCP/443 para Google Gemini e MET Norway funcionando normalmente.",
    )


def _check_browser_runtime() -> dict[str, Any]:
    found: list[str] = []
    if os.name == "nt":
        candidates = [
            Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Google" / "Chrome" / "Application" / "chrome.exe",
            Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Google" / "Chrome" / "Application" / "chrome.exe",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "Application" / "chrome.exe",
            Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
            Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        ]
        for p in candidates:
            if p and p.is_file():
                found.append(p.name)
                break
    for exe in ("chrome", "google-chrome", "msedge", "firefox", "brave"):
        if shutil.which(exe):
            found.append(exe)
            break

    if not found:
        return _make_check(
            "browser_runtime",
            "Navegador Web para Automação e Links",
            "warning",
            "Nenhum navegador padrão (Chrome/Edge/Firefox) foi detectado nos caminhos usuais.",
            "Google Chrome/Edge ausente ou instalado em pasta customizada.",
            [
                "Instale o Google Chrome ou mantenha o Microsoft Edge instalado para abertura automática de links e automação.",
            ],
        )
    return _make_check(
        "browser_runtime",
        "Navegador Web para Automação e Links",
        "ok",
        f"Navegador compatível disponível ({', '.join(dict.fromkeys(found))}).",
    )


def _check_mcp_servers() -> dict[str, Any]:
    cfg = elo_config.get_config(mask_secrets=True)
    servers = cfg.get("mcp_servers") or []
    enabled = [s for s in servers if isinstance(s, dict) and s.get("enabled")]
    if not enabled:
        return _make_check(
            "mcp_servers",
            "Servidores MCP Externos",
            "ok",
            f"{len(servers)} servidor(es) cadastrado(s), nenhum ativo no momento.",
            panel_tab="mcp",
            panel_highlight="mcp-btn-add",
        )

    broken: list[str] = []
    for srv in enabled:
        name = str(srv.get("name") or srv.get("id") or "sem-nome")
        url = str(srv.get("url") or "").strip()
        cmd = str(srv.get("command") or "").strip()
        if url:
            try:
                from urllib.parse import urlparse
                parsed = urlparse(url)
                if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                    broken.append(f"'{name}': URL MCP inválida")
            except Exception:
                broken.append(f"'{name}': URL MCP inválida")
        elif not cmd:
            broken.append(f"'{name}': comando vazio")
        else:
            cmd_path = Path(cmd)
            exists = cmd_path.is_file() or bool(shutil.which(cmd))
            if not exists:
                broken.append(f"'{name}': executável não encontrado no PATH/disco")

        try:
            from mcp_runtime import MCPRuntime
            missing = MCPRuntime._required_credentials(srv)
        except Exception:
            missing = []
        if missing:
            broken.append(f"'{name}': credenciais pendentes ({', '.join(missing)})")

    if broken:
        return _make_check(
            "mcp_servers",
            "Servidores MCP Externos",
            "warning",
            "Falha potencial em MCP ativo: " + "; ".join(broken),
            "Há um comando, URL ou credencial obrigatória ausente na configuração de um servidor MCP.",
            [
                "Abra Conexões MCP, configure os campos destacados e use Testar para validar o handshake.",
                "Para servidores do Marketplace, informe as credenciais na instalação; elas são guardadas no cofre do ULTRON.",
            ],
            panel_tab="mcp",
            panel_highlight="mcp-btn-add",
            file_hint=str(elo_config.CONFIG_PATH),
        )

    return _make_check(
        "mcp_servers",
        "Servidores MCP Externos",
        "ok",
        f"{len(enabled)} servidor(es) MCP ativo(s) com comando ou URL válido no sistema.",
        panel_tab="mcp",
        panel_highlight="mcp-btn-add",
    )


_WEBCAM_MIC_RE = re.compile(
    r"\b(webcam|web\s*cam|camera|cam\s*mic|c270|c310|c505|c615|c920|c922|c930|brio|hd\s*pro|integrated\s*webcam|usb\s*video)\b",
    re.IGNORECASE,
)

_MODEL_NAME_RE = re.compile(r"\bgemini-[0-9a-zA-Z\.\-]+\b", re.IGNORECASE)
_TIMESTAMP_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}[T\s]\d{2}:\d{2}:\d{2})")


def is_webcam_mic_label(label: str) -> bool:
    return bool(_WEBCAM_MIC_RE.search(str(label or "")))


def _audio_health_path() -> Path:
    return get_data_dir() / "audio_health.json"


def record_audio_health(
    device_label: str = "",
    issue_type: str = "",
    detail: str = "",
    sample_rate: int = 0,
    echo_cancellation: bool | None = None,
    noise_suppression: bool | None = None,
) -> dict[str, Any]:
    """Persiste telemetria recente do microfone/áudio para consulta em tempo real e no ULTRON Doctor."""
    clean_label = redact_secrets(str(device_label or "").strip(), _collect_known_secrets())[:180]
    clean_issue = str(issue_type or "").strip()[:64]
    clean_detail = redact_secrets(str(detail or "").strip(), _collect_known_secrets())[:320]
    payload: dict[str, Any] = {
        "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "device_label": clean_label,
        "is_webcam_mic": is_webcam_mic_label(clean_label),
        "issue_type": clean_issue,
        "detail": clean_detail,
        "sample_rate": int(sample_rate or 0),
        "echo_cancellation": echo_cancellation,
        "noise_suppression": noise_suppression,
    }
    try:
        path = _audio_health_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    return payload


def _read_audio_health() -> dict[str, Any] | None:
    path = _audio_health_path()
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _check_microphone_audio_health() -> dict[str, Any]:
    state = _read_audio_health()
    if not state:
        return _make_check(
            "microphone_audio",
            "Microfone & Captura de Áudio (Live)",
            "ok",
            "Nenhuma anomalia recente de microfone, webcam ou eco acústico registrada.",
            panel_tab="voice",
            panel_highlight="voice-section-elo",
        )

    label = str(state.get("device_label") or "").strip()
    issue = str(state.get("issue_type") or "").strip().lower()
    detail = str(state.get("detail") or "").strip()
    is_webcam = bool(state.get("is_webcam_mic")) or is_webcam_mic_label(label)

    if issue or is_webcam:
        summary_msg = detail or (
            f"Microfone de webcam detectado ({label or 'dispositivo genérico'}), sujeito a eco, chiado e repetição na transcrição."
            if is_webcam
            else f"Anomalia detectada na captura de áudio ({issue}) no dispositivo '{label or 'microfone padrão'}'."
        )
        cause = (
            "Microfones de webcam ou ambientes com som alto nas caixas captam o retorno da própria voz do ULTRON/JINX, provocando eco e frases repetidas."
            if is_webcam or issue in ("echo_feedback", "mic_repetition", "webcam_mic_degraded")
            else "Sinal de microfone muito baixo, estourado (clipping) ou com cancelamento de eco desativado."
        )
        return _make_check(
            "microphone_audio",
            "Microfone & Captura de Áudio (Live)",
            "warning",
            f"Dispositivo '{label or 'Padrão'}': {summary_msg}",
            cause,
            [
                "Prefira usar fone de ouvido (headset) ou um microfone dedicado em vez do microfone embutido na webcam.",
                "Abaixe um pouco o volume das caixas de som durante o Modo Live para evitar que a voz do ULTRON/JINX retorne pelo microfone.",
                "Confira no Windows > Configurações > Sistema > Som qual microfone está definido como padrão de entrada.",
            ],
            panel_tab="voice",
            panel_highlight="voice-section-elo",
            file_hint=str(_audio_health_path()),
        )

    return _make_check(
        "microphone_audio",
        "Microfone & Captura de Áudio (Live)",
        "ok",
        f"Microfone ativo saudável ({label or 'Padrão Windows'}), sem sinais recentes de eco ou repetição.",
        panel_tab="voice",
        panel_highlight="voice-section-elo",
        file_hint=str(_audio_health_path()),
    )


def _analyze_log_lines(
    tail: list[str],
    log_path: Path,
    extra_secrets: list[str],
) -> tuple[list[str], dict[str, Any]]:
    error_lines: list[str] = []
    markers = (
        "ERROR", "CRITICAL", "Traceback", "WinError", "TimeoutError",
        "ReadTimeout", "getaddrinfo", "429", "401", "403", "503", "504",
        "RESOURCE_EXHAUSTED", "UNAVAILABLE", "[CHAT/FALLBACK]", "echo_feedback", "mic_repetition",
    )
    categories: dict[str, int] = {
        "google_quota_429": 0,
        "google_overload_503": 0,
        "google_auth_401_403": 0,
        "timeout_or_network": 0,
        "audio_or_mic": 0,
        "local_runtime_error": 0,
    }
    affected_models: list[str] = []
    latest_incident_at = ""

    for ln in tail:
        if not any(m in ln for m in markers):
            continue
        cleaned = redact_secrets(ln, extra_secrets)
        if cleaned not in error_lines:
            error_lines.append(cleaned)

        low = cleaned.lower()
        ts_match = _TIMESTAMP_RE.match(cleaned.strip())
        if ts_match:
            latest_incident_at = ts_match.group(1)

        for mdl_match in _MODEL_NAME_RE.findall(cleaned):
            mdl_low = mdl_match.lower()
            if mdl_low not in affected_models:
                affected_models.append(mdl_low)

        if any(t in low for t in ("429", "resource_exhausted", "quota", "rate limit", "rate_limit")):
            categories["google_quota_429"] += 1
        elif any(t in low for t in ("503", "502", "504", "unavailable", "overloaded", "high demand")):
            categories["google_overload_503"] += 1
        elif any(t in low for t in ("401", "403", "api_key_invalid", "invalid api key", "permission_denied")):
            categories["google_auth_401_403"] += 1
        elif any(t in low for t in ("timeouterror", "readtimeout", "timed out", "getaddrinfo", "winerror")):
            categories["timeout_or_network"] += 1
        elif any(t in low for t in ("echo_feedback", "mic_repetition", "webcam_mic", "audio_health")):
            categories["audio_or_mic"] += 1
        elif "error" in low or "critical" in low or "traceback" in low:
            categories["local_runtime_error"] += 1

    google_external_count = (
        categories["google_quota_429"]
        + categories["google_overload_503"]
        + categories["google_auth_401_403"]
    )
    # Timeouts em generativelanguage.googleapis.com também refletem demora externa/rede até o Google
    if any("generativelanguage.googleapis.com" in ln.lower() or "chat/fallback" in ln.lower() for ln in error_lines):
        google_external_count += categories["timeout_or_network"]

    summary_parts: list[str] = []
    if categories["google_quota_429"]:
        summary_parts.append(f"{categories['google_quota_429']} ocorrência(s) de limite/cota 429 nos modelos Google")
    if categories["google_overload_503"]:
        summary_parts.append(f"{categories['google_overload_503']} ocorrência(s) de sobrecarga 503/instabilidade no servidor Google")
    if categories["timeout_or_network"]:
        summary_parts.append(f"{categories['timeout_or_network']} ocorrência(s) de timeout/rede")
    if categories["google_auth_401_403"]:
        summary_parts.append(f"{categories['google_auth_401_403']} falha(s) de autenticação de chave (401/403)")
    if categories["audio_or_mic"]:
        summary_parts.append(f"{categories['audio_or_mic']} alerta(s) de microfone/eco")
    if categories["local_runtime_error"]:
        summary_parts.append(f"{categories['local_runtime_error']} erro(s) locais de execução")

    analysis: dict[str, Any] = {
        "log_path": str(log_path),
        "lines_scanned": len(tail),
        "error_lines_count": len(error_lines),
        "google_external_count": google_external_count,
        "categories": categories,
        "affected_models": affected_models,
        "latest_incident_at": latest_incident_at,
        "summary": "; ".join(summary_parts) if summary_parts else "Nenhum incidente relevante nos logs recentes.",
    }
    return error_lines[-15:], analysis


def _scan_recent_logs(extra_secrets: list[str]) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
    log_path = get_data_dir() / "logs" / "elo_desktop.log"
    if not log_path.is_file():
        return (
            _make_check(
                "runtime_logs",
                "Logs Recentes do Motor",
                "ok",
                "Arquivo de log desktop ainda não criado ou sem registros recentes de falha.",
                file_hint=str(log_path),
            ),
            [],
            {
                "log_path": str(log_path),
                "lines_scanned": 0,
                "error_lines_count": 0,
                "google_external_count": 0,
                "categories": {},
                "affected_models": [],
                "latest_incident_at": "",
                "summary": "Log desktop ainda vazio neste computador.",
            },
        )

    try:
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        return (
            _make_check(
                "runtime_logs",
                "Logs Recentes do Motor",
                "warning",
                f"Não foi possível ler '{log_path}': {exc}",
                file_hint=str(log_path),
            ),
            [],
            {
                "log_path": str(log_path),
                "lines_scanned": 0,
                "error_lines_count": 0,
                "google_external_count": 0,
                "categories": {},
                "affected_models": [],
                "latest_incident_at": "",
                "summary": f"Erro ao abrir log: {exc}",
            },
        )

    tail = lines[-350:]
    recent_errors, log_analysis = _analyze_log_lines(tail, log_path, extra_secrets)

    if recent_errors:
        models_hint = (
            f" Modelos citados: {', '.join(log_analysis['affected_models'])}."
            if log_analysis["affected_models"]
            else ""
        )
        return (
            _make_check(
                "runtime_logs",
                "Logs Recentes do Motor",
                "warning",
                f"{len(recent_errors)} registro(s) recentes em elo_desktop.log ({log_analysis['summary']}).{models_hint}",
                "Ocorrências registradas durante chamadas recentes à API do Google ou na operação local.",
                [
                    f"Confira os detalhes categorizados no relatório do ULTRON Doctor (arquivo: {log_path}).",
                ],
                file_hint=str(log_path),
            ),
            recent_errors,
            log_analysis,
        )

    return (
        _make_check(
            "runtime_logs",
            "Logs Recentes do Motor",
            "ok",
            f"Nenhuma linha de erro encontrada nas últimas {len(tail)} linhas de elo_desktop.log.",
            file_hint=str(log_path),
        ),
        [],
        log_analysis,
    )


_GOOGLE_EXTERNAL_TOKENS = (
    "503",
    "504",
    "unavailable",
    "overloaded",
    "high demand",
    "429",
    "resource_exhausted",
    "rate limit",
    "rate_limit",
    "quota",
    "cota",
    "freetier",
    "acabando",
    "502",
    "500 internal",
    "readtimeout",
    "timed out",
    "timeout",
)

_ELO_ARCHITECTURE_MAP: dict[str, Any] = {
    "engine_layers": {
        "core_config": "elo_config.py (banco DPAPI secrets.dpapi + config.json)",
        "live_and_http_bridge": "ws_server.py (HUD/HTTP 8766 + Gemini Live WS 8765)",
        "tools_and_permissions": "elo_tools.py (6 permissões, pastas autorizadas, MCPs, Doctor)",
        "personas_and_voice": "chatbot_gemini_text.py + ULTRON_SOUL.md + JINX_SOUL.md",
        "self_diagnosis": "elo_doctor.py + elo_manual.py",
    },
    "settings_tabs": {
        "general": "Geral & Chave (banco de chaves API Google, nome do usuário/agentes, permissões, pastas autorizadas, ULTRON Doctor)",
        "voice": "Vozes (ULTRON & JINX) (seleção de voz independente para ULTRON e JINX)",
        "location": "Localização & Clima (cidade, UF, coordenadas confirmadas, clima MET Norway)",
        "soul": "SOUL do Agente (personalidade editável do ULTRON e da JINX)",
        "mcp": "Conexões MCP (servidores externos stdio/npx/python e variáveis de ambiente)",
    },
}


def _check_google_provider_health(
    recent_errors: list[str],
    error_context: str = "",
    log_analysis: dict[str, Any] | None = None,
) -> dict[str, Any]:
    combined = "\n".join([*(recent_errors or []), str(error_context or "")]).lower()
    matched = [tok for tok in _GOOGLE_EXTERNAL_TOKENS if tok in combined]
    ext_count = int((log_analysis or {}).get("google_external_count") or 0)
    models = [str(m) for m in ((log_analysis or {}).get("affected_models") or []) if m]
    if matched or ext_count > 0:
        models_txt = f" nos modelos {', '.join(models[:4])}" if models else ""
        detail = (
            f"O motor local do ULTRON/JINX está íntegro e operando normalmente; o log registrou falha externa nos servidores do Google Gemini"
            f"{models_txt} ({ext_count} ocorrência(s) no log; sinais: {', '.join(matched[:5]) or 'externo Google'})."
        )
        return _make_check(
            "google_provider_health",
            "Motor Local do ULTRON vs API Externa Google",
            "warning",
            detail,
            "Instabilidade temporária (503), demora de resposta/timeout ou limite de requisições/cota gratuita (429) no servidor externo da Google — não é falha no código ou motor do ULTRON.",
            [
                "Aguarde alguns instantes e clique novamente em 'Testar Chave' (em 503 o servidor da Google costuma normalizar rapidamente).",
                "Se for limite de cota (429) ou o limite acabar rápido, você provavelmente está no modo gratuito (Free Tier): ative o Pay-as-you-go (faturamento pré-pago no Google Cloud Billing ligado ao Google AI Studio, com recarga inicial em torno de US$ 5 a US$ 10 em Reais via cartão ou Pix conforme a conta) para ter cotas bem maiores.",
                "Você também pode cadastrar uma segunda chave API reserva no Painel > Geral & Chave para failover automático do ULTRON.",
            ],
            panel_tab="general",
            panel_highlight="setting-api-key",
            file_hint=str((log_analysis or {}).get("log_path") or ""),
        )
    return _make_check(
        "google_provider_health",
        "Motor Local do ULTRON vs API Externa Google",
        "ok",
        "Motor local do ULTRON operacional e sem sinais recentes de sobrecarga ou erro externo do Google.",
        panel_tab="general",
        panel_highlight="setting-api-key",
    )


def _classify_origin_and_solutions(
    checks: list[dict[str, Any]],
    error_context: str = "",
    log_analysis: dict[str, Any] | None = None,
) -> tuple[str, str, list[dict[str, Any]], dict[str, Any]]:
    google_chk = next((c for c in checks if c.get("id") == "google_provider_health"), None)
    mic_chk = next((c for c in checks if c.get("id") == "microphone_audio"), None)
    non_ok = [c for c in checks if c.get("status") != "ok"]
    local_config_ids = {"api_key_bank", "tool_permissions", "allowed_paths", "location", "location_weather", "mcp_servers", "microphone_audio"}
    env_ids = {"config_and_storage", "dns_network", "dns_and_network", "browser_runtime", "system_memory_cpu", "gpu_and_quality"}

    solutions: list[dict[str, Any]] = []
    for item in non_ok:
        cid = item["id"]
        origin = (
            "google_provider_external"
            if cid == "google_provider_health"
            else ("local_audio_mic" if cid == "microphone_audio" else ("local_config" if cid in local_config_ids else "environment_network"))
        )
        solutions.append({
            "check_id": cid,
            "title": item["title"],
            "status": item["status"],
            "origin": origin,
            "cause": item.get("likely_cause") or item.get("detail") or "",
            "panel_tab": item.get("panel_tab") or "general",
            "panel_highlight": item.get("panel_highlight") or "",
            "steps": list(item.get("fix_steps") or []),
        })

    critical_local = any(
        c["status"] == "critical" and c["id"] in {"config_and_storage", "runtime_logs"}
        for c in checks
    )
    local_runtime_errors = int(((log_analysis or {}).get("categories") or {}).get("local_runtime_error") or 0)
    ext_google_count = int((log_analysis or {}).get("google_external_count") or 0)

    has_local_code_fault = local_runtime_errors > 0 or any(
        term in str(error_context or "").lower() for term in ("unboundlocalerror", "nameerror", "syntaxerror", "traceback", "typeerror", "valueerror", "indexerror")
    )
    has_system_app_fault = any(
        term in str(error_context or "").lower() for term in ("not responding", "travado", "process", "não responde", "timeout de aplicativo")
    )
    has_google_token = any(tok in str(error_context or "").lower() for tok in _GOOGLE_EXTERNAL_TOKENS)

    if has_local_code_fault:
        primary_origin = "local_engine"
    elif has_system_app_fault:
        primary_origin = "environment_system"
    elif has_google_token or (google_chk and google_chk.get("status") != "ok" and ext_google_count > 0 and not local_runtime_errors):
        primary_origin = "google_provider_external"
    elif mic_chk and mic_chk.get("status") != "ok":
        primary_origin = "local_audio_mic"
    elif any(c["id"] in local_config_ids for c in non_ok):
        primary_origin = "local_config"
    elif any(c["id"] in env_ids for c in non_ok):
        primary_origin = "environment_network"
    else:
        primary_origin = "healthy"

    local_engine_healthy = not critical_local and not has_local_code_fault

    engine_integrity = {
        "local_engine_healthy": local_engine_healthy,
        "external_google_faults_detected": ext_google_count > 0 or (google_chk is not None and google_chk.get("status") != "ok"),
        "audio_mic_warning": mic_chk is not None and mic_chk.get("status") != "ok",
        "verdict": (
            "Houve falha interna no código do motor do ULTRON."
            if has_local_code_fault
            else (
                "Obstáculo no aplicativo externo ou no sistema operacional do PC."
                if has_system_app_fault
                else (
                    "Motor local do ULTRON/JINX operando normalmente; erros registrados vêm da API externa do Google Gemini."
                    if local_engine_healthy and (ext_google_count > 0 or primary_origin == "google_provider_external")
                    else ("Motor local do ULTRON/JINX íntegro." if local_engine_healthy else "Há erro local registrado no log do aplicativo.")
                )
            )
        ),
    }

    if primary_origin == "local_engine":
        agent_briefing = (
            "Houve uma falha interna no código do motor do ULTRON ao processar esta operação. "
            "A causa NÃO é da API externa do Google nem do computador do usuário, mas sim um erro interno no software do ULTRON. "
            "Oriente de forma honesta e transparente: o motor do ULTRON encontrou uma falha de execução interna que já foi registrada no log para correção técnica."
        )
    elif primary_origin == "environment_system":
        agent_briefing = (
            "O motor do ULTRON está funcionando normalmente, mas o aplicativo externo ou o sistema Windows encontrou uma instabilidade local "
            "(por exemplo, processo travado ou não respondendo). "
            "A causa NÃO é da API do Google nem do motor do ULTRON. "
            "Oriente o usuário de forma amigável: 'O motor do ULTRON está saudável, mas o aplicativo externo travou ou precisa ser reiniciado no Windows'."
        )
    elif primary_origin == "google_provider_external":
        models_info = ", ".join((log_analysis or {}).get("affected_models") or [])
        models_clause = f" Modelos afetados no log: {models_info}." if models_info else ""
        agent_briefing = (
            "O motor local do ULTRON/JINX está íntegro e funcionando normalmente. "
            f"A falha detectada veio dos servidores externos do Google Gemini (sobrecarga 503, timeout ou cota 429).{models_clause} "
            f"Resumo do log: {(log_analysis or {}).get('summary', 'instabilidade externa Google')}. "
            "Solução: o ULTRON tenta fallback automático para modelos mais leves; aguarde instantes, cadastre uma chave reserva ou ative Pay-as-you-go no Google AI Studio."
        )
    elif primary_origin == "local_audio_mic":
        agent_briefing = (
            f"O motor local do ULTRON/JINX está funcionando normalmente, mas foi detectado problema de captação no microfone: "
            f"{mic_chk.get('detail', '')} Recomendação: usar headset ou microfone dedicado em vez do microfone da webcam."
        )
    elif non_ok:
        top = non_ok[0]
        first_step = (top.get("fix_steps") or ["Verifique o item no Painel de Controle."])[0]
        agent_briefing = (
            f"O motor principal do ULTRON está ativo, mas foi encontrado um ajuste necessário em '{top['title']}': "
            f"{top['detail']} Solução recomendada ({top.get('panel_tab', 'general')}): {first_step}"
        )
    else:
        agent_briefing = (
            "O motor local do ULTRON, chaves, microfone, permissões, rede e integrações passaram no diagnóstico sem pendências críticas."
        )

    return primary_origin, agent_briefing, solutions, engine_integrity


def _build_markdown_prompt(
    report: dict[str, Any],
    recent_errors: list[str],
    extra_secrets: list[str],
) -> str:
    summary = report["summary"]
    env = report["environment"]
    checks = report["checks"]
    findings = [c for c in checks if c["status"] != "ok"]

    lines: list[str] = [
        "# Prompt de Diagnóstico e Correção — ULTRON Doctor",
        "",
        "Use este relatório técnico sanitizado (todos os segredos/chaves foram ocultados) para identificar e corrigir os erros detectados neste computador.",
        "",
        "## Resumo Executivo",
        f"- **Gerado em (Horário de Brasília):** `{report.get('generated_at_formatted') or report.get('generated_at')}`",
        f"- **Status geral:** `{summary['overall_status'].upper()}` ({summary['critical']} crítico(s), {summary['warning']} aviso(s), {summary['ok']} ok)",
        f"- **Origem principal:** `{report.get('primary_origin', 'healthy')}`",
        f"- **Diagnóstico direto:** {redact_secrets(report.get('agent_briefing', ''), extra_secrets)}",
        f"- **Sistema:** `{env['os']}` | **Python:** `{env['python']}`",
        f"- **Pasta de dados:** `{env['data_dir']}`",
        f"- **Arquivo de configuração:** `{env['config_path']}`",
        "",
        "## Problemas e Riscos Prováveis Detectados",
    ]

    if not findings:
        lines.append("- Nenhum erro ou aviso crítico foi identificado nesta varredura. O ambiente está saudável.")
    else:
        for idx, item in enumerate(findings, start=1):
            badge = "CRÍTICO" if item["status"] == "critical" else "ATENÇÃO"
            lines.append(f"### {idx}. [{badge}] {item['title']} (`{item['id']}`)")
            lines.append(f"- **Diagnóstico observado:** {redact_secrets(item['detail'], extra_secrets)}")
            if item.get("file_hint"):
                lines.append(f"- **Onde verificar / arquivo:** `{item['file_hint']}`")
            if item.get("likely_cause"):
                lines.append(f"- **Causa provável:** {redact_secrets(item['likely_cause'], extra_secrets)}")
            if item.get("fix_steps"):
                lines.append("- **O que corrigir:**")
                for step in item["fix_steps"]:
                    lines.append(f"  - {redact_secrets(step, extra_secrets)}")
            lines.append("")

    lines.append("## Verificações Saudáveis")
    ok_items = [c for c in checks if c["status"] == "ok"]
    if not ok_items:
        lines.append("- Nenhuma verificação concluída com status OK.")
    else:
        for item in ok_items:
            lines.append(f"- **{item['title']}** (`{item['id']}`): {redact_secrets(item['detail'], extra_secrets)}")

    log_analysis = report.get("log_analysis") or {}
    engine_integrity = report.get("engine_integrity") or {}
    if log_analysis:
        lines.extend([
            "",
            "## Integridade do Motor & Análise de Logs",
            f"- **Integridade do motor local:** {redact_secrets(str(engine_integrity.get('verdict') or 'Motor operacional.'), extra_secrets)}",
            f"- **Arquivo analisado:** `{log_analysis.get('log_path', '')}` ({log_analysis.get('lines_scanned', 0)} linhas recentes)",
            f"- **Resumo dos logs:** {redact_secrets(str(log_analysis.get('summary') or ''), extra_secrets)}",
        ])
        if log_analysis.get("affected_models"):
            lines.append(f"- **Modelos citados nos logs:** {', '.join(str(m) for m in log_analysis['affected_models'])}")

    if recent_errors:
        lines.extend([
            "",
            "## Trechos Recentes de Erro em Logs (Sanitizados)",
            "```text",
            *recent_errors,
            "```",
        ])

    lines.extend([
        "",
        "## Instrução Pronta para Assistente / Suporte",
        "1. Leia os itens em `[CRÍTICO]` e `[ATENÇÃO]` acima em ordem de prioridade.",
        "2. Confira primeiro o caminho/arquivo indicado em cada item e explique em português claro o ajuste mínimo necessário sem expor chaves.",
        "3. Após aplicar a correção, execute o ULTRON Doctor novamente para confirmar `overall_status = OK`.",
    ])

    return redact_secrets("\n".join(lines).strip() + "\n", extra_secrets)


def _check_system_memory_and_cpu() -> dict[str, Any]:
    """Verifica memória RAM disponível no sistema operacional, threads de CPU e uso do ULTRON."""
    import os

    cpu_threads = os.cpu_count() or 0
    try:
        import psutil
    except Exception:
        psutil = None  # type: ignore[assignment]

    if psutil is None:
        return _make_check(
            "system_memory_cpu",
            "Memória RAM & Processador",
            "ok",
            f"Processador com {cpu_threads} threads lógicas (telemetria detalhada de RAM indisponível).",
            panel_tab="general",
            panel_highlight="setting-performance-mode",
        )

    vm = psutil.virtual_memory()
    total_gb = vm.total / (1024 ** 3)
    avail_gb = vm.available / (1024 ** 3)
    used_pct = float(getattr(vm, "percent", 0.0) or 0.0)
    try:
        proc_mb = psutil.Process().memory_info().rss / (1024 ** 2)
    except Exception:
        proc_mb = 0.0
    cpu_threads = psutil.cpu_count(logical=True) or cpu_threads

    detail = (
        f"RAM total: {total_gb:.1f} GB | RAM livre: {avail_gb:.1f} GB "
        f"({100.0 - used_pct:.0f}% livre) | Uso atual do ULTRON: {proc_mb:.0f} MB | CPU: {cpu_threads} threads."
    )
    if total_gb < 4.5 or avail_gb < 1.2 or used_pct >= 92.0:
        return _make_check(
            "system_memory_cpu",
            "Memória RAM & Processador",
            "warning",
            detail,
            likely_cause="Pouca memória RAM livre ou sistema com muitos processos pesados abertos em paralelo ao ULTRON.",
            fix_steps=[
                "Feche aplicativos ou abas pesadas que estejam consumindo memória RAM em segundo plano.",
                "Em Painel de Controle > Geral > Desempenho & Placa de Vídeo, selecione 'Automático' ou 'Modo Leve'.",
            ],
            panel_tab="general",
            panel_highlight="setting-performance-mode",
        )

    return _make_check(
        "system_memory_cpu",
        "Memória RAM & Processador",
        "ok",
        detail,
        panel_tab="general",
        panel_highlight="setting-performance-mode",
    )


def _check_gpu_and_graphics_quality(graphics_profile: dict[str, Any] | None = None) -> dict[str, Any]:
    """Analisa a GPU reportada pelo frontend WebGL e o perfil de qualidade gráfica ativo no ULTRON."""
    gp: dict[str, Any] = dict(graphics_profile) if isinstance(graphics_profile, dict) else {}
    if not gp:
        try:
            import elo_tools
            snap_gp = elo_tools.get_ui_panel_state_snapshot().get("graphics_profile")
            if isinstance(snap_gp, dict) and snap_gp:
                gp = dict(snap_gp)
        except Exception:
            pass

    cfg_perf = "auto"
    try:
        perf_obj = elo_config.get_config().get("performance") or {}
        cfg_perf = str(perf_obj.get("mode") or "auto").strip().lower()
    except Exception:
        pass

    gpu_label = str(gp.get("gpuLabel") or gp.get("gpu_label") or "").strip()
    tier = str(gp.get("resolvedTier") or gp.get("resolved_tier") or gp.get("tier") or "").strip().lower()
    requested_mode = str(gp.get("requestedMode") or gp.get("requested_mode") or cfg_perf or "auto").strip().lower()
    blur_mode = str(gp.get("blurMode") or gp.get("blur_mode") or "").strip().lower()
    is_integrated = bool(gp.get("isIntegratedOrSoftwareGpu") or gp.get("is_integrated"))

    low_gpu = gpu_label.lower()
    is_software = any(tok in low_gpu for tok in ("swiftshader", "llvmpipe", "software", "microsoft basic render"))
    if not is_integrated and low_gpu:
        has_dedicated = any(tok in low_gpu for tok in ("rtx", "gtx", "radeon rx", "arc a", "arc b"))
        if not has_dedicated and any(tok in low_gpu for tok in ("intel", "hd graphics", "uhd graphics", "iris", "radeon(tm) graphics", "vega")):
            is_integrated = True

    if tier == "high":
        quality_label = "Qualidade Máxima"
    elif tier == "balanced" and blur_mode == "soft":
        quality_label = "Equilibrado (Gráficos Suaves)"
    elif tier == "balanced":
        quality_label = "Equilibrado"
    elif tier == "lite":
        quality_label = "Modo Leve (PC Fraco)"
    else:
        quality_label = "Automático (aguardando WebGL)"

    blur_desc = (
        "blur desligado"
        if blur_mode == "off"
        else ("transparência suave sem blur pesado" if blur_mode == "soft" else ("blur completo" if blur_mode == "full" else ""))
    )

    detail = (
        f"Qualidade ativa no ULTRON: {quality_label} (configurado: {requested_mode})"
        f" | GPU: {gpu_label or 'Aguardando telemetria da janela 3D'}"
        f"{(' | Efeitos: ' + blur_desc) if blur_desc else ''}."
    )

    if is_software:
        return _make_check(
            "gpu_and_quality",
            "Placa de Vídeo (GPU) & Qualidade Ativa",
            "warning",
            detail,
            likely_cause="Renderização 3D por software detectada; efeitos WebGL e blur consomem mais CPU.",
            fix_steps=[
                "Atualize os drivers de vídeo do Windows ou ative aceleração por hardware.",
                "Mantenha Perfil Gráfico em 'Modo Leve' ou 'Automático' no Painel de Controle > Geral.",
            ],
            panel_tab="general",
            panel_highlight="setting-performance-mode",
        )

    if is_integrated and requested_mode == "high":
        return _make_check(
            "gpu_and_quality",
            "Placa de Vídeo (GPU) & Qualidade Ativa",
            "warning",
            detail,
            likely_cause="Modo 'Qualidade Máxima' foi forçado manualmente em GPU integrada, o que pode causar engasgos.",
            fix_steps=[
                "Volte o Perfil Gráfico do Orbe para 'Automático' no Painel de Controle > Geral para suavizar partículas e transparência.",
            ],
            panel_tab="general",
            panel_highlight="setting-performance-mode",
        )

    if is_integrated and tier == "lite":
        return _make_check(
            "gpu_and_quality",
            "Placa de Vídeo (GPU) & Qualidade Ativa",
            "warning",
            detail,
            likely_cause="GPU integrada antiga ou básica detectada; o ULTRON adaptou automaticamente efeitos e blur para Modo Leve.",
            fix_steps=[
                "Mantenha o Perfil Gráfico em 'Automático' ou 'Modo Leve' para priorizar fluidez.",
            ],
            panel_tab="general",
            panel_highlight="setting-performance-mode",
        )

    return _make_check(
        "gpu_and_quality",
        "Placa de Vídeo (GPU) & Qualidade Ativa",
        "ok",
        detail,
        panel_tab="general",
        panel_highlight="setting-performance-mode",
    )


def run_doctor(
    include_network: bool = True,
    save_report: bool = True,
    error_context: str = "",
    graphics_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Executa diagnóstico completo do ULTRON e gera prompt em Markdown sanitizado."""
    extra_secrets = _collect_known_secrets()
    checks: list[dict[str, Any]] = [
        _check_api_keys(),
        _check_config_and_storage(),
        _check_permissions(),
        _check_allowed_paths(),
        _check_location(),
        _check_dns_and_network(include_network=include_network),
        _check_browser_runtime(),
        _check_mcp_servers(),
        _check_microphone_audio_health(),
        _check_system_memory_and_cpu(),
        _check_gpu_and_graphics_quality(graphics_profile=graphics_profile),
    ]
    log_check, recent_errors, log_analysis = _scan_recent_logs(extra_secrets)
    checks.append(log_check)
    checks.append(_check_google_provider_health(recent_errors, error_context=error_context, log_analysis=log_analysis))

    primary_origin, agent_briefing, solutions, engine_integrity = _classify_origin_and_solutions(
        checks,
        error_context=error_context,
        log_analysis=log_analysis,
    )

    critical_count = sum(1 for c in checks if c["status"] == "critical")
    warning_count = sum(1 for c in checks if c["status"] == "warning")
    ok_count = sum(1 for c in checks if c["status"] == "ok")
    overall = "critical" if critical_count > 0 else ("warning" if warning_count > 0 else "ok")

    data_dir = get_data_dir()
    now_bsb = datetime.now(BRASILIA_TZ)
    generated_at_iso = now_bsb.isoformat()
    generated_at_formatted = now_bsb.strftime("%d/%m/%Y às %H:%M:%S (Horário de Brasília)")
    report: dict[str, Any] = {
        "ok": True,
        "generated_at": generated_at_iso,
        "generated_at_formatted": generated_at_formatted,
        "primary_origin": primary_origin,
        "agent_briefing": redact_secrets(agent_briefing, extra_secrets),
        "engine_integrity": engine_integrity,
        "log_analysis": log_analysis,
        "solutions": solutions,
        "architecture_map": _ELO_ARCHITECTURE_MAP,
        "summary": {
            "overall_status": overall,
            "critical": critical_count,
            "warning": warning_count,
            "ok": ok_count,
            "total": len(checks),
        },
        "environment": {
            "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
            "python": sys.version.split()[0],
            "data_dir": str(data_dir),
            "config_path": str(elo_config.CONFIG_PATH),
        },
        "checks": checks,
        "recent_errors": recent_errors,
        "report_path": "",
        "desktop_report_path": "",
        "markdown_prompt": "",
    }

    md = _build_markdown_prompt(report, recent_errors, extra_secrets)
    report["markdown_prompt"] = md

    if save_report:
        reports_dir = data_dir / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        latest_path = reports_dir / "elo_doctor_report.md"
        latest_path.write_text(md, encoding="utf-8")
        report["report_path"] = str(latest_path)

        # O relatório já está salvo em data_dir/reports/elo_doctor_report.md (acima).
        # Não grava na Área de Trabalho; espelha apenas na pasta temporária do Windows.
        try:
            temp_path = _temp_ultron_dir("doctor") / "ULTRON_DOCTOR_RELATORIO.md"
            temp_path.parent.mkdir(parents=True, exist_ok=True)
            temp_path.write_text(md, encoding="utf-8")
            report["desktop_report_path"] = str(temp_path)
        except Exception:
            pass

    return report


def get_latest_report() -> dict[str, Any] | None:
    latest_path = get_data_dir() / "reports" / "elo_doctor_report.md"
    if not latest_path.is_file():
        return None
    md = redact_secrets(latest_path.read_text(encoding="utf-8", errors="replace"), _collect_known_secrets())
    return {
        "ok": True,
        "report_path": str(latest_path),
        "markdown_prompt": md,
    }


def record_engine_incident(
    component: str,
    error_message: str,
    exc: Exception | None = None,
    stack_trace: str | None = None,
    context: dict[str, Any] | None = None,
) -> Path | None:
    """Registra uma falha técnica do motor do ULTRON e gera/atualiza o arquivo de autodiagnóstico no Desktop."""
    import datetime
    import traceback
    import threading

    st = stack_trace or ""
    if not st and exc:
        st = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    elif not st:
        st = traceback.format_exc()
        if "NoneType: None" in st:
            st = f"Erro capturado: {error_message}"

    now_iso = datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S")

    # Diagnóstico da causa raiz
    root_cause = "Falha interna no motor de execução de ferramentas."
    resolution_suggestion = "Verificar integridade dos módulos e recarregar dependências."
    if "cannot access free variable" in error_message or "UnboundLocalError" in str(type(exc)):
        root_cause = f"O sistema tentou acessar um módulo ou variável em escopo aninhado sem atribuição prévia no contexto de '{component}'."
        resolution_suggestion = "Garantir escopo local estrito ou importação explícita do módulo no início da função executora."
    elif "rate_limit" in error_message.lower() or "quota" in error_message.lower():
        root_cause = "Esgotamento temporário da cota da API Google Gemini ou sobrecarga de requisições."
        resolution_suggestion = "Aguardar a renovação da cota ou alternar para chave secundária no Painel de Controle."

    md_content = f"""# Relatório Técnico: Falha de Execução e Autodiagnóstico do Motor

**Data do Incidente:** {now_iso}  
**Componente Afetado:** `{component}`  
**Status do Sistema:** Falha interceptada pelo Autodiagnóstico e protegida

---

## Detalhes do Erro

Durante a execução da rotina ou ferramenta `{component}`, o motor do ULTRON encontrou a seguinte exceção:

```text
{error_message}
```

---

## Stack Trace Completo (Rastreamento da Pilha)

```text
{st.strip()}
```

---

## Causa Raiz Identificada

{root_cause}

---

## Sugestão de Melhoria e Resolução do Autodiagnóstico

1. **Correção de Escopo e Dependências:** {resolution_suggestion}
2. **Health Check Preventivo:** Realizar validação de carregamento antes de executar comandos críticos de `{component}`.
3. **Resiliência do ULTRON Doctor:** Incidente catalogado nos relatórios internos do sistema.
"""

    saved_path = None
    try:
        # Não grava na Área de Trabalho; espelha apenas na pasta temporária do Windows.
        target_md = _temp_ultron_dir("doctor") / "Relatorio_Erro_Motor_ULTRON.md"
        target_md.parent.mkdir(parents=True, exist_ok=True)
        target_md.write_text(md_content, encoding="utf-8")
        saved_path = target_md
    except Exception:
        pass

    try:
        reports_dir = get_data_dir() / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        (reports_dir / "latest_engine_incident.md").write_text(md_content, encoding="utf-8")
    except Exception:
        pass

    try:
        threading.Thread(
            target=run_doctor,
            kwargs={"include_network": False, "save_report": True},
            daemon=True,
            name="elo-doctor-auto-incident",
        ).start()
    except Exception:
        pass

    return saved_path

