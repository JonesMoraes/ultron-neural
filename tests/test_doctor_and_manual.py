import http.client
import http.server
import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

APP = Path(os.environ.get("ELO_TEST_ROOT", str(Path(__file__).resolve().parents[1])))
sys.path.insert(0, str(APP))


class DoctorManualAndGuidanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="elo-doctor-test-")
        self.data = Path(self.temp.name) / "data"
        self.data.mkdir(parents=True, exist_ok=True)
        self.env = patch.dict(os.environ, {"ELO_DATA_DIR": str(self.data)}, clear=False)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(self.temp.cleanup)

        import elo_config
        import elo_tools
        import elo_manual
        import elo_doctor
        import ws_server

        for mod in (elo_config, elo_tools, elo_manual, elo_doctor, ws_server):
            importlib.reload(mod)

        self.config = elo_config
        self.tools = elo_tools
        self.manual = elo_manual
        self.doctor = elo_doctor
        self.ws = ws_server
        self.addCleanup(self.tools.set_open_settings_panel_callback, None)

    def test_consult_elo_manual_resolves_topics_and_opens_target_tab(self):
        events = []
        self.tools.set_open_settings_panel_callback(events.append)

        raw = self.tools.consult_elo_manual("como configurar mcp")
        data = json.loads(raw)
        self.assertEqual(data["topic"], "mcp")
        self.assertEqual(data["tab"], "mcp")
        self.assertTrue(any(step for step in data["steps"]))
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["tab"], "mcp")
        self.assertEqual(events[0]["highlight"], "mcp-btn-add")

    def test_auto_panel_guidance_triggers_on_permission_path_location_and_mcp_errors(self):
        events = []
        self.tools.set_open_settings_panel_callback(events.append)

        # 1. Permission disabled -> opens general + permission-internet
        self.config.save_config({"permissions": {"internet": False}})
        res_internet = self.tools.search_web("clima")
        self.assertIn("permissão internet", res_internet.lower())
        self.assertEqual(events[-1]["tab"], "general")
        self.assertEqual(events[-1]["highlight"], "permission-internet")

        # 2. Disallowed path -> returns Error string + opens general + setting-allowed-paths
        allowed = self.data / "allowed"
        allowed.mkdir()
        outside = Path(self.temp.name) / "outside.txt"
        self.config.save_config({"permissions": {"files": True}, "allowed_paths": [str(allowed)]})
        res_path = self.tools.write_file(str(outside), "teste")
        self.assertIn("fora das pastas autorizadas", res_path.lower())
        self.assertEqual(events[-1]["tab"], "general")
        self.assertEqual(events[-1]["highlight"], "setting-allowed-paths")

        # 3. Unconfirmed location -> opens location + setting-city
        self.config.save_config({"permissions": {"internet": True}})
        res_weather = self.tools.get_weather_and_project("aqui")
        self.assertIn("confirme", res_weather.lower())
        self.assertEqual(events[-1]["tab"], "location")
        self.assertEqual(events[-1]["highlight"], "setting-city")

        # 4. MCP failure -> opens mcp + mcp-btn-add
        with patch("mcp_runtime.MCPRuntime") as mock_rt:
            mock_rt.return_value.call_tool.return_value = {"ok": False, "error": "MCP desabilitado ou encerrado."}
            res_mcp = self.tools.mcp_call_tool("srv::tool", "{}")
        self.assertIn("MCP desabilitado", res_mcp)
        self.assertEqual(events[-1]["tab"], "mcp")
        self.assertEqual(events[-1]["highlight"], "mcp-btn-add")

    def test_doctor_detects_issues_generates_markdown_and_redacts_secrets(self):
        fake_google_key = "AIzaSySecretKeyDoUsuario9876543210"
        fake_mcp_token = "mcp_live_secret_token_ABC123456"
        missing_folder = str(Path(self.temp.name) / "pasta_inexistente_xyz")

        self.config.add_api_key(fake_google_key, label="Principal", make_active=True, status="invalid")
        self.config.save_config({
            "permissions": {"terminal": False},
            "allowed_paths": [missing_folder],
            "mcp_servers": [
                {
                    "id": "broken-mcp",
                    "name": "Broken MCP",
                    "enabled": True,
                    "command": "binario_inexistente_elo_doctor_xyz",
                    "args": ["--demo"],
                    "env": {"API_TOKEN": fake_mcp_token},
                }
            ],
        })

        log_dir = self.data / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / "elo_desktop.log").write_text(
            f"2026-11-14 18:00:00 ERROR Falha na API com key={fake_google_key} e Authorization: Bearer token_vazado_abc123\n",
            encoding="utf-8",
        )

        report = self.doctor.run_doctor(include_network=False, save_report=True)
        self.assertTrue(report["ok"])
        self.assertEqual(report["summary"]["overall_status"], "critical")
        self.assertGreaterEqual(report["summary"]["critical"], 1)
        self.assertGreaterEqual(report["summary"]["warning"], 3)

        by_id = {c["id"]: c for c in report["checks"]}
        self.assertEqual(by_id["api_key_bank"]["status"], "critical")
        self.assertEqual(by_id["tool_permissions"]["status"], "warning")
        self.assertEqual(by_id["allowed_paths"]["status"], "warning")
        self.assertEqual(by_id["location_weather"]["status"], "warning")
        self.assertEqual(by_id["mcp_servers"]["status"], "warning")
        self.assertEqual(by_id["runtime_logs"]["status"], "warning")

        md = report["markdown_prompt"]
        self.assertIn("# Prompt de Diagnóstico e Correção — ULTRON Doctor", md)
        self.assertIn("[CRÍTICO]", md)
        self.assertIn("[ATENÇÃO]", md)
        self.assertIn("[REDACTED]", md)
        self.assertIn("Horário de Brasília", md)
        self.assertIn("Horário de Brasília", report["generated_at_formatted"])
        self.assertNotIn(fake_google_key, md)
        self.assertNotIn(fake_mcp_token, md)
        self.assertNotIn("token_vazado_abc123", md)

        report_file = Path(report["report_path"])
        self.assertTrue(report_file.is_file())
        self.assertEqual(report_file.read_text(encoding="utf-8"), md)
        if (Path.home() / "Desktop").is_dir():
            self.assertTrue(bool(report.get("desktop_report_path")))
            self.assertTrue(Path(report["desktop_report_path"]).is_file())

    def test_doctor_detects_dead_loopback_dns_and_serves_http_endpoints(self):
        self.config.add_api_key("AIzaSyHealthyKey1234567890123456", label="Principal", status="available")
        self.config.save_config({
            "location": {
                "city": "Curitiba",
                "state": "PR",
                "country": "BR",
                "latitude": -25.4284,
                "longitude": -49.2733,
                "confirmed": True,
            }
        })

        with patch.object(self.doctor, "_detect_configured_dns_servers", return_value=["127.0.0.1"]), \
             patch.object(self.doctor, "_probe_tcp", return_value=(False, "Connection refused")), \
             patch("socket.getaddrinfo", side_effect=OSError("Temporary failure in name resolution")):
            net_report = self.doctor.run_doctor(include_network=True, save_report=True)

        dns_check = next(c for c in net_report["checks"] if c["id"] == "dns_and_network")
        self.assertEqual(dns_check["status"], "critical")
        self.assertIn("127.0.0.1:53", dns_check["detail"])

        # Test HTTP /api/doctor/run and /api/doctor/report
        with patch.object(self.ws, "_DIST_DIR", self.data / "no_dist"):
            httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), self.ws._APIOnlyHandler)
            port = httpd.server_address[1]
            t = threading.Thread(target=httpd.serve_forever, daemon=True)
            t.start()
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)

            headers = {"Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/json"}
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("POST", "/api/doctor/run", body='{"include_network":false,"graphics_profile":{"targetFps":60,"blurMode":"soft"}}', headers=headers)
            resp = conn.getresponse()
            run_data = json.loads(resp.read().decode("utf-8"))
            conn.close()
            self.assertEqual(resp.status, 200)
            self.assertTrue(run_data["ok"])
            by_id = {item["id"]: item for item in run_data["checks"]}
            self.assertEqual(by_id["dns_and_network"]["status"], "ok")
            self.assertIn("offline", by_id["dns_and_network"]["detail"])
            self.assertEqual(by_id["location_weather"]["status"], "ok")

            conn2 = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn2.request("GET", "/api/doctor/report", headers=headers)
            resp2 = conn2.getresponse()
            rep_data = json.loads(resp2.read().decode("utf-8"))
            conn2.close()
            self.assertEqual(resp2.status, 200)
            self.assertTrue(rep_data["has_report"])
            self.assertIn("# Prompt de Diagnóstico e Correção — ULTRON Doctor", rep_data["markdown_prompt"])

    def test_live_transcription_config_forces_pt_br_and_has_safe_fallback(self):
        cfg_pt = self.ws._build_live_connect_config(
            voice="Enceladus",
            system_prompt="Prompt teste",
            all_tools=[],
            thinking_cfg=None,
            use_pt_br_hints=True,
        )
        self.assertEqual(cfg_pt.input_audio_transcription.language_codes, ["pt-BR"])
        self.assertIsNone(cfg_pt.input_audio_transcription.custom_vocabulary)
        self.assertEqual(cfg_pt.output_audio_transcription.language_codes, ["pt-BR"])

        cfg_fallback = self.ws._build_live_connect_config(
            voice="Enceladus",
            system_prompt="Prompt teste",
            all_tools=[],
            thinking_cfg=None,
            use_pt_br_hints=False,
        )
        self.assertIsNone(cfg_fallback.input_audio_transcription.language_codes)
        self.assertIsNone(cfg_fallback.input_audio_transcription.custom_vocabulary)
        self.assertTrue(self.ws._is_transcription_config_error(RuntimeError("Unknown name 'language_codes' at input_audio_transcription")))

    def test_system_prompt_references_on_demand_manual_and_doctor(self):
        import chatbot_gemini_text
        for persona in ("elo", "jinx"):
            prompt = chatbot_gemini_text.load_system_prompt(persona)
            self.assertIn("consult_elo_manual", prompt)
            self.assertIn("run_elo_doctor", prompt)
            self.assertIn("open_settings_panel", prompt)
            self.assertIn("google", prompt.lower())
            self.assertIn("motor", prompt.lower())

    def test_doctor_diagnoses_google_outage_separately_and_provides_structural_solutions_for_agent(self):
        fake_key = "AIzaSyValidLookingFakeKeyForDoctor123456"
        self.config.add_api_key(fake_key, label="Principal", make_active=True, status="available")
        log_dir = self.data / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / "elo_desktop.log").write_text(
            "2026-11-14 19:00:00 ERROR 503 UNAVAILABLE: Google Gemini model overloaded\n",
            encoding="utf-8",
        )
        raw = self.tools.run_elo_doctor(
            include_network=False,
            open_panel=False,
            error_context="Teste de chave deu erro 503 no Google",
        )
        payload = json.loads(raw)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["primary_origin"], "google_provider_external")
        self.assertIn("google", payload["agent_briefing"].lower())
        self.assertIn("elo", payload["agent_briefing"].lower())
        self.assertTrue(len(payload["solutions"]) >= 1)
        self.assertTrue(isinstance(payload.get("architecture_map"), dict))
        self.assertIn("general", payload["architecture_map"].get("settings_tabs", {}))

    def test_prompts_manual_and_doctor_explain_free_tier_vs_pay_as_you_go_billing(self):
        import chatbot_gemini_text

        for persona in ("elo", "jinx"):
            prompt = chatbot_gemini_text.load_system_prompt(persona).lower()
            self.assertIn("pay-as-you-go", prompt)
            self.assertIn("pré-pago", prompt)
            self.assertIn("gratuito", prompt)

        manual_raw = self.tools.consult_elo_manual(topic="keys", open_panel=False)
        manual_data = json.loads(manual_raw)
        manual_blob = json.dumps(manual_data, ensure_ascii=False).lower()
        self.assertIn("pay-as-you-go", manual_blob)
        self.assertIn("pré-pago", manual_blob)
        self.assertIn("google cloud", manual_blob)

        fake_key = "AIzaSyValidLookingFakeKeyForBilling1234"
        self.config.add_api_key(fake_key, label="Principal", make_active=True, status="available")
        raw = self.tools.run_elo_doctor(
            include_network=False,
            open_panel=False,
            error_context="429 RESOURCE_EXHAUSTED cota gratuita acabando rápido",
        )
        doctor_data = json.loads(raw)
        doctor_blob = json.dumps(doctor_data, ensure_ascii=False).lower()
        self.assertIn("pay-as-you-go", doctor_blob)
        self.assertIn("pré-pago", doctor_blob)

    def test_doctor_categorizes_log_incidents_and_verifies_local_engine_vs_google(self):
        fake_key = "AIzaSyValidLookingFakeKeyForLogAnalysis123"
        self.config.add_api_key(fake_key, label="Principal", make_active=True, status="available")
        log_dir = self.data / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / "elo_desktop.log").write_text(
            "\n".join([
                "2026-11-15 00:10:01 WARNING [CHAT/FALLBACK] Modelo gemini-3.7-flash falhou (429 RESOURCE_EXHAUSTED). Tentando gemini-3.6-flash",
                "2026-11-15 00:10:03 WARNING [CHAT/FALLBACK] Modelo gemini-3.8-flash falhou (503 UNAVAILABLE).",
                "2026-11-15 00:10:05 ERROR TimeoutError: ReadTimeout on generativelanguage.googleapis.com",
            ]) + "\n",
            encoding="utf-8",
        )

        raw = self.tools.run_elo_doctor(include_network=False, open_panel=False, error_context="Jinx estamos tendo algum problema?")
        payload = json.loads(raw)
        self.assertEqual(payload["primary_origin"], "google_provider_external")
        log_analysis = payload.get("log_analysis")
        self.assertIsInstance(log_analysis, dict)
        self.assertGreaterEqual(log_analysis.get("lines_scanned", 0), 3)
        self.assertGreaterEqual(log_analysis.get("google_external_count", 0), 2)
        self.assertTrue(any("gemini-3.7-flash" in str(m) for m in log_analysis.get("affected_models", [])))
        self.assertIn("log_path", log_analysis)
        self.assertIn("motor local", payload["agent_briefing"].lower())

    def test_doctor_reports_webcam_microphone_and_echo_repetition_warning(self):
        fake_key = "AIzaSyValidLookingFakeKeyForAudioCheck123"
        self.config.add_api_key(fake_key, label="Principal", make_active=True, status="available")

        self.doctor.record_audio_health(
            device_label="HD Pro Webcam C920 (046d:082d)",
            issue_type="echo_feedback",
            detail="Microfone de webcam captando retorno das caixas acústicas e repetindo transcrições.",
        )
        raw = self.tools.run_elo_doctor(include_network=False, open_panel=False)
        payload = json.loads(raw)
        mic_check = next((c for c in payload["checks"] if c["id"] == "microphone_audio"), None)
        self.assertIsNotNone(mic_check)
        self.assertEqual(mic_check["status"], "warning")
        self.assertIn("webcam", mic_check["detail"].lower())

    def test_live_audio_anomaly_detector_identifies_echo_repetition_and_webcam_mic(self):
        # 1. Assistant voice leaking back into microphone -> echo_feedback
        echo_res = self.ws.detect_live_audio_anomaly(
            user_text="sim claro eu ja abri o painel de controle para voce agora mesmo",
            recent_assistant_text="Sim, claro, eu já abri o Painel de Controle para você agora mesmo.",
            device_label="Microfone Realtek High Definition Audio",
        )
        self.assertIsNotNone(echo_res)
        self.assertEqual(echo_res["issue_type"], "echo_feedback")

        # 2. Stuttered/repeating capture on webcam microphone -> repetition/webcam warning
        rep_res = self.ws.detect_live_audio_anomaly(
            user_text="jinx abre o youtube jinx abre o youtube",
            recent_assistant_text="Boa noite! Como posso ajudar?",
            device_label="Logitech Webcam C270 Microphone",
        )
        self.assertIsNotNone(rep_res)
        self.assertIn(rep_res["issue_type"], ("mic_repetition", "webcam_mic_degraded"))

        # 3. Clean speech on normal headset -> None
        clean_res = self.ws.detect_live_audio_anomaly(
            user_text="Jinx, qual a previsão do tempo hoje em Curitiba?",
            recent_assistant_text="Estou aqui e pronta para te ajudar.",
            device_label="Headset HyperX Cloud Alpha",
        )
        self.assertIsNone(clean_res)

    def test_expanded_manual_covers_soul_folders_billing_audio_and_matches_real_dom_ids(self):
        events = []
        self.tools.set_open_settings_panel_callback(events.append)

        # SOUL da Jinx must open tab='soul' and highlight='setting-jinx-soul' (not voice!)
        soul_data = json.loads(self.tools.consult_elo_manual("como editar a personalidade soul da jinx"))
        self.assertEqual(soul_data["tab"], "soul")
        self.assertEqual(soul_data["highlight"], "setting-jinx-soul")

        # Pastas autorizadas -> setting-allowed-paths
        folders_data = json.loads(self.tools.consult_elo_manual("configurar pastas autorizadas"))
        self.assertEqual(folders_data["tab"], "general")
        self.assertEqual(folders_data["highlight"], "setting-allowed-paths")

        # Billing / Pay-as-you-go -> general + settings-aistudio-link
        billing_data = json.loads(self.tools.consult_elo_manual("ativar faturamento pay-as-you-go"))
        self.assertEqual(billing_data["tab"], "general")
        self.assertEqual(billing_data["highlight"], "settings-aistudio-link")

        # Voz da Jinx -> voice + voice-section-jinx
        jinx_voice = json.loads(self.tools.consult_elo_manual("trocar a voz da jinx"))
        self.assertEqual(jinx_voice["tab"], "voice")
        self.assertEqual(jinx_voice["highlight"], "voice-section-jinx")

        # Audio / Microfone -> highlights elo-doctor-panel
        audio_data = json.loads(self.tools.consult_elo_manual("microfone ruim dando eco"))
        self.assertEqual(audio_data["topic"], "audio")
        self.assertIn(audio_data["highlight"], ("elo-doctor-panel", "voice-section-elo"))

        # Every highlight across all MANUAL_TOPICS must exist in frontend/index.html
        index_html = (APP / "frontend" / "index.html").read_text(encoding="utf-8")
        for topic_key, entry in self.manual.MANUAL_TOPICS.items():
            hl = entry.get("highlight", "")
            if hl:
                self.assertIn(f'id="{hl}"', index_html, f"Topic '{topic_key}' references missing DOM id '{hl}'")

    def test_open_settings_and_manual_confirm_panel_opened_and_track_ui_state(self):
        import chatbot_gemini_text

        events = []
        self.tools.set_open_settings_panel_callback(events.append)

        # consult_elo_manual com open_panel=True deve confirmar no JSON que o painel JÁ foi aberto na tela
        voice_data = json.loads(self.tools.consult_elo_manual(topic="voice", open_panel=True))
        self.assertTrue(voice_data.get("panel_opened_now"))
        self.assertEqual(voice_data.get("panel_status"), "ABERTO_NA_TELA")
        self.assertIn("já", voice_data.get("instruction_to_model", "").lower())
        self.assertIn("não pergunte", voice_data.get("instruction_to_model", "").lower())

        # Estado vivo em memória e ferramenta get_ui_panel_state
        ui_raw = self.tools.get_ui_panel_state()
        ui_data = json.loads(ui_raw)
        self.assertTrue(ui_data.get("settings_open"))
        self.assertEqual(ui_data.get("active_tab"), "voice")

        # Prompt orienta explicitamente a não perguntar se quer abrir o que já abriu e checar get_ui_panel_state
        prompt = chatbot_gemini_text.load_system_prompt("elo").lower()
        self.assertIn("get_ui_panel_state", prompt)
        self.assertIn("nunca pergunte", prompt)

        # Endpoint /api/ui/state sincroniza fechamento feito pelo usuário
        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), self.ws._APIOnlyHandler)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            body = json.dumps({"settings_open": False, "active_tab": "soul", "highlight": ""}).encode("utf-8")
            headers = {
                "Origin": f"http://127.0.0.1:{port}",
                "Content-Type": "application/json",
                "Content-Length": str(len(body)),
            }
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("POST", "/api/ui/state", body=body, headers=headers)
            resp = conn.getresponse()
            res_data = json.loads(resp.read().decode("utf-8"))
            conn.close()
            self.assertEqual(resp.status, 200)
            self.assertTrue(res_data.get("ok"))
            self.assertFalse(res_data["ui_state"]["settings_open"])

            conn2 = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn2.request("GET", "/api/ui/state", headers={"Origin": f"http://127.0.0.1:{port}"})
            resp2 = conn2.getresponse()
            get_data = json.loads(resp2.read().decode("utf-8"))
            conn2.close()
            self.assertEqual(resp2.status, 200)
            self.assertFalse(get_data["ui_state"]["settings_open"])
            self.assertEqual(get_data["ui_state"]["active_tab"], "soul")

            ui_after = json.loads(self.tools.get_ui_panel_state())
            self.assertFalse(ui_after.get("settings_open"))
            self.assertEqual(ui_after.get("active_tab"), "soul")
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_audio_and_microfone_route_to_voice_section_and_prompts_distinguish_photos_from_3d_morphs(self):
        import chatbot_gemini_text

        events = []
        self.tools.set_open_settings_panel_callback(events.append)

        raw = self.tools.consult_elo_manual("microfone e audio")
        data = json.loads(raw)
        self.assertEqual(data["tab"], "voice")
        self.assertEqual(data["highlight"], "voice-section-elo")
        self.assertEqual(events[-1]["tab"], "voice")
        self.assertEqual(events[-1]["highlight"], "voice-section-elo")

        self.tools.open_settings_panel(tab="microfone", highlight_section="microfone", reason="Ajustar voz")
        self.assertEqual(events[-1]["tab"], "voice")
        self.assertEqual(events[-1]["highlight"], "voice-section-elo")

        prompt = chatbot_gemini_text.load_system_prompt("elo").lower()
        self.assertIn("search_and_project_image", prompt)
        self.assertNotIn("extensão da openai", prompt)

    def test_read_file_image_preview_hero_news_and_text_face_morph_payload_work_cleanly(self):
        # 1. Text chat face_morph callback emits 'active' for frontend WS contract
        self.config.add_api_key("AIzaSyFakeTextChatKey123456789", label="Test", make_active=True, status="available")
        emitted = []
        with patch.object(self.ws, "send_event", side_effect=emitted.append), \
             patch("google.genai.Client"):
            self.ws._get_gemini_chat("elo")
            self.tools.toggle_face_morph(True)
        self.assertTrue(any(e.get("type") == "face_morph" and e.get("active") is True for e in emitted), f"face_morph payload inválido: {emitted}")

        # 2. read_file on local PNG calls preview_and_open_local_file cleanly
        from PIL import Image
        allowed = self.data / "allowed_img"
        allowed.mkdir()
        img_file = allowed / "teste.png"
        Image.new("RGB", (16, 16), color=(0, 128, 255)).save(img_file, format="PNG")
        self.config.save_config({"permissions": {"files": True}, "allowed_paths": [str(allowed)]})
        with patch.object(self.tools, "preview_and_open_local_file", return_value="ok") as mock_prev:
            out = self.tools.read_file(str(img_file))
        self.assertIn("=== imagem:", out.lower())
        self.assertIn("miniatura visual foi projetada", out.lower())
        mock_prev.assert_called_once()

        # 3. _fetch_hero_image_for_news with entity_map hit does not crash with UnboundLocalError
        with patch("urllib.request.urlopen", side_effect=OSError("offline")), \
                patch.object(self.tools, "_create_ddgs_client") as client:
            client.return_value.images.return_value = [{"image": "https://example.org/hero.jpg"}]
            hero = self.tools._fetch_hero_image_for_news("OpenAI no Brasil hoje")
        self.assertEqual(hero, "https://example.org/hero.jpg")
        client.return_value.images.assert_called_once_with("OpenAI artificial intelligence Sam Altman", max_results=3)

    def test_run_elo_doctor_pushes_live_report_and_checks_ram_gpu_quality(self):
        doctor_events = []
        opened_events = []
        self.tools.set_doctor_report_callback(doctor_events.append)
        self.tools.set_open_settings_panel_callback(opened_events.append)
        self.tools.update_ui_panel_state(
            settings_open=False,
            active_tab="general",
            highlight="",
            graphics_profile={
                "resolvedTier": "balanced",
                "requestedMode": "auto",
                "blurMode": "soft",
                "gpuLabel": "Intel(R) HD Graphics 620",
                "isIntegratedOrSoftwareGpu": True,
                "targetFps": 60,
                "normalParticles": 2400,
                "maxFaceParticles": 28000,
            },
        )
        raw = self.tools.run_elo_doctor(include_network=False, open_panel=True)
        parsed = json.loads(raw)
        self.assertTrue(parsed["ok"])
        check_ids = {c["id"] for c in parsed["checks"]}
        self.assertIn("system_memory_cpu", check_ids)
        self.assertIn("gpu_and_quality", check_ids)
        gpu_chk = next(c for c in parsed["checks"] if c["id"] == "gpu_and_quality")
        self.assertIn("Intel(R) HD Graphics 620", gpu_chk["detail"])
        self.assertIn("Equilibrado", gpu_chk["detail"])

        self.assertEqual(len(doctor_events), 1)
        self.assertEqual(doctor_events[0]["report"]["summary"]["total"], parsed["summary"]["total"])
        self.assertEqual(opened_events[-1]["highlight"], "elo-doctor-panel")


if __name__ == "__main__":
    unittest.main()
