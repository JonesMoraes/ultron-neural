"""Testes TDD para Agenda Interna (lembretes, tarefas, listas), Automutar e Requisitos no Manual."""
from __future__ import annotations

import datetime
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class AgendaAndMuteTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self._env_patch = mock.patch.dict(
            "os.environ",
            {"ELO_DATA_DIR": str(self.data_dir)},
            clear=False,
        )
        self._env_patch.start()

    def tearDown(self) -> None:
        self._env_patch.stop()
        self._tmp.cleanup()

    def test_incomplete_reminder_asks_for_missing_date_time_and_theme(self) -> None:
        import elo_agenda

        res = elo_agenda.add_reminder(
            title="Tomar remédio",
            date="",
            time="",
            theme="",
        )
        self.assertEqual(res["status"], "missing_info")
        self.assertIn("date", res["missing_fields"])
        self.assertIn("time", res["missing_fields"])
        self.assertIn("theme", res["missing_fields"])
        self.assertTrue(res["ask_user"])

        overview = elo_agenda.get_agenda_overview()
        self.assertEqual(len(overview["reminders"]), 0)

    def test_complete_reminder_persists_locally_and_fires_when_due(self) -> None:
        import elo_agenda

        now = datetime.datetime(2026, 11, 15, 14, 30, 0)
        res = elo_agenda.add_reminder(
            title="Reunião de Lançamento",
            date="15/11/2026",
            time="14:30",
            theme="Trabalho",
            notes="Revisar vendas",
            now=now,
        )
        self.assertEqual(res["status"], "created")
        rem = res["reminder"]
        self.assertEqual(rem["date"], "2026-11-15")
        self.assertEqual(rem["time"], "14:30")
        self.assertEqual(rem["theme"], "Trabalho")

        due_before = elo_agenda.check_due_reminders(
            now=datetime.datetime(2026, 11, 15, 14, 29, 0)
        )
        self.assertEqual(due_before, [])

        due_at = elo_agenda.check_due_reminders(
            now=datetime.datetime(2026, 11, 15, 14, 30, 5)
        )
        self.assertEqual(len(due_at), 1)
        self.assertEqual(due_at[0]["id"], rem["id"])

        # Não deve disparar em loop após já ter notificado
        due_again = elo_agenda.check_due_reminders(
            now=datetime.datetime(2026, 11, 15, 14, 31, 0)
        )
        self.assertEqual(due_again, [])

    def test_upcoming_pre_alert_triggers_within_lead_window_once(self) -> None:
        import elo_agenda

        res = elo_agenda.add_reminder(
            title="Live de Lançamento",
            date="15/11/2026",
            time="20:00",
            theme="Projeto Elo",
            now=datetime.datetime(2026, 11, 15, 13, 0, 0),
        )
        rem = res["reminder"]

        # 30 minutos antes: fora da janela de 15 minutos
        too_early = elo_agenda.check_upcoming_reminders(
            lead_minutes=15,
            now=datetime.datetime(2026, 11, 15, 19, 30, 0),
        )
        self.assertEqual(too_early, [])

        # 12 minutos antes: deve disparar pré-alerta exatamente uma vez
        within = elo_agenda.check_upcoming_reminders(
            lead_minutes=15,
            now=datetime.datetime(2026, 11, 15, 19, 48, 0),
        )
        self.assertEqual(len(within), 1)
        self.assertEqual(within[0]["id"], rem["id"])
        self.assertEqual(within[0]["minutes_until"], 12)

        # Não repete no ciclo seguinte
        repeat = elo_agenda.check_upcoming_reminders(
            lead_minutes=15,
            now=datetime.datetime(2026, 11, 15, 19, 50, 0),
        )
        self.assertEqual(repeat, [])

    def test_tasks_and_lists_are_isolated_per_persona(self) -> None:
        import elo_agenda
        import elo_memory

        with elo_memory.persona_scope("elo"):
            task_res = elo_agenda.manage_task(
                action="create",
                title="Publicar instalador",
                priority="alta",
                due_date="2026-11-15",
            )
            self.assertEqual(task_res["status"], "created")
            list_res = elo_agenda.manage_list(
                action="create",
                list_name="Checklist Lançamento",
                items=["Testar Microfone", "Gerar PDF"],
            )
            self.assertEqual(list_res["status"], "created")
            self.assertEqual(len(list_res["list"]["items"]), 2)

            toggled = elo_agenda.manage_list(
                action="toggle_item",
                list_name="Checklist Lançamento",
                item_index=0,
            )
            self.assertTrue(toggled["list"]["items"][0]["checked"])

            toggled_all = elo_agenda.manage_list(
                action="toggle_all",
                list_name="Checklist Lançamento",
                checked=True,
            )
            self.assertTrue(all(it["checked"] for it in toggled_all["list"]["items"]))

        with elo_memory.persona_scope("maya"):
            maya_overview = elo_agenda.get_agenda_overview()
            self.assertEqual(len(maya_overview["tasks"]), 1)
            self.assertEqual(maya_overview["tasks"][0]["title"], "Publicar instalador")
            self.assertEqual(len(maya_overview["lists"]), 1)
            self.assertEqual(maya_overview["lists"][0]["name"], "Checklist Lançamento")

    def test_safe_local_tools_and_self_mute_intent_detection(self) -> None:
        import elo_tools
        import tool_policy

        expected_safe = {
            "schedule_agenda_reminder",
            "manage_agenda_tasks",
            "manage_user_list",
            "list_agenda_overview",
            "open_agenda_panel",
            "control_microphone_mute",
        }
        self.assertTrue(expected_safe.issubset(tool_policy.SAFE_LOCAL))

        registered = {fn.__name__ for fn in elo_tools.get_all_tools()}
        self.assertTrue(expected_safe.issubset(registered))

        captured: list[tuple[bool, str]] = []
        elo_tools.set_mute_control_callback(lambda muted, reason: captured.append((muted, reason)))
        try:
            out = elo_tools.control_microphone_mute(muted=True, reason="Pedido do usuário")
            parsed = json.loads(out)
            self.assertTrue(parsed["muted"])
            self.assertEqual(captured[-1][0], True)
        finally:
            elo_tools.set_mute_control_callback(None)

        self.assertIs(elo_tools.detect_self_mute_intent("Elo, espere um pouquinho"), True)
        self.assertIs(elo_tools.detect_self_mute_intent("se muta um pouquinho aí"), True)
        self.assertIs(elo_tools.detect_self_mute_intent("Maya, fica muda um segundo"), True)
        self.assertIs(elo_tools.detect_self_mute_intent("pode desmutar agora"), False)
        self.assertIsNone(elo_tools.detect_self_mute_intent("não se muta ainda"))
        self.assertIsNone(elo_tools.detect_self_mute_intent("qual a previsão do tempo hoje?"))

    def test_manual_contains_requirements_and_agenda_topics(self) -> None:
        import elo_manual

        req = elo_manual.get_manual_entry("requisitos mínimos")
        self.assertEqual(req["topic"], "requirements")
        self.assertIn("7ª", req["summary"] + " ".join(req["steps"]))
        self.assertIn("HD Graphics", " ".join(req["steps"]))

        ag = elo_manual.get_manual_entry("agenda")
        self.assertEqual(ag["topic"], "agenda")

    def test_completed_reminder_and_task_stay_24h_then_auto_expire(self) -> None:
        import elo_agenda

        created_at = datetime.datetime(2026, 11, 15, 13, 0, 0)
        rem_res = elo_agenda.add_reminder(
            title="Publicar atualização do Elo",
            date="15/11/2026",
            time="14:00",
            theme="Lançamento",
            now=created_at,
        )
        rem_id = rem_res["reminder"]["id"]

        tsk_res = elo_agenda.manage_task(
            action="create",
            title="Validar instalador v2.3",
            priority="alta",
            now=created_at,
        )
        tsk_id = tsk_res["task"]["id"]

        done_at = datetime.datetime(2026, 11, 15, 14, 15, 0)
        toggled_rem = elo_agenda.toggle_reminder(rem_id, completed=True, now=done_at)
        self.assertEqual(toggled_rem["status"], "updated")
        self.assertTrue(toggled_rem["reminder"]["completed"])
        self.assertEqual(toggled_rem["reminder"]["completed_at"], "2026-11-15T14:15:00")

        toggled_tsk = elo_agenda.manage_task(
            action="complete",
            task_id=tsk_id,
            now=done_at,
        )
        self.assertTrue(toggled_tsk["task"]["completed"])
        self.assertEqual(toggled_tsk["task"]["completed_at"], "2026-11-15T14:15:00")

        # Antes de completar 24h (23h59m depois): ambos ainda permanecem visíveis
        almost_24h = done_at + datetime.timedelta(hours=23, minutes=59)
        overview_before = elo_agenda.get_agenda_overview(now=almost_24h)
        self.assertEqual([r["id"] for r in overview_before["reminders"]], [rem_id])
        self.assertEqual([t["id"] for t in overview_before["tasks"]], [tsk_id])

        # Após 24h: ambos somem automaticamente da agenda e do arquivo salvo
        after_24h = done_at + datetime.timedelta(hours=24, minutes=1)
        overview_after = elo_agenda.get_agenda_overview(now=after_24h)
        self.assertEqual(overview_after["reminders"], [])
        self.assertEqual(overview_after["tasks"], [])

    def test_reopened_reminder_clears_completed_at_and_persists(self) -> None:
        import elo_agenda

        created_at = datetime.datetime(2026, 11, 15, 13, 0, 0)
        rem = elo_agenda.add_reminder(
            title="Revisar áudio",
            date="15/11/2026",
            time="18:00",
            theme="QA",
            now=created_at,
        )["reminder"]

        done_at = datetime.datetime(2026, 11, 15, 18, 5, 0)
        elo_agenda.toggle_reminder(rem["id"], completed=True, now=done_at)

        reopen_at = datetime.datetime(2026, 11, 15, 19, 0, 0)
        reopened = elo_agenda.toggle_reminder(rem["id"], completed=False, now=reopen_at)
        self.assertFalse(reopened["reminder"]["completed"])
        self.assertEqual(reopened["reminder"]["completed_at"], "")

        # Mesmo após 48h da primeira conclusão, o item reaberto não deve sumir
        later = done_at + datetime.timedelta(hours=48)
        overview = elo_agenda.get_agenda_overview(now=later)
        self.assertEqual([r["id"] for r in overview["reminders"]], [rem["id"]])

    def test_manage_agenda_reminder_deletes_by_title_and_prevents_duplicates(self) -> None:
        import elo_agenda
        import elo_tools
        import tool_policy

        self.assertIn("manage_agenda_reminder", tool_policy.SAFE_LOCAL)
        self.assertIn("manage_agenda_reminder", {fn.__name__ for fn in elo_tools.get_all_tools()})

        now = datetime.datetime(2026, 11, 15, 13, 30, 0)
        first = json.loads(elo_tools.schedule_agenda_reminder(
            title="Pagar internet",
            date="2026-11-16",
            time="10:00",
            theme="Contas",
        ))
        self.assertEqual(first["status"], "created")

        # Segunda chamada idêntica não cria agendamento duplicado
        dup = json.loads(elo_tools.schedule_agenda_reminder(
            title="Pagar internet",
            date="2026-11-16",
            time="10:00",
            theme="Contas",
        ))
        self.assertEqual(dup["status"], "already_exists")
        self.assertEqual(len(elo_agenda.get_agenda_overview(now=now)["reminders"]), 1)

        # Exclusão pelo título funciona mesmo sem o ID interno
        deleted = json.loads(elo_tools.manage_agenda_reminder(
            action="delete",
            title="Pagar internet",
        ))
        self.assertEqual(deleted["status"], "deleted")
        self.assertEqual(elo_agenda.get_agenda_overview(now=now)["reminders"], [])

        fx_del = elo_tools._resolve_tool_effect("manage_agenda_reminder", (), {"action": "delete", "title": "Pagar internet"})
        self.assertEqual(fx_del[0], "delete")

    def test_agenda_tasks_and_lists_disambiguation_and_auto_create(self) -> None:
        import chatbot_gemini_text
        import elo_agenda
        import elo_tools

        # 1. System prompt contém a inteligência de desambiguação clara
        prompt_elo = chatbot_gemini_text.load_system_prompt("elo")
        self.assertIn("INTELIGÊNCIA DE AGENDA, TAREFAS E LISTAS", prompt_elo)
        self.assertIn("MARQUE NA AGENDA", prompt_elo)
        self.assertIn("CRIE UMA TAREFA", prompt_elo)
        self.assertIn("COLOQUE NA LISTA", prompt_elo)

        # 2. Docstrings das ferramentas informam os gatilhos conversacionais
        self.assertIn("Marque na agenda", elo_tools.schedule_agenda_reminder.__doc__ or "")
        self.assertIn("Crie uma tarefa", elo_tools.manage_agenda_tasks.__doc__ or "")
        self.assertIn("Coloque na lista", elo_tools.manage_user_list.__doc__ or "")

        # 3. manage_user_list cria a lista automaticamente ao adicionar itens em lista ainda não existente
        res_list = json.loads(elo_tools.manage_user_list(
            action="add_items",
            list_name="Lista de Compras",
            items=["Café", "Açúcar"],
        ))
        self.assertEqual(res_list["status"], "created")
        self.assertEqual(res_list["list"]["name"], "Lista de Compras")
        self.assertEqual(len(res_list["list"]["items"]), 2)

        # 4. manage_agenda_tasks cria tarefa independente e com prioridade
        res_task = json.loads(elo_tools.manage_agenda_tasks(
            action="create",
            title="Revisar relatório",
            priority="alta",
            due_date="20/11/2026",
        ))
        self.assertEqual(res_task["status"], "created")
        self.assertEqual(res_task["task"]["title"], "Revisar relatório")
        self.assertEqual(res_task["task"]["priority"], "alta")

    def test_upcoming_count_in_agenda_overview(self) -> None:
        import elo_agenda

        now = datetime.datetime(2026, 11, 16, 10, 0, 0)
        # Evento hoje
        elo_agenda.add_reminder(
            title="Jantar de Trabalho",
            date="16/11/2026",
            time="17:00",
            theme="Trabalho",
            now=now,
        )
        # Evento futuro (Palmeiras)
        elo_agenda.add_reminder(
            title="Jogo do Palmeiras x Cruzeiro",
            date="18/11/2026",
            time="20:30",
            theme="Esportes",
            now=now,
        )
        overview = elo_agenda.get_agenda_overview(now=now)
        self.assertEqual(overview["pending_today_count"], 1)
        self.assertEqual(overview["upcoming_count"], 1)

    def test_toggle_chat_panel_and_intent_detection(self) -> None:
        import elo_tools
        import chatbot_gemini_text

        events = []
        elo_tools.set_chat_panel_toggle_callback(lambda p: events.append(p))

        # 1. Ferramenta direta toggle_chat_panel (minimizar)
        msg_collapse = elo_tools.toggle_chat_panel("collapse")
        self.assertIn("Minimizando o painel de conversa", msg_collapse)
        self.assertTrue(events[-1]["collapsed"])
        self.assertEqual(events[-1]["action"], "collapse")

        # 2. Ferramenta direta toggle_chat_panel (expandir)
        msg_expand = elo_tools.toggle_chat_panel("expand")
        self.assertIn("Expandindo o painel de conversa", msg_expand)
        self.assertFalse(events[-1]["collapsed"])
        self.assertEqual(events[-1]["action"], "expand")

        # 3. close_visual_projection com target='chat'
        elo_tools.close_visual_projection(target="chat")
        self.assertTrue(events[-1]["collapsed"])

        # 4. Detecção de intenção por texto
        self.assertEqual(elo_tools.detect_chat_panel_intent("Elo, você pode fechar o chat aqui para mim? Minimizar ele?"), "collapse")
        self.assertEqual(elo_tools.detect_chat_panel_intent("fecha o chat"), "collapse")
        self.assertEqual(elo_tools.detect_chat_panel_intent("abre o chat agora"), "expand")
        self.assertIsNone(elo_tools.detect_chat_panel_intent("qual a previsão do tempo?"))

        # 5. Registro na TOOL_REGISTRY
        self.assertIn("toggle_chat_panel", elo_tools.TOOL_REGISTRY)

        # 6. System prompt instrui sobre fechar e minimizar chat
        prompt = chatbot_gemini_text.load_system_prompt("elo")
        self.assertIn("MINIMIZAR / FECHAR O CHAT E CONVERSA", prompt)
        self.assertIn("toggle_chat_panel", prompt)


if __name__ == "__main__":
    unittest.main()
