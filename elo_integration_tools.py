"""Adaptadores de consulta externa e do gateway Telegram."""


def consult_external_reasoning(task: str) -> str:
    from elo_reasoning import consult
    from secret_store import read_secrets

    try:
        settings = read_secrets().get("reasoning", {})
    except RuntimeError:
        settings = {}
    return consult(task, settings)


def configure_telegram(token: str, allowed_user_ids: str) -> str:
    import elo_config

    if elo_config._read_config_json().get("permissions", {}).get("internet") is not True:
        return "Erro: habilite a permissão de internet nas configurações antes de configurar o Telegram."
    ids = [int(x.strip()) for x in allowed_user_ids.split(",") if x.strip().isdigit() and int(x.strip()) > 0]
    if not token or not ids:
        return "Erro: informe o token e ao menos um ID de usuário autorizado."
    import elo_telegram_bot

    elo_telegram_bot.configure(token, ids)
    return f"Gateway Telegram configurado com {len(ids)} remetente(s) autorizado(s)."


def start_telegram_gateway() -> str:
    import elo_config

    if elo_config._read_config_json().get("permissions", {}).get("internet") is not True:
        return "Erro: habilite a permissão de internet nas configurações."
    import elo_telegram_bot

    ok = elo_telegram_bot.start_service()
    if ok:
        return "Gateway Telegram iniciado em segundo plano."
    return "Não foi possível iniciar o gateway Telegram. Verifique se o token está configurado."


def stop_telegram_gateway() -> str:
    import elo_telegram_bot

    elo_telegram_bot.stop_service()
    return "Gateway Telegram parado."


def get_telegram_gateway_status() -> str:
    import elo_telegram_bot
    import elo_process_watchdog

    services = elo_process_watchdog.get_background_services()
    tg = [s for s in services if s["name"] == "telegram-gateway"]
    token_ok = bool(elo_telegram_bot._credentials()[0])
    if tg:
        return f"Gateway Telegram: {tg[0]['status']} (token configurado: {'sim' if token_ok else 'não'})."
    return f"Gateway Telegram: não iniciado (token configurado: {'sim' if token_ok else 'não'})."
