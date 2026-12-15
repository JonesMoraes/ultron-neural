"""Entrega de eventos e registro dos callbacks do HUD."""

import asyncio
import json
from types import ModuleType


async def _deliver(clients, payload: dict) -> None:
    if clients:
        message = json.dumps(payload)
        await asyncio.gather(*(ws.send(message) for ws in clients), return_exceptions=True)


async def broadcast_state(clients, state: str, muted: bool) -> None:
    await _deliver(list(clients), {"state": state, "muted": muted})


async def _deliver_event(clients, personas, persona: str, payload: dict) -> None:
    recipients = [ws for ws in list(clients) if personas.get(ws) == persona]
    await _deliver(recipients, payload)


def send_event(loop, clients, personas, event: dict) -> None:
    if loop is None or loop.is_closed():
        return
    import elo_memory

    # Capture the sender before scheduling, but check subscriptions at delivery.
    persona = elo_memory.current_persona()
    payload = {**event, "persona": persona}
    asyncio.run_coroutine_threadsafe(_deliver_event(clients, personas, persona, payload), loop)


def send_event_as(server: ModuleType, persona, event) -> None:
    import elo_memory

    target = persona if persona in ("elo", "jinx") else server.get_active_persona()
    if target not in ("elo", "jinx"):
        target = "elo"
    with elo_memory.persona_scope(target):
        server.send_event(event)


def register_background_task_notices(server: ModuleType) -> None:
    import elo_process_watchdog

    def _notice(message: str, task: dict) -> None:
        text = str(message or "").strip()
        task = task or {}
        tail = str(task.get("output_tail") or "").strip()
        if text and tail and task.get("status") != "completed":
            text += f"\n\u00daltima sa\u00edda: {tail[-300:]}"
        if text:
            server._send_event_as(
                task.get("persona"), {"type": "chat_injected", "role": "assistant", "text": text}
            )

    elo_process_watchdog.set_notification_callback(_notice)


def subagent_hud_with_chat_notice(server: ModuleType, payload) -> None:
    server.send_event(payload)
    try:
        status = str((payload or {}).get("status") or "").lower()
        if status not in ("completed", "failed", "cancelled"):
            return
        task_id = str(payload.get("task_id") or "")
        with server._subagent_notified_lock:
            if task_id in server._subagent_notified_ids:
                return
            server._subagent_notified_ids.add(task_id)
        prompt = " ".join(str(payload.get("prompt") or "").split())
        label = prompt if len(prompt) <= 80 else prompt[:79] + "\u2026"
        agent = str(payload.get("agent_type") or "subagente").upper()
        if status == "completed":
            text = f"O subagente {agent} terminou com sucesso: {label}"
        elif status == "cancelled":
            text = f"O subagente {agent} foi cancelado: {label}"
        else:
            text = f"O subagente {agent} falhou: {label}"
            tail = str(payload.get("output_tail") or "").strip()
            if tail:
                text += f"\n\u00daltima sa\u00edda: {tail[-300:]}"
        server.send_event({"type": "chat_injected", "role": "assistant", "text": text})
    except Exception:
        server.logger.exception("[subagent] Falha ao avisar a conclusao no chat")


