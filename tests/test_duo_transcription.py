import asyncio
import json
import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace

from google.genai import types

import ws_server


class DuoTranscriptionTests(unittest.IsolatedAsyncioTestCase):
    async def test_voice_channel_returns_one_transcript_and_drops_model_output(self):
        events = []
        audio_received = asyncio.Event()

        class Browser:
            async def send(self, raw):
                events.append(json.loads(raw))

            async def __aiter__(self):
                yield '{"type":"audio","data":"AAE="}'
                await asyncio.Event().wait()

        class Upstream:
            async def send_realtime_input(self, *, audio):
                if audio.data == b"\x00\x01":
                    audio_received.set()

            async def receive(self):
                await audio_received.wait()
                for content in [
                    types.LiveServerContent(input_transcription=types.Transcription(text="Jinx, ")),
                    types.LiveServerContent(input_transcription=types.Transcription(text="pergunte ao Ultron.")),
                    types.LiveServerContent(
                        turn_complete=True, output_transcription=types.Transcription(text="Fala descartada"),
                        model_turn=types.Content(parts=[types.Part.from_bytes(data=b"\x00\x00", mime_type="audio/pcm")]),
                    ),
                ]:
                    yield types.LiveServerMessage(server_content=content)
                yield types.LiveServerMessage(go_away=types.LiveServerGoAway())

        @asynccontextmanager
        async def connect(**kwargs):
            yield Upstream()

        client = SimpleNamespace(aio=SimpleNamespace(live=SimpleNamespace(connect=connect)))
        outcome = await asyncio.wait_for(
            ws_server._run_duo_transcription(Browser(), client, "gemini-3.8-live", None, False), timeout=2,
        )
        self.assertEqual(outcome, "upstream_closed")
        self.assertEqual([event["type"] for event in events], ["ready", "duo_transcript"])
        self.assertIn("pergunte ao", events[1]["text"])
