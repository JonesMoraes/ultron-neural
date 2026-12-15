"""Opt-in standalone daemon for low-frequency proactive checks and approvals."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
import urllib.request
from typing import Any

from elo_checkpoints import ApprovalCheckpoint, ApprovalCheckpointStore
from elo_heartbeat import HeartbeatState, collect_snapshot, heartbeat_loop, run_heartbeat
from elo_quota_sentinel import AutonomousQuotaSentinel, ModelSpec
from elo_telegram_bot import ApprovalTelegramGateway, _credentials
from tool_policy import RiskLevel, check_tool, evaluate_autonomous_tool

_LOG = logging.getLogger('ultron.daemon24h')


class MultiChannelNotifier:
    def __init__(self, channels: list[Any]):
        self.channels = [channel for channel in channels if channel is not None]

    async def _broadcast(self, method: str, *args) -> None:
        if not self.channels:
            raise RuntimeError('Nenhum canal de aprovação está configurado.')
        results = await asyncio.gather(
            *(getattr(channel, method)(*args) for channel in self.channels),
            return_exceptions=True,
        )
        if all(isinstance(result, BaseException) for result in results):
            raise RuntimeError('Nenhum canal conseguiu enviar a mensagem de aprovação.') from results[0]
        for result in results:
            if isinstance(result, BaseException):
                _LOG.warning('Um canal de notificação falhou (%s).', type(result).__name__)

    async def send_approval_request(self, checkpoint: ApprovalCheckpoint) -> None:
        await self._broadcast('send_approval_request', checkpoint)

    async def send_notification(self, message: str) -> None:
        await self._broadcast('send_notification', message)


def _estimate_tokens(text: str) -> int:
    return max(1, (len(text.encode('utf-8')) + 2) // 3)


def _ollama_generate(model: str, prompt: str) -> tuple[str, int, int]:
    base_url = os.environ.get('OLLAMA_HOST', 'http://localhost:11434').rstrip('/')
    payload = json.dumps({
        'model': model, 'prompt': prompt, 'format': 'json', 'stream': False,
        'options': {'num_predict': 800},
    }).encode('utf-8')
    request = urllib.request.Request(
        base_url + '/api/generate', data=payload,
        headers={'Content-Type': 'application/json'}, method='POST',
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        raw = response.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError('Resposta Ollama acima do limite.')
    data = json.loads(raw.decode('utf-8'))
    text = str(data.get('response') or '')
    return text, int(data.get('prompt_eval_count') or _estimate_tokens(prompt)), int(data.get('eval_count') or _estimate_tokens(text))


def _gemini_generate(model: str, prompt: str) -> tuple[str, int, int]:
    import elo_config
    from google import genai
    from google.genai import types

    _key_name, api_key = elo_config.get_active_api_key()
    if not api_key:
        raise RuntimeError('Configure uma chave Gemini pelo Painel de Controle.')
    client = genai.Client(api_key=api_key, http_options={'api_version': 'v1beta'})
    try:
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type='application/json', max_output_tokens=800),
        )
        text = str(getattr(response, 'text', '') or '')
        usage = getattr(response, 'usage_metadata', None)
        input_tokens = int(getattr(usage, 'prompt_token_count', 0) or _estimate_tokens(prompt))
        output_tokens = int(getattr(usage, 'candidates_token_count', 0) or _estimate_tokens(text))
        return text, input_tokens, output_tokens
    finally:
        client.close()


async def _generate_json(spec: ModelSpec, prompt: str):
    if spec.provider == 'ollama':
        return await asyncio.to_thread(_ollama_generate, spec.model_name, prompt)
    if spec.provider == 'gemini':
        return await asyncio.to_thread(_gemini_generate, spec.model_name, prompt)
    raise ValueError(f'Provedor desconhecido: {spec.provider}')


async def _triage_call(spec: ModelSpec, snapshot: dict[str, Any]):
    prompt = (
        'Faça uma triagem de baixo custo sobre os dados locais abaixo. Responda somente JSON com '
        'acao_necessaria (boolean), prioridade (baixa|media|alta) e resumo (string). '
        'Não invente ações. Use false se não houver algo que precise de atenção humana. Dados:\n'
        + json.dumps(snapshot, ensure_ascii=False, separators=(',', ':'))[:12000]
    )
    return await _generate_json(spec, prompt)


async def _plan_call(spec: ModelSpec, triage: dict[str, Any], snapshot: dict[str, Any]):
    prompt = (
        'Crie uma proposta de notificação para o usuário sobre o item abaixo. Não execute ferramentas. '
        'Responda somente JSON com tool_name="notify_user", args={"message":"..."} e summary. '
        'Mantenha a mensagem objetiva e em português brasileiro.\n'
        + json.dumps({'triage': triage, 'snapshot': snapshot}, ensure_ascii=False, separators=(',', ':'))[:12000]
    )
    return await _generate_json(spec, prompt)


async def execute_approved_checkpoint(
    checkpoint: ApprovalCheckpoint,
    notifier: MultiChannelNotifier,
    action_handlers: dict[str, Any] | None = None,
) -> str:
    risk = evaluate_autonomous_tool(checkpoint.tool_name, checkpoint.args)
    if risk is RiskLevel.BLOCKED:
        raise PermissionError('A ferramenta está bloqueada para o modo autônomo.')
    if checkpoint.tool_name == 'notify_user':
        message = str(checkpoint.args.get('message') or '').strip()
        if not message or len(message) > 3000:
            raise ValueError('A notificação precisa conter até 3000 caracteres.')
        await notifier.send_notification(message)
        return 'Notificação enviada.'
    policy_error = check_tool(checkpoint.tool_name)
    if policy_error:
        raise PermissionError(policy_error)
    handler = (action_handlers or {}).get(checkpoint.tool_name)
    if handler is not None:
        result = await handler(**checkpoint.args)
        return str(result or 'Concluído.')[:1800]
    import elo_tools
    function = elo_tools.TOOL_REGISTRY.get(checkpoint.tool_name)
    if function is None or checkpoint.tool_name.startswith('mcp_'):
        raise LookupError('A ferramenta não está registrada para execução local aprovada.')
    if asyncio.iscoroutinefunction(function):
        result = await function(**checkpoint.args)
    else:
        result = await asyncio.to_thread(function, **checkpoint.args)
        if asyncio.iscoroutine(result):
            result = await result
    return str(result or 'Concluído.')[:1800]


def _read_settings() -> dict[str, Any]:
    token, allowed = _credentials()
    raw_allowed = os.environ.get('TELEGRAM_ALLOWED_USER_ID', '').strip()
    if raw_allowed:
        try:
            allowed = {int(item.strip()) for item in raw_allowed.split(',') if int(item.strip()) > 0}
        except ValueError:
            raise ValueError('TELEGRAM_ALLOWED_USER_ID precisa conter IDs numéricos separados por vírgula.') from None
    return {
        'token': os.environ.get('TELEGRAM_BOT_TOKEN', '').strip() or token,
        'allowed': allowed,
        'interval_minutes': int(os.environ.get('ELO_HEARTBEAT_MINUTES', '15')),
        'daily_cap': int(os.environ.get('ELO_AUTONOMOUS_DAILY_CAP', '300000')),
        'quiet_start': int(os.environ.get('ELO_HEARTBEAT_QUIET_START', '0')),
        'quiet_end': int(os.environ.get('ELO_HEARTBEAT_QUIET_END', '7')),
    }


async def main() -> None:
    settings = _read_settings()
    if not settings['token'] or not settings['allowed']:
        raise RuntimeError('Configure o bot e a allowlist Telegram no cofre do ULTRON ou no ambiente do serviço.')
    if settings['daily_cap'] < 0 or settings['interval_minutes'] < 1:
        raise ValueError('Cota e intervalo do heartbeat precisam ser valores positivos.')
    if not 0 <= settings['quiet_start'] <= 23 or not 0 <= settings['quiet_end'] <= 23:
        raise ValueError('O início e o fim do horário de silêncio precisam estar entre 0 e 23.')
    import elo_config
    if elo_config._read_config_json().get('permissions', {}).get('internet') is not True:
        raise PermissionError('Habilite a permissão internet nas configurações antes de iniciar os canais do daemon.')

    checkpoints = ApprovalCheckpointStore()
    quota = AutonomousQuotaSentinel(daily_autonomous_token_cap=settings['daily_cap'])
    telegram = ApprovalTelegramGateway(settings['token'], settings['allowed'], checkpoints, quota,
        lambda checkpoint: execute_approved_checkpoint(checkpoint, notifier, action_handlers))
    channels: list[Any] = [telegram]
    web_app = None
    web_server = None
    web_task = None
    bridges = []

    whatsapp_values = {
        'api_url': os.environ.get('EVOLUTION_API_URL', '').strip(),
        'api_key': os.environ.get('EVOLUTION_API_KEY', '').strip(),
        'instance_name': os.environ.get('EVOLUTION_INSTANCE', '').strip(),
        'allowed_number': os.environ.get('WHATSAPP_ALLOWED_NUM', '').strip(),
        'webhook_secret': os.environ.get('EVOLUTION_WEBHOOK_SECRET', '').strip(),
    }
    meta_values = {
        'page_access_token': os.environ.get('META_PAGE_ACCESS_TOKEN', '').strip(),
        'page_id': os.environ.get('META_PAGE_ID', '').strip(),
        'ig_user_id': os.environ.get('META_IG_USER_ID', '').strip(),
        'verify_token': os.environ.get('META_WEBHOOK_VERIFY_TOKEN', '').strip(),
        'app_secret': os.environ.get('META_APP_SECRET', '').strip(),
    }
    if any(whatsapp_values.values()) and not all(whatsapp_values.values()):
        raise RuntimeError('Configure todas as variáveis EVOLUTION_* e WHATSAPP_ALLOWED_NUM ou nenhuma.')
    if any(meta_values.values()) and not all(
        meta_values[key] for key in ('page_access_token', 'page_id', 'verify_token', 'app_secret')
    ):
        raise RuntimeError('Configure META_PAGE_ACCESS_TOKEN, META_PAGE_ID, META_WEBHOOK_VERIFY_TOKEN e META_APP_SECRET.')
    if any(whatsapp_values.values()):
        from elo_whatsapp_bridge import EvolutionWhatsAppBridge
        whatsapp = EvolutionWhatsAppBridge(
            **whatsapp_values,
            on_decision=lambda ident, approve: _handle_remote_decision(
                ident, approve, checkpoints, notifier, action_handlers,
            ),
            status_text=lambda: _format_status(quota, checkpoints),
        )
        channels.append(whatsapp)
        bridges.append(whatsapp)

    meta_bridge = None
    action_handlers: dict[str, Any] = {}
    if any(meta_values.values()):
        from elo_heartbeat import parse_json_object
        from elo_meta_bridge import MetaSocialBridge

        async def on_meta_incoming(platform: str, event_type: str, sender_id: str, target_id: str, text: str) -> None:
            if not quota.can_spend('triage'):
                _LOG.warning('Mensagem Meta ignorada: orçamento diário de triagem indisponível.')
                return
            prompt = (
                'Escreva um rascunho curto e educado de resposta em português brasileiro para esta mensagem. '
                'Responda somente JSON com a chave reply (string); não publique nem envie nada. '
                + json.dumps({'platform': platform, 'type': event_type, 'text': text[:1500]}, ensure_ascii=False)
            )
            raw = await quota.execute_with_fallback(
                'triage', lambda spec: _generate_json(spec, prompt),
                estimated_tokens=len(prompt.encode('utf-8')) + 800,
            )
            draft = str(parse_json_object(raw).get('reply') or '').strip()[:1000]
            if not draft:
                return
            if event_type == 'dm':
                tool_name = 'meta_send_dm'
                args = {'platform': platform, 'recipient_id': sender_id, 'text': draft}
            else:
                tool_name = 'meta_reply_comment'
                args = {'platform': platform, 'comment_id': target_id, 'text': draft}
            checkpoint = checkpoints.save_pending(tool_name, args, f'Rascunho de resposta Meta: {text[:240]}')
            await notifier.send_approval_request(checkpoint)

        meta_bridge = MetaSocialBridge(
            **meta_values,
            on_incoming=on_meta_incoming,
            api_version=os.environ.get('META_GRAPH_API_VERSION', 'v27.0'),
        )
        bridges.append(meta_bridge)

        async def meta_send_dm(**args):
            return await meta_bridge.send_dm(**args)

        async def meta_reply_comment(**args):
            return await meta_bridge.reply_comment(**args)

        async def meta_publish_post(platform: str, message: str = '', link: str | None = None,
                                    image_url: str = '', caption: str = ''):
            if platform == 'facebook':
                return await meta_bridge.publish_facebook_post(message, link)
            if platform == 'instagram':
                return await meta_bridge.publish_instagram_photo(image_url, caption)
            raise ValueError('Plataforma Meta inválida.')

        action_handlers.update({
            'meta_send_dm': meta_send_dm,
            'meta_reply_comment': meta_reply_comment,
            'meta_publish_post': meta_publish_post,
        })

    notifier = MultiChannelNotifier(channels)
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    def request_stop(*_args) -> None:
        loop.call_soon_threadsafe(stop_event.set)

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, request_stop)
        except (NotImplementedError, RuntimeError, ValueError):
            try:
                signal.signal(sig, request_stop)
            except (OSError, ValueError):
                pass

    task = None
    try:
        await telegram.start()
        if bridges:
            from fastapi import FastAPI
            import uvicorn
            web_app = FastAPI(title='ULTRON 24h webhooks')
            for bridge in bridges:
                web_app.include_router(bridge.router)
            host = os.environ.get('ELO_WEBHOOK_HOST', '127.0.0.1').strip() or '127.0.0.1'
            port = int(os.environ.get('ELO_WEBHOOK_PORT', '18768'))
            config = uvicorn.Config(web_app, host=host, port=port, log_level='warning')
            web_server = uvicorn.Server(config)
            web_task = asyncio.create_task(web_server.serve(), name='ultron-webhooks')

        state = HeartbeatState.load()

        async def cycle():
            snapshot = await asyncio.to_thread(collect_snapshot)
            return await run_heartbeat(
                state=state, snapshot=snapshot, quota_sentinel=quota,
                triage_call=_triage_call, plan_call=_plan_call,
                checkpoints=checkpoints, notifier=notifier,
                executor=lambda tool, args: _execute_plan_tool(tool, args, notifier),
            )

        task = asyncio.create_task(heartbeat_loop(
            stop_event, cycle, interval_minutes=settings['interval_minutes'],
            quiet_start_hour=settings['quiet_start'], quiet_end_hour=settings['quiet_end'],
        ), name='ultron-heartbeat')
        _LOG.info('Daemon ULTRON 24h iniciado; modelos detectados: %s', [
            f'{model.tier}:{model.provider}/{model.model_name}' for model in quota.models
        ])
        await stop_event.wait()
    finally:
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        if web_server is not None:
            web_server.should_exit = True
        if web_task is not None:
            await asyncio.gather(web_task, return_exceptions=True)
        await telegram.stop()
        for bridge in bridges:
            await bridge.close()
        _LOG.info('Daemon ULTRON 24h encerrado.')


async def _execute_plan_tool(tool_name: str, args: dict[str, Any], notifier: MultiChannelNotifier,
                             action_handlers: dict[str, Any] | None = None) -> Any:
    if tool_name == 'notify_user':
        return await execute_approved_checkpoint(
            ApprovalCheckpoint('', tool_name, args, str(args.get('message') or ''), 'approved', 0, 0), notifier,
        )
    policy_error = check_tool(tool_name)
    if policy_error:
        raise PermissionError(policy_error)
    handler = (action_handlers or {}).get(tool_name)
    if handler is not None:
        return await handler(**args)
    import elo_tools
    function = elo_tools.TOOL_REGISTRY.get(tool_name)
    if function is None or tool_name.startswith('mcp_'):
        raise LookupError('A ferramenta não está registrada para execução local.')
    if asyncio.iscoroutinefunction(function):
        return await function(**args)
    result = await asyncio.to_thread(function, **args)
    return await result if asyncio.iscoroutine(result) else result


def _format_status(quota: AutonomousQuotaSentinel, checkpoints: ApprovalCheckpointStore) -> str:
    summary = quota.daily_summary()
    pending = checkpoints.list_pending()
    models = '\n'.join(
        f'• {model.tier}: {model.provider}/{model.model_name}'
        for model in quota.models
    ) or 'Nenhum modelo disponível.'
    pending_text = '\n'.join(f'• {item.id}: {item.tool_name} — {item.summary[:100]}' for item in pending[:5])
    return (
        f"ULTRON 24h · {summary['date']}\n"
        f"Cota nuvem: {summary['cloud_tokens_used']:,}/{summary['cloud_token_cap']:,} "
        f"({summary['remaining_pct']}% restante)\nModelos:\n{models}\n"
        f"Pendentes ({len(pending)}):\n{pending_text or 'nenhum'}"
    )[:3800]


async def _handle_remote_decision(
    checkpoint_id: str,
    approve: bool,
    checkpoints: ApprovalCheckpointStore,
    notifier: MultiChannelNotifier,
    action_handlers: dict[str, Any],
) -> str:
    checkpoint = checkpoints.decide(checkpoint_id, 'approved' if approve else 'rejected')
    if checkpoint is None:
        old = checkpoints.get(checkpoint_id)
        return f'Checkpoint {checkpoint_id} expirou ou já foi processado ({old.status if old else "não encontrado"}).'
    if not approve:
        return f'Ação recusada: {checkpoint.summary[:250]}'
    try:
        return await execute_approved_checkpoint(checkpoint, notifier, action_handlers)
    except Exception as exc:
        _LOG.warning('Ação aprovada falhou (%s).', type(exc).__name__)
        return f'Falha na execução de {checkpoint.id}; confira os logs locais.'


if __name__ == '__main__':
    logging.basicConfig(level=os.environ.get('ELO_LOG_LEVEL', 'INFO').upper(),
                        format='%(asctime)s [%(levelname)s] %(name)s: %(message)s')
    asyncio.run(main())