def register_default_elo_tool_callbacks(server: ModuleType) -> None:
    import elo_tools

    def _on_start(tool_name: str) -> None:
        server.logger.info("[elo_tools] Executando ferramenta: %s", tool_name)
        server.set_state("executing")

    def _on_end(tool_name: str) -> None:
        server.logger.info("[elo_tools] Ferramenta finalizada: %s", tool_name)
        server.set_state("thinking")

    elo_tools.set_tool_callbacks(on_start=_on_start, on_end=_on_end)
    elo_tools.set_chat_broadcast_callback(
        lambda text: server.send_event({"type": "chat_injected", "role": "assistant", "text": text})
    )
    server._register_background_task_notices()
    elo_tools.set_web_search_hud_callback(
        lambda query, res: server.send_event({"type": "web_search_hud", "query": query, "results": res})
    )
    elo_tools.set_time_hud_callback(
        lambda hora, seg, data: server.send_event(
            {"type": "time_hud", "time": hora, "seconds": seg, "date": data}
        )
    )
    elo_tools.set_file_action_hud_callback(
        lambda action, data: server.send_event({"type": "file_action_hud", "action": action, "data": data})
    )
    elo_tools.set_sports_hud_callback(
        lambda payload: server.send_event(
            {
                "type": "sports_hud",
                "league": payload.get("league"),
                "matches": payload.get("matches", []),
                "query": payload.get("query", ""),
                "queried_at": payload.get("queried_at", ""),
                "message": payload.get("message", ""),
                "partial": payload.get("partial", False),
            }
        )
    )
    elo_tools.set_image_hud_callback(lambda payload: server.send_event({"type": "image_hud", **payload}))
    elo_tools.set_news_hud_callback(lambda payload: server.send_event({"type": "news_hud", **payload}))
    elo_tools.set_local_media_hud_callback(
        lambda payload: server.send_event({"type": "local_media_hud", **payload})
    )
    elo_tools.set_smart_home_hud_callback(
        lambda payload: server.send_event({"type": "smart_home_hud", **payload})
    )
    elo_tools.set_server_telemetry_hud_callback(
        lambda payload: server.send_event({"type": "server_telemetry_hud", **payload})
    )
    elo_tools.set_top_ram_hud_callback(lambda payload: server.send_event({"type": "top_ram_hud", **payload}))
    elo_tools.set_agents_health_hud_callback(
        lambda payload: server.send_event({"type": "agents_health_hud", **payload})
    )
    elo_tools.set_blackboard_hud_callback(
        lambda payload: server.send_event({"type": "blackboard_hud", **payload})
    )
    elo_tools.set_close_blackboard_hud_callback(lambda: server.send_event({"type": "close_blackboard_hud"}))
    elo_tools.set_close_visual_hud_callback(
        lambda payload: server.send_event({"type": "close_visual_hud", **payload})
    )
    elo_tools.set_planet_morph_callback(
        lambda payload: server.send_event({"type": "planet_morph", **payload})
    )
    elo_tools.set_reset_orb_callback(lambda: server.send_event({"type": "reset_orb"}))
    elo_tools.set_word_morph_callback(lambda word: server.send_event({"type": "word_morph", "word": word}))
    elo_tools.set_conatus_hud_callback(lambda payload: server.send_event({"type": "conatus_hud", **payload}))
    elo_tools.set_mcp_hud_callback(lambda payload: server.send_event({"type": "mcp_hud", **payload}))
    elo_tools.set_end_call_callback(lambda payload: server.send_event({"type": "end_call", **payload}))
    elo_tools.set_weather_hud_callback(lambda payload: server.send_event({"type": "weather_hud", **payload}))
    elo_tools.set_planetary_map_hud_callback(
        lambda payload: server.send_event({"type": "planetary_map_hud", **payload})
    )
    elo_tools.set_close_planetary_map_hud_callback(
        lambda: server.send_event({"type": "close_planetary_map_hud"})
    )
    elo_tools.set_planetary_map_zoom_callback(
        lambda action, zoom=None: server.send_event(
            {"type": "planetary_map_zoom", "action": action, "zoom": zoom}
        )
    )
    elo_tools.set_quota_telemetry_hud_callback(
        lambda payload: server.send_event({"type": "quota_telemetry_hud", **payload})
    )
    elo_tools.set_subagent_hud_callback(server._subagent_hud_with_chat_notice)
    elo_tools.set_music_hud_callback(lambda payload: server.send_event({"type": "music_hud", **payload}))
    elo_tools.set_song_title_hud_callback(
        lambda payload: server.send_event({"type": "song_title_hud", **payload})
    )
    elo_tools.set_face_morph_callback(
        lambda enable: server.send_event({"type": "face_morph", "active": enable, "enable": enable})
    )
    elo_tools.set_guardian_security_hud_callback(
        lambda payload: server.send_event({"type": "guardian_security_hud", **payload})
    )

    def _text_diary_hud_cb(payload: dict) -> None:
        server.send_event({"type": "diary_hud", **payload})
        server.send_event({"type": "diary_updated"})

    elo_tools.set_diary_hud_callback(_text_diary_hud_cb)
    elo_tools.set_diary_drawer_toggle_callback(
        lambda open_drawer, category="all", search_query="": server.send_event(
            {
                "type": "diary_drawer_toggle",
                "open": open_drawer,
                "category": category,
                "query": search_query,
            }
        )
    )
    elo_tools.set_camera_toggle_callback(
        lambda enable: server.send_event(
            {"type": "camera_toggle", "active": enable, "action": "enable" if enable else "disable"}
        )
    )
    elo_tools.set_screen_vision_callback(
        lambda enable: server.send_event(
            {"type": "screen_vision_toggle", "active": enable, "action": "start" if enable else "stop"}
        )
    )
    elo_tools.set_mic_mode_callback(
        lambda protected: server.send_event(
            {
                "type": "mic_mode_toggle",
                "protected": bool(protected),
                "action": "protected" if protected else "open",
            }
        )
    )

    def _text_agenda_hud_cb(payload: dict) -> None:
        server.send_event({"type": "agenda_hud", **payload})
        server.send_event({"type": "agenda_updated"})

    elo_tools.set_agenda_hud_callback(_text_agenda_hud_cb)
    elo_tools.set_agenda_drawer_toggle_callback(
        lambda open_drawer, tab="calendar": server.send_event(
            {"type": "agenda_drawer_toggle", "open": open_drawer, "tab": tab}
        )
    )

    def _text_mute_control_cb(muted: bool, reason: str = "") -> None:
        server.set_muted(muted)
        server.send_event({"type": "mute_control", "muted": muted, "reason": reason})

    elo_tools.set_mute_control_callback(_text_mute_control_cb)
    elo_tools.set_chat_panel_toggle_callback(
        lambda payload: server.send_event({"type": "chat_panel_toggle", **payload})
    )
    elo_tools.set_open_settings_panel_callback(
        lambda payload: server.send_event({"type": "open_settings_panel", **payload})
    )

    def _text_settings_updated_cb(payload: dict) -> None:
        with server._gemini_lock:
            server._gemini_chat.clear()
        server.send_event({"type": "settings_updated", **payload})

    elo_tools.set_settings_updated_callback(_text_settings_updated_cb)
    elo_tools.set_doctor_report_callback(
        lambda payload: server.send_event({"type": "doctor_report", **payload})
    )
