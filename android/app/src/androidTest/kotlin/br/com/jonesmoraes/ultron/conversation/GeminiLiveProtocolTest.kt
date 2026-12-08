package br.com.jonesmoraes.ultron.conversation

import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class GeminiLiveProtocolTest {
    @Test
    fun nativeAndroidSerializesLivePartsAndModalitiesAsArrays() {
        val setup = org.json.JSONObject(GeminiLiveProtocol.setupFrame("Olá"))
            .getJSONObject("setup")
        assertEquals("Olá", setup.getJSONObject("systemInstruction").getJSONArray("parts").getJSONObject(0).getString("text"))
        assertEquals("AUDIO", setup.getJSONObject("generationConfig").getJSONArray("responseModalities").getString(0))
        val tokenSetup = org.json.JSONObject(GeminiLiveProtocol.tokenRequestBody()).getJSONObject("bidiGenerateContentSetup")
        assertEquals(1, tokenSetup.getJSONObject("systemInstruction").getJSONArray("parts").length())
    }

    @Test
    fun parsesTranscriptsAndPcmAudioFromLiveResponses() {
        val events = GeminiLiveProtocol.parseServerMessage(
            """{"serverContent":{"inputTranscription":{"text":"Oi"},"outputTranscription":{"text":"Olá"},"modelTurn":{"parts":[{"inlineData":{"mimeType":"audio/pcm;rate=24000","data":"AQID"}}]},"turnComplete":true}}"""
        )

        assertEquals(GeminiLiveEvent.Transcript("user", "Oi"), events[0])
        assertEquals(GeminiLiveEvent.Transcript("assistant", "Olá"), events[1])
        assertEquals(GeminiLiveEvent.AudioChunk("AQID"), events[2])
        assertEquals(GeminiLiveEvent.TurnComplete, events[3])
    }

    @Test
    fun doesNotExposeProviderErrorPayloadToTheUi() {
        val event = GeminiLiveProtocol.parseServerMessage(
            """{"error":{"message":"secret-token-must-not-be-shown","code":401}}"""
        ).single()

        assertEquals("O Gemini encerrou a sessão de voz. Confira a chave e tente de novo.", (event as GeminiLiveEvent.Failure).message)
    }
}
