package br.com.jonesmoraes.ultron.conversation

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class GeminiLiveProtocolTest {
    @Test
    fun usesApprovedLiveModelAndV1BetaForTheWebSocketSetup() {
        val setup = JSONObject(GeminiLiveProtocol.setupFrame("Responda em português."))
            .getJSONObject("setup")

        assertEquals("models/gemini-3.8-live", setup.getString("model"))
        assertEquals("AUDIO", setup.getJSONObject("generationConfig").getJSONArray("responseModalities").getString(0))
        assertTrue(GeminiLiveProtocol.WEBSOCKET_URL.contains("v1beta.GenerativeService.BidiGenerateContent"))
    }

    @Test
    fun tokenIsRestrictedToOneLiveSessionAndUsesTheV1BetaProvisioningEndpoint() {
        val body = JSONObject(GeminiLiveProtocol.tokenRequestBody())
        val setup = body.getJSONObject("bidiGenerateContentSetup")

        assertEquals(1, body.getInt("uses"))
        assertEquals("models/gemini-3.8-live", setup.getString("model"))
        assertEquals("AUDIO", setup.getJSONObject("generationConfig").getJSONArray("responseModalities").getString(0))
        assertTrue(GeminiLiveProtocol.TOKEN_URL.endsWith("/v1beta/auth_tokens"))
    }

    @Test
    fun audioFramesDeclareSixteenKhzPcm() {
        val frame = JSONObject(GeminiLiveProtocol.audioFrame("dGVzdA=="))
            .getJSONObject("realtimeInput")
            .getJSONObject("audio")

        assertEquals("audio/pcm;rate=16000", frame.getString("mimeType"))
        assertEquals("dGVzdA==", frame.getString("data"))
    }
}
