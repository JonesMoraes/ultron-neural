import unittest

import chatbot_gemini_text
import ws_server


class TestLiveVoiceListeningAndPtBr(unittest.TestCase):
    def test_live_connect_config_locks_pt_br_without_custom_vocabulary_hallucination(self):
        cfg = ws_server._build_live_connect_config(
            voice="Enceladus",
            system_prompt="Teste",
            all_tools=[],
            thinking_cfg=None,
            use_pt_br_hints=True,
        )
        self.assertEqual(cfg.speech_config.language_code, "pt-BR")
        self.assertEqual(cfg.input_audio_transcription.language_codes, ["pt-BR"])
        # custom_vocabulary é None para evitar alucinações agressivas de "Elo" em fonemas comuns em pt-BR
        self.assertIsNone(cfg.input_audio_transcription.custom_vocabulary)
        self.assertIsNotNone(cfg.realtime_input_config)
        aad = cfg.realtime_input_config.automatic_activity_detection
        self.assertIsNotNone(aad)
        self.assertGreaterEqual(aad.prefix_padding_ms, 320)
        self.assertGreaterEqual(aad.silence_duration_ms, 750)
        self.assertLessEqual(aad.silence_duration_ms, 950)
        self.assertIn("Conatus", ws_server._LIVE_ASR_VOCABULARY)
        self.assertIn("ULTRON", ws_server._LIVE_ASR_VOCABULARY)
        self.assertIn("JINX", ws_server._LIVE_ASR_VOCABULARY)

    def test_live_connect_config_keeps_speech_config_pt_br_even_on_transcription_fallback(self):
        cfg = ws_server._build_live_connect_config(
            voice="Kore",
            system_prompt="Teste",
            all_tools=[],
            thinking_cfg=None,
            use_pt_br_hints=False,
        )
        self.assertEqual(cfg.speech_config.language_code, "pt-BR")
        self.assertIsNotNone(cfg.realtime_input_config)

    def test_normalize_live_user_transcription_repairs_phonetic_domain_terms_and_vocative_ela(self):
        self.assertEqual(
            ws_server.normalize_live_user_transcription("como está o seu conato hoje?"),
            "como está o seu Conatus hoje?",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("manda uma tarefa para o códice"),
            "manda uma tarefa para o Codex",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Hélio, verifica o hardware do meu PC"),
            "ULTRON, verifica o hardware do meu PC",
        )
        # Must NOT corrupt chemical element "átomo de Hélio"
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Explica na lousa o átomo de Hélio"),
            "Explica na lousa o átomo de Hélio",
        )
        # Strips hallucinated vocabulary prefix if ever present
        self.assertEqual(
            ws_server.normalize_live_user_transcription(
                "Elo Maya Conatus MCP Google AI Studio Não, eu tava falando assim. Abre para mim o Spotify."
            ),
            "Não, eu tava falando assim. Abre para mim o Spotify.",
        )
        # Repairs vocative "Ela" -> "Elo" when active persona is Elo
        ws_server.set_active_persona("elo")
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Não, não. O que que você está sentindo, Ela?"),
            "Não, não. O que que você está sentindo, ULTRON?",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Tchau, ela pode desligar aí."),
            "Tchau, ULTRON pode desligar aí.",
        )
        # Must NOT corrupt 3rd-person pronoun referring to a tab/window
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Tem mais uma aba do Chrome, fecha ela também."),
            "Tem mais uma aba do Chrome, fecha ela também.",
        )

        # Repairs 'Yellow', 'Hello', 'Hélio', 'Alô', 'UOL', 'Ela' without comma -> 'Elo'
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Yellow, abre a agenda aí"),
            "ULTRON, abre a agenda aí",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Oi Yellow, tudo bem?"),
            "Oi ULTRON, tudo bem?",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("chama o Yellow pra mim"),
            "chama o ULTRON pra mim",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Hello, verifica o clima hoje"),
            "ULTRON, verifica o clima hoje",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Oi Hélio, abre o Spotify"),
            "Oi ULTRON, abre o Spotify",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Alô, abre o painel"),
            "ULTRON, abre o painel",
        )
        # 'Alê' é preservado e NÃO é corrompido para 'Elo' (evita falso positivo com apelidos normais)
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Oi, Alê, tudo bem?"),
            "Oi, Alê, tudo bem?",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Alê, qual a temperatura?"),
            "Alê, qual a temperatura?",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Oi, Helo, tudo bem?"),
            "Oi, ULTRON, tudo bem?",
        )
        # 'É, lá...' não é corrompido para 'Elo' (evita injeção indevida de Elo na fala normal)
        self.assertEqual(
            ws_server.normalize_live_user_transcription("É, lá pode ser."),
            "É, lá pode ser.",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("É lá como funciona?"),
            "É lá como funciona?",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Elo Maya Abre o Spotify pra mim."),
            "Abre o Spotify pra mim.",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Oi UOL, tudo certo?"),
            "Oi ULTRON, tudo certo?",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Oi ela tudo bem?"),
            "Oi ULTRON tudo bem?",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Ela, abre o clima"),
            "ULTRON, abre o clima",
        )

        # Negative guards: NEVER corrupt legitimate phrases/songs/colors/sites
        self.assertEqual(
            ws_server.normalize_live_user_transcription("toca Yellow do Coldplay"),
            "toca Yellow do Coldplay",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("coloca na cor yellow"),
            "coloca na cor yellow",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("escreve Hello World em Python"),
            "escreve Hello World em Python",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Alô? Tá me ouvindo?"),
            "Alô? Tá me ouvindo?",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("lê as notícias do UOL"),
            "lê as notícias do UOL",
        )

        # Repairs 'Maia' and Maya-mode vocative 'Mãe' -> 'Maya' without breaking history/family
        self.assertEqual(
            ws_server.normalize_live_user_transcription("chama a Maia por favor"),
            "chama a JINX por favor",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Maia, mostra o clima"),
            "JINX, mostra o clima",
        )
        self.assertEqual(
            ws_server.normalize_live_user_transcription("Me conta sobre a civilização maia e o Tim Maia"),
            "Me conta sobre a civilização maia e o Tim Maia",
        )
        ws_server.set_active_persona("maya")
        try:
            self.assertEqual(
                ws_server.normalize_live_user_transcription("Oi, mãe, abre a agenda"),
                "Oi, JINX, abre a agenda",
            )
            self.assertEqual(
                ws_server.normalize_live_user_transcription("Lembra de ligar para minha mãe às 18h"),
                "Lembra de ligar para minha mãe às 18h",
            )
            # Na persona Maya, pedido 'chama o ela' ou 'volta pro ela' é corrigido para 'Elo'
            self.assertEqual(
                ws_server.normalize_live_user_transcription("chama o ela"),
                "chama o ULTRON",
            )
            self.assertEqual(
                ws_server.normalize_live_user_transcription("volta pro ela"),
                "volta pro ULTRON",
            )
            # Preposição comum 'fala com ela' NÃO deve ser corrompida para 'Elo'
            self.assertEqual(
                ws_server.normalize_live_user_transcription("fala com ela"),
                "fala com ela",
            )
            self.assertEqual(
                ws_server.normalize_live_user_transcription("estou conversando com ela."),
                "estou conversando com ela.",
            )
        finally:
            ws_server.set_active_persona("elo")

    def test_bind_persona_compacts_verbose_tool_docstrings_preserving_args_and_enums(self):
        import elo_memory
        import elo_tools

        bound = elo_memory.bind_persona(elo_tools.close_visual_projection, "elo")
        self.assertLess(len(bound.__doc__ or ""), len(elo_tools.close_visual_projection.__doc__ or ""))
        self.assertIn("music_hud", bound.__doc__ or "")
        self.assertIn("target:", bound.__doc__ or "")
        bound_tasks = elo_memory.bind_persona(elo_tools.manage_agenda_tasks, "elo")
        self.assertIn("action='create'", bound_tasks.__doc__ or "")
        bound_mic = elo_memory.bind_persona(elo_tools.toggle_mic_anti_return, "elo")
        self.assertIn("enable:", bound_mic.__doc__ or "")

    def test_elo_strict_masculine_and_maya_strict_feminine_in_prompt_and_conatus(self):
        import elo_conatus
        import elo_memory
        import elo_tools

        elo_prompt = chatbot_gemini_text.load_system_prompt("elo")
        maya_prompt = chatbot_gemini_text.load_system_prompt("maya")

        self.assertIn("GÊNERO GRAMATICAL MASCULINO OBRIGATÓRIO", elo_prompt)
        self.assertIn("NUNCA use adjetivos ou flexões no feminino para si mesmo", elo_prompt)
        self.assertIn("GÊNERO GRAMATICAL FEMININO OBRIGATÓRIO", maya_prompt)

        with elo_memory.persona_scope("elo"):
            elo_conatus.set_emotion("inspirada", score=86)
            elo_dir = elo_conatus.build_vocal_directive()
            self.assertIn("inspirado", elo_dir)
            self.assertNotIn("'inspirada'", elo_dir)
            status_txt = elo_tools.get_conatus_status()
            self.assertIn("inspirado", status_txt.lower())
            self.assertNotIn("'inspirada'", status_txt.lower())

        with elo_memory.persona_scope("maya"):
            elo_conatus.set_emotion("inspirada", score=86)
            maya_dir = elo_conatus.build_vocal_directive()
            self.assertIn("inspirada", maya_dir)

    def test_system_prompt_includes_direct_acoustic_voice_channel_directive(self):
        prompt = chatbot_gemini_text.load_system_prompt("elo")
        self.assertIn("ESCUTA ACÚSTICA DIRETA", prompt)
        self.assertIn("Conatus", prompt)
        self.assertIn("Codex", prompt)

    def test_circadian_vocal_profile_switches_between_day_active_and_night_serene(self):
        from datetime import datetime
        import elo_conatus

        morning = elo_conatus.get_circadian_vocal_profile(datetime(2026, 11, 20, 8, 30))
        self.assertEqual(morning["temperament"], "alegre_ativo")
        self.assertIn("08:30", morning["time_str"])
        self.assertIn("alegre", morning["guidance"].lower())

        afternoon = elo_conatus.get_circadian_vocal_profile(datetime(2026, 11, 20, 15, 45))
        self.assertEqual(afternoon["temperament"], "alegre_ativo")
        self.assertIn("15:45", afternoon["time_str"])

        late_night = elo_conatus.get_circadian_vocal_profile(datetime(2026, 11, 20, 22, 0))
        self.assertEqual(late_night["temperament"], "calmo_sereno")
        self.assertIn("22:00", late_night["time_str"])
        self.assertIn("sereno", late_night["guidance"].lower())

        dawn = elo_conatus.get_circadian_vocal_profile(datetime(2026, 11, 20, 5, 59))
        self.assertEqual(dawn["temperament"], "calmo_sereno")

        six_am = elo_conatus.get_circadian_vocal_profile(datetime(2026, 11, 20, 6, 0))
        self.assertEqual(six_am["temperament"], "alegre_ativo")

        directive = elo_conatus.build_vocal_directive(now=datetime(2026, 11, 20, 1, 15))
        self.assertIn("RITMO CIRCADIANO & HORÁRIO ATUAL", directive)
        self.assertIn("01:15", directive)
        self.assertIn("sereno", directive.lower())


if __name__ == "__main__":
    unittest.main()
