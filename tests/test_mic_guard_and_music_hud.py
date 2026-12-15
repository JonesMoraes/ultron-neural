"""Testes TDD para:
1. Retorno instantâneo do microfone no modo Anti Retorno Mic (audio-capture-guard.ts).
"""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

NODE = shutil.which("node")

import elo_tools


class TestMicGuard(unittest.TestCase):
    def setUp(self):
        elo_tools.clear_recent_execution_guards()

    @unittest.skipUnless(NODE, "Node.js necessário")
    def test_strict_speech_mute_returns_mic_immediately_after_ai_stops_without_chopping_voice(self):
        # Usa tsx/esbuild via frontend/node_modules para executar o audio-capture-guard.ts real
        guard_ts = ROOT / "frontend" / "src" / "audio-capture-guard.ts"
        esbuild_js = ROOT / "frontend" / "node_modules" / "esbuild" / "lib" / "main.js"
        script = f"""
import esbuild from {json.dumps(esbuild_js.as_uri())};
import fs from 'node:fs';
const src = fs.readFileSync({json.dumps(str(guard_ts))}, 'utf8');
const out = await esbuild.transform(src, {{ loader: 'ts', format: 'esm' }});
const modUrl = 'data:text/javascript;base64,' + Buffer.from(out.code).toString('base64');
const {{ createAudioCaptureGuard }} = await import(modUrl);

const guard = createAudioCaptureGuard({{
  deviceLabel: 'Logitech HD Pro Webcam C920',
  sampleRate: 16000,
  strictSpeechMute: true,
}});

// Gera frame de 1024 amostras (64ms) com sinal suave de fala / consoante 's'/'f' (ZCR alto)
function makeFrame(amp, flipEvery = 2) {{
  const buf = new Float32Array(1024);
  for (let i = 0; i < buf.length; i++) {{
    buf[i] = ((Math.floor(i / flipEvery) % 2) === 0 ? 1 : -1) * amp;
  }}
  return buf;
}}

// 1. Enquanto Elo fala: microfone 100% cortado (zero eco)
const whileAi = guard.processFrame({{
  samples: makeFrame(0.15, 8),
  assistantSpeaking: true,
  assistantOutputRms: 0.20,
  nowMs: 1000,
}});

// 2. Elo terminou de falar (t=1064ms) e 30ms depois (t=1094ms) usuário começa a falar suave ('Fecha...')
const endEdge = guard.processFrame({{
  samples: makeFrame(0.010, 1), // consoante fricativa 'f'/'s' (ZCR alto) e volume baixo
  assistantSpeaking: false,
  assistantOutputRms: 0.0,
  nowMs: 1064,
}});

const after30ms = guard.processFrame({{
  samples: makeFrame(0.010, 1), // 30ms depois do fim da fala do Elo
  assistantSpeaking: false,
  assistantOutputRms: 0.0,
  nowMs: 1094,
}});

console.log(JSON.stringify({{
  whileAiSuppressed: whileAi.suppressed,
  whileAiGain: whileAi.appliedGain,
  after30msSuppressed: after30ms.suppressed,
  after30msGain: after30ms.appliedGain,
  after30msPreRollCount: after30ms.preRollFrames.length,
}}));
"""
        res = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=15)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout.strip())
        self.assertTrue(data["whileAiSuppressed"], "Durante fala do Elo, Anti Retorno Mic deve cortar o mic")
        self.assertEqual(data["whileAiGain"], 0)
        self.assertFalse(data["after30msSuppressed"], "30ms após Elo parar de falar, microfone deve retornar aberto imediatamente sem atraso")
        self.assertEqual(data["after30msGain"], 1)
        self.assertEqual(data["after30msPreRollCount"], 0, "Não deve disparar rajada de pre-roll acumulada no modo Anti Retorno Mic")

    @unittest.skipUnless(NODE, "Node.js necessário")
    def test_open_mic_mode_keeps_gate_open_across_450ms_inter_word_pause(self):
        guard_ts = ROOT / "frontend" / "src" / "audio-capture-guard.ts"
        esbuild_js = ROOT / "frontend" / "node_modules" / "esbuild" / "lib" / "main.js"
        script = f"""
import esbuild from {json.dumps(esbuild_js.as_uri())};
import fs from 'node:fs';
const src = fs.readFileSync({json.dumps(str(guard_ts))}, 'utf8');
const out = await esbuild.transform(src, {{ loader: 'ts', format: 'esm' }});
const modUrl = 'data:text/javascript;base64,' + Buffer.from(out.code).toString('base64');
const {{ createAudioCaptureGuard }} = await import(modUrl);

const guard = createAudioCaptureGuard({{
  deviceLabel: 'Padrão - Microfone (2- fifine Microphone) (3142:a010)',
  sampleRate: 48000,
  strictSpeechMute: false,
}});

function makeFrame(amp, flipEvery = 4) {{
  const buf = new Float32Array(2048);
  for (let i = 0; i < buf.length; i++) {{
    buf[i] = ((Math.floor(i / flipEvery) % 2) === 0 ? 1 : -1) * amp;
  }}
  return buf;
}}

// 1. Usuário começa a falar ("Pula...") em t=1000ms
const firstWord = guard.processFrame({{
  samples: makeFrame(0.05),
  assistantSpeaking: false,
  assistantOutputRms: 0,
  nowMs: 1000,
}});

// 2. Pausa natural de 450ms entre palavras ("... essa música") em t=1450ms
const midPause = guard.processFrame({{
  samples: makeFrame(0.002),
  assistantSpeaking: false,
  assistantOutputRms: 0,
  nowMs: 1450,
}});

console.log(JSON.stringify({{
  firstWordSuppressed: firstWord.suppressed,
  midPauseSuppressed: midPause.suppressed,
  midPauseGain: midPause.appliedGain,
}}));
"""
        res = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=15)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout.strip())
        self.assertFalse(data["firstWordSuppressed"])
        self.assertFalse(data["midPauseSuppressed"], "Pausa de 450ms entre palavras no modo MIC ABERTO não pode fechar o gate e cortar sílabas")
        self.assertEqual(data["midPauseGain"], 1)

    def test_main_ts_uses_clean_unity_gain_for_dedicated_mic_and_anti_aliasing_downsample(self):
        main_ts = (ROOT / "frontend" / "src" / "main.ts").read_text(encoding="utf-8")
        codec = (ROOT / "frontend" / "src" / "live-audio-codec.ts").read_text(encoding="utf-8")
        self.assertIn('from "./live-audio-codec"', main_ts)
        self.assertNotIn("const speechGain = 1.5;", codec)
        self.assertIn("anti-aliasing", codec.lower())


    def test_close_visual_projection_interface_target_closes_only_hud(self):
        with patch.object(elo_tools, "close_application") as mock_close_app:
            events = []
            elo_tools.set_close_visual_hud_callback(lambda p: events.append(p))
            try:
                res1 = elo_tools.close_visual_projection("music_hud")
                res2 = elo_tools.close_visual_projection("mini_player")
            finally:
                elo_tools.set_close_visual_hud_callback(None)
            mock_close_app.assert_not_called()
            self.assertEqual([e["target"] for e in events], ["music_hud", "music_hud"])
            self.assertIn("recolhido", res1.lower())
            self.assertIn("recolhido", res2.lower())


    def test_external_music_detection_does_not_open_desktop_handles(self):
        import inspect
        source = inspect.getsource(elo_tools._detect_external_playing_music)
        self.assertNotIn("OpenDesktopW", source)
        self.assertNotIn("SetThreadDesktop", source)


if __name__ == "__main__":
    unittest.main()
