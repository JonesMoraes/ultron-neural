"""Gateway opcional Telegram para o pipeline de chat do ULTRON.

Credenciais e remetentes autorizados residem exclusivamente no cofre secreto local.
O serviço fica desabilitado quando não há token ou lista explícita de remetentes.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import tempfile
import threading
from pathlib import Path
from typing import Any
logger = logging.getLogger(__name__)
_MAX_VOICE_BYTES = 18 * 1024 * 1024
_service_thread: threading.Thread | None = None
_stop_event: threading.Event | None = None
_lock = threading.RLock()
_bot_app: Any = None


def configure(token: str, allowed_user_ids: list[int]) -> None:
    """Salva token e allowlist no cofre local criptografado."""
    clean_token = str(token or '').strip()
    ids = sorted({int(value) for value in allowed_user_ids if int(value) > 0})
    if not clean_token or len(clean_token) > 300 or not ids:
        raise ValueError('Informe token e ao menos um ID Telegram autorizado.')
    from secret_store import read_secrets, write_secrets
    secrets = read_secrets()
    secrets['telegram_bot_token'] = clean_token
    secrets['telegram_allowed_user_ids'] = ids
    write_secrets(secrets)


def _credentials() -> tuple[str, set[int]]:
    from secret_store import read_secrets
    secrets = read_secrets()
    token = str(secrets.get('telegram_bot_token') or '').strip()
    raw_ids = secrets.get('telegram_allowed_user_ids', [])
    if not isinstance(raw_ids, list):
        raw_ids = []
    allowed: set[int] = set()
    for value in raw_ids:
        try:
            user_id = int(value)
            if user_id > 0:
                allowed.add(user_id)
        except (TypeError, ValueError):
            continue
    return token, allowed


def is_authorized(user_id: int | None, allowed_ids: set[int]) -> bool:
    return user_id is not None and int(user_id) > 0 and int(user_id) in allowed_ids


def handle_agent_control_command(command: str, user_id: int, allowed_ids: set[int]) -> str:
    """Handle allowlisted human controls for the 24-hour agent."""
    if not is_authorized(user_id, allowed_ids):
        raise PermissionError('Este usuário não está autorizado a controlar o agente.')
    parts = str(command or '').strip().split(maxsplit=1)
    if not parts:
        return 'Comando vazio. Use /status, /pause, /resume, /pending, /approve ID, /reject ID ou /cancel ID.'
    action = parts[0].lstrip('/').split('@', 1)[0].lower()
    argument = parts[1].strip() if len(parts) > 1 else ''
    actor = f'telegram:{int(user_id)}'
    import elo_agent_runtime as runtime

    if action == 'pause':
        runtime.pause(actor, argument)
        return 'Agente pausado. Nenhuma nova tarefa aprovada será iniciada.'
    if action == 'resume':
        runtime.resume(actor)
        return 'Agente retomado.'
    if action == 'status':
        state = runtime.status()
        counts = ', '.join(f'{key}: {value}' for key, value in sorted(state['checkpoints'].items())) or 'sem tarefas'
        mode = 'dry-run ativo' if state['dry_run'] else 'dry-run desligado'
        paused = f"pausado ({state['reason']})" if state['paused'] and state['reason'] else ('pausado' if state['paused'] else 'ativo')
        return f'Agente 24h: {paused}; {mode}. Checkpoints: {counts}.'
    if action == 'pending':
        items = runtime.list_checkpoints(('pending',), limit=10)
        if not items:
            return 'Não há checkpoints aguardando aprovação.'
        blocks = []
        for item in items:
            blocks.append(
                f"ID: {item['id']}\nCanal: {item['source']}\nDestinatário: {item['recipient']}\n"
                f"Mensagem exata:\n{item['content']}\nAprovar: /approve {item['id']} | Rejeitar: /reject {item['id']}"
            )
        return '\n\n'.join(blocks)
    if action in {'approve', 'reject'}:
        if not argument or len(argument.split()) != 1:
            return f'Use /{action} ID.'
        if action == 'approve':
            item = runtime.approve_checkpoint(argument, actor)
            return f"Checkpoint {item['id']} aprovado e registrado na fila."
        item = runtime.reject_checkpoint(argument, actor)
        return f"Checkpoint {item['id']} rejeitado."
    if action == 'cancel':
        if not argument or len(argument.split()) != 1:
            return 'Use /cancel ID.'
        item = runtime.cancel_checkpoint(argument, actor)
        return f"Checkpoint {item['id']} cancelado."
    return 'Comando indisponível. Use /status, /pause, /resume, /pending, /approve ID, /reject ID ou /cancel ID.'


def handle_text_message(text: str, persona: str = 'elo') -> str:
    """Routeia texto pelo mesmo GeminiTextChat usado pela API local."""
    clean = str(text or '').strip()
    if not clean:
        return 'Envie uma mensagem de texto.'
    import ws_server
    chat = ws_server._get_gemini_chat('jinx' if persona == 'jinx' else 'elo')
    return chat.ask(clean)


def _transcribe_voice(audio: bytes, mime_type: str = 'audio/ogg') -> str:
    """Transcreve áudio com o primeiro modelo da cadeia textual suportada."""
    if not audio or len(audio) > _MAX_VOICE_BYTES:
        raise ValueError('Áudio vazio ou acima do limite permitido.')
    import chatbot_gemini_text
    from google.genai import types
    import elo_config
    _, key = elo_config.get_active_api_key()
    if not key:
        raise RuntimeError('Configure uma chave Gemini no ULTRON antes de usar voz.')
    client = chatbot_gemini_text.genai.Client(
        http_options=chatbot_gemini_text._chat_http_options(), api_key=key
    )
    try:
        chain = chatbot_gemini_text._build_text_model_chain()
        response = client.models.generate_content(
            model=chain[0],
            contents=[
                types.Part.from_bytes(data=audio, mime_type=mime_type),
                'Transcreva fielmente o áudio em português brasileiro. Retorne somente as palavras faladas.',
            ],
        )
        return str(getattr(response, 'text', '') or '').strip()
    finally:
        client.close()


def _synthesize_local_wav(text: str) -> bytes | None:
    """Gera TTS local via SAPI/pyttsx3; ausência do mecanismo não bloqueia resposta textual."""
    clean = str(text or '').strip()[:3500]
    if not clean:
        return None
    try:
        import pyttsx3
        with tempfile.TemporaryDirectory(prefix='ultron-telegram-') as directory:
            target = Path(directory) / 'reply.wav'
            engine = pyttsx3.init()
            engine.save_to_file(clean, str(target))
            engine.runAndWait()
            engine.stop()
            return target.read_bytes() if target.is_file() else None
    except Exception as exc:
        logger.info('[telegram] TTS local indisponível (%s)', type(exc).__name__)
        return None


async def _run_bot(token: str, allowed: set[int], stop_event: threading.Event) -> None:
    try:
        from telegram import Update
        from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters
    except ImportError:
        logger.warning('[telegram] python-telegram-bot não instalado; serviço desativado.')
        return

    async def _authorized(update: Update) -> bool:
        user = update.effective_user
        return is_authorized(user.id if user else None, allowed)

    async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await _authorized(update):
            return
        await update.effective_message.reply_text('Gateway ULTRON ativo. Envie texto ou uma mensagem de voz. Use /jinx para alternar para a JINX.')

    async def jinx_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await _authorized(update):
            return
        context.user_data['persona'] = 'jinx'
        await update.effective_message.reply_text('JINX selecionada nesta conversa.')

    async def elo_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await _authorized(update):
            return
        context.user_data['persona'] = 'elo'
        await update.effective_message.reply_text('ULTRON selecionado nesta conversa.')

    async def agent_control_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user = update.effective_user
        message = update.effective_message
        try:
            reply = await asyncio.to_thread(
                handle_agent_control_command,
                message.text or '',
                user.id if user else 0,
                allowed,
            )
            for start in range(0, max(1, len(reply)), 4000):
                await message.reply_text(reply[start:start + 4000])
        except Exception as exc:
            logger.warning('[telegram] Comando do agente recusado (%s)', type(exc).__name__)
            await message.reply_text('Não consegui executar esse comando. Confira a autorização e o ID do checkpoint.')

    async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await _authorized(update):
            return
        message = update.effective_message
        try:
            reply = await asyncio.to_thread(handle_text_message, message.text or '', context.user_data.get('persona', 'elo'))
            for start in range(0, max(1, len(reply)), 4000):
                await message.reply_text(reply[start:start + 4000])
        except Exception as exc:
            logger.warning('[telegram] Falha ao processar mensagem (%s)', type(exc).__name__)
            await message.reply_text('Não consegui processar a mensagem agora. Confira a conexão e a configuração do ULTRON.')

    async def on_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not await _authorized(update):
            return
        message = update.effective_message
        try:
            voice = message.voice or message.audio
            if not voice or voice.file_size and voice.file_size > _MAX_VOICE_BYTES:
                await message.reply_text('O áudio excede o limite permitido.')
                return
            tg_file = await context.bot.get_file(voice.file_id)
            stream = io.BytesIO()
            await tg_file.download_to_memory(out=stream)
            transcript = await asyncio.to_thread(_transcribe_voice, stream.getvalue(), getattr(voice, 'mime_type', None) or 'audio/ogg')
            if not transcript:
                await message.reply_text('Não consegui entender o áudio. Tente enviar novamente.')
                return
            persona = context.user_data.get('persona', 'elo')
            answer = await asyncio.to_thread(handle_text_message, transcript, persona)
            await message.reply_text(f'Você: {transcript[:900]}')
            wav = await asyncio.to_thread(_synthesize_local_wav, answer)
            if wav:
                await message.reply_audio(audio=io.BytesIO(wav), filename='ultron-resposta.wav', caption=answer[:900])
            else:
                await message.reply_text(answer[:4000])
        except Exception as exc:
            logger.warning('[telegram] Falha no fluxo de voz (%s)', type(exc).__name__)
            await message.reply_text('Não consegui processar a mensagem de voz. Confira a chave Gemini e tente novamente.')

    application = Application.builder().token(token).build()
    global _bot_app
    _bot_app = application
    application.add_handler(CommandHandler('start', start_cmd))
    application.add_handler(CommandHandler('jinx', jinx_cmd))
    application.add_handler(CommandHandler('ultron', elo_cmd))
    for command_name in ('status', 'pause', 'resume', 'pending', 'approve', 'reject', 'cancel'):
        application.add_handler(CommandHandler(command_name, agent_control_cmd))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    application.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, on_voice))
    await application.initialize()
    await application.start()
    await application.updater.start_polling(drop_pending_updates=True)
    try:
        while not stop_event.wait(0.5):
            await asyncio.sleep(0.5)
    finally:
        await application.updater.stop()
        await application.stop()
        await application.shutdown()


def start_service() -> bool:
    """Inicia polling em thread gerenciada; sem credenciais ou allowlist falha fechado."""
    global _service_thread, _stop_event
    with _lock:
        if _service_thread and _service_thread.is_alive():
            return True
        try:
            import elo_config
            if elo_config._read_config_json().get('permissions', {}).get('internet') is not True:
                logger.info('[telegram] permissão de internet desativada; serviço não iniciado.')
                return False
        except Exception:
            return False
        token, allowed = _credentials()
        if not token or not allowed:
            logger.info('[telegram] não configurado; serviço não iniciado.')
            return False
        _stop_event = threading.Event()
        stop_event = _stop_event

        def runner() -> None:
            try:
                asyncio.run(_run_bot(token, allowed, stop_event))
            except Exception as exc:
                logger.warning('[telegram] Serviço encerrado (%s)', type(exc).__name__)

        _service_thread = threading.Thread(target=runner, name='telegram-gateway', daemon=True)
        _service_thread.start()
        # Registra no watchdog para encerramento limpo no shutdown do ULTRON
        try:
            import elo_process_watchdog
            elo_process_watchdog.register_background_service('telegram-gateway', stop_service)
        except Exception:
            pass
        return True


def stop_service(timeout: float = 5.0) -> None:
    global _service_thread, _stop_event, _bot_app
    with _lock:
        thread, event = _service_thread, _stop_event
        if event:
            event.set()
    if thread and thread is not threading.current_thread():
        thread.join(max(0.0, min(float(timeout), 15.0)))
    with _lock:
        if thread is _service_thread and (not thread or not thread.is_alive()):
            _service_thread = None
            _stop_event = None
            _bot_app = None


def _send_direct_message(user_id: int, text: str) -> None:
    """Envia uma mensagem direta para um ID Telegram (usa o bot ativo ou cria um temporário)."""
    import asyncio
    from telegram import Bot

    async def _send() -> None:
        nonlocal_bot = _bot_app
        if nonlocal_bot is not None and nonlocal_bot.bot is not None:
            try:
                await nonlocal_bot.bot.send_message(chat_id=user_id, text=text[:4000])
                return
            except Exception:
                pass
        # Fallback: cria um bot temporário apenas para envio
        token, _ = _credentials()
        if not token:
            return
        bot = Bot(token=token)
        try:
            await bot.send_message(chat_id=user_id, text=text[:4000])
        finally:
            try:
                await bot.close()
            except Exception:
                pass

    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.run_coroutine_threadsafe(_send(), loop)
        else:
            asyncio.run(_send())
    except Exception:
        pass


class ApprovalTelegramGateway:
    """Telegram polling application for autonomous approvals on the daemon event loop."""

    def __init__(self, token, allowed_user_ids, checkpoints, quota_sentinel, on_execute):
        self.token = str(token or '').strip()
        self.allowed_user_ids = {int(value) for value in allowed_user_ids if int(value) > 0}
        self.checkpoints = checkpoints
        self.quota_sentinel = quota_sentinel
        self.on_execute = on_execute
        self.app = None
        self._running = False

    def build_application(self):
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
        from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

        if not self.token or not self.allowed_user_ids:
            raise ValueError('Telegram exige token e allowlist de IDs numéricos.')
        application = Application.builder().token(self.token).build()

        async def status(update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
            user = update.effective_user
            message = update.effective_message
            if not is_authorized(user.id if user else None, self.allowed_user_ids) or message is None:
                return
            quota = self.quota_sentinel.daily_summary()
            pending = self.checkpoints.list_pending()
            triage = ', '.join(
                f"{item.provider}/{item.model_name}{' local' if item.is_local else ''}"
                for item in self.quota_sentinel.models if item.tier == 'triage'
            ) or 'nenhum'
            execution = ', '.join(
                f'{item.provider}/{item.model_name}'
                for item in self.quota_sentinel.models if item.tier == 'execution'
            ) or 'nenhum'
            lines = [
                f"ULTRON 24h · {quota['date']}",
                f"Cota nuvem: {quota['cloud_tokens_used']:,}/{quota['cloud_token_cap']:,} tokens ({quota['remaining_pct']}% restante)",
                f'Triagem: {triage}', f'Execução: {execution}',
                f'Checkpoints pendentes: {len(pending)}',
            ]
            for item in pending[:5]:
                lines.append(f'• {item.id} · {item.tool_name}: {item.summary[:100]}')
            await message.reply_text('\n'.join(lines)[:3800])

        async def decide(checkpoint_id: str, decision: str, update: Update, query=None) -> None:
            user = update.effective_user
            if not is_authorized(user.id if user else None, self.allowed_user_ids):
                if query:
                    await query.answer('Não autorizado.', show_alert=True)
                return
            if query:
                await query.answer()
            checkpoint = self.checkpoints.decide(checkpoint_id, decision)
            if checkpoint is None:
                old = self.checkpoints.get(checkpoint_id)
                status_text = 'expirou' if old and old.status == 'expired' else 'já foi processado ou não existe'
                response = f'O checkpoint {checkpoint_id} {status_text}.'
            elif decision == 'rejected':
                response = f'Ação recusada: {checkpoint.summary[:300]}'
            else:
                response = f'Ação aprovada: {checkpoint.tool_name}. Executando…'
                if query:
                    await query.edit_message_text(response)
                try:
                    result = await self.on_execute(checkpoint)
                    response = f'Concluído ({checkpoint.id}): {str(result or "OK")[:1800]}'
                except Exception as exc:
                    logger.warning('[telegram] Ação aprovada falhou (%s)', type(exc).__name__)
                    response = f'Falha ao executar ({checkpoint.id}). Confira os logs locais.'
            if query:
                await query.edit_message_text(response[:3800])
            elif update.effective_message:
                await update.effective_message.reply_text(response[:3800])

        async def approve_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            user = update.effective_user
            if not is_authorized(user.id if user else None, self.allowed_user_ids):
                return
            checkpoint_id = context.args[0] if context.args else ''
            if not checkpoint_id:
                await update.effective_message.reply_text('Uso: /aprovar <id>')
                return
            await decide(checkpoint_id, 'approved', update)

        async def reject_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
            user = update.effective_user
            if not is_authorized(user.id if user else None, self.allowed_user_ids):
                return
            checkpoint_id = context.args[0] if context.args else ''
            if not checkpoint_id:
                await update.effective_message.reply_text('Uso: /recusar <id>')
                return
            await decide(checkpoint_id, 'rejected', update)

        async def button(update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
            query = update.callback_query
            if not query or not query.data:
                return
            try:
                decision, checkpoint_id = query.data.split(':', 1)
            except ValueError:
                await query.answer('Pedido inválido.', show_alert=True)
                return
            if decision not in {'approved', 'rejected'}:
                await query.answer('Pedido inválido.', show_alert=True)
                return
            await decide(checkpoint_id, decision, update, query=query)

        async def start(update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
            user = update.effective_user
            if is_authorized(user.id if user else None, self.allowed_user_ids) and update.effective_message:
                await update.effective_message.reply_text('ULTRON 24h ativo. Use /status para consultar cota e aprovações.')

        application.add_handler(CommandHandler('start', start))
        application.add_handler(CommandHandler('status', status))
        application.add_handler(CommandHandler('aprovar', approve_command))
        application.add_handler(CommandHandler('recusar', reject_command))
        application.add_handler(CallbackQueryHandler(button, pattern=r'^(approved|rejected):'))

        async def send_approval_request(checkpoint) -> None:
            summary = f'Aprovação necessária\nAção: {checkpoint.summary[:400]}\nFerramenta: {checkpoint.tool_name}\nID: {checkpoint.id}'
            args_preview = json.dumps(checkpoint.args, ensure_ascii=False, indent=2)[:700]
            keyboard = InlineKeyboardMarkup([[
                InlineKeyboardButton('Aprovar', callback_data=f'approved:{checkpoint.id}'),
                InlineKeyboardButton('Recusar', callback_data=f'rejected:{checkpoint.id}'),
            ]])
            for user_id in sorted(self.allowed_user_ids):
                await application.bot.send_message(
                    chat_id=user_id, text=f'{summary}\nArgumentos: {args_preview}', reply_markup=keyboard,
                )

        async def send_notification(text: str) -> None:
            for user_id in sorted(self.allowed_user_ids):
                await application.bot.send_message(chat_id=user_id, text=str(text or '')[:3800])

        self.app = application
        self.send_approval_request = send_approval_request
        self.send_notification = send_notification
        return application

    async def start(self) -> None:
        application = self.app or self.build_application()
        try:
            await application.initialize()
            await application.start()
            await application.updater.start_polling(drop_pending_updates=True)
            self._running = True
        except BaseException:
            try:
                if application.updater and application.updater.running:
                    await application.updater.stop()
                if application.running:
                    await application.stop()
            finally:
                await application.shutdown()
            raise

    async def stop(self) -> None:
        if not self.app or not self._running:
            return
        self._running = False
        try:
            if self.app.updater and self.app.updater.running:
                await self.app.updater.stop()
            if self.app.running:
                await self.app.stop()
        finally:
            await self.app.shutdown()
