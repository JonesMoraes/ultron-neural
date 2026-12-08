package br.com.jonesmoraes.ultron.conversation

import android.util.Base64
import org.json.JSONObject
import org.json.JSONArray
import java.time.Instant
import java.time.temporal.ChronoUnit

sealed interface GeminiLiveEvent {
    data object SetupComplete : GeminiLiveEvent
    data class AudioChunk(val base64: String) : GeminiLiveEvent
    data class Transcript(val role: String, val text: String) : GeminiLiveEvent
    data object TurnComplete : GeminiLiveEvent
    data class Failure(val message: String) : GeminiLiveEvent
}

object GeminiLiveProtocol {
    const val MODEL = "gemini-3.8-live"
    const val SYSTEM_INSTRUCTION = "Você é o ULTRON Neural, um assistente pessoal prestativo. Responda em português quando o usuário escrever em português."
    const val WEBSOCKET_URL = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContentConstrained"
    const val TOKEN_URL = "https://generativelanguage.googleapis.com/v1beta/auth_tokens"

    fun setupFrame(systemInstruction: String): String = JSONObject()
        .put("setup", JSONObject()
            .put("model", "models/$MODEL")
            .put("generationConfig", JSONObject().put("responseModalities", JSONArray().put("AUDIO")))
            .put("systemInstruction", JSONObject().put("parts", JSONArray().put(JSONObject().put("text", systemInstruction))))
            .put("inputAudioTranscription", JSONObject())
            .put("outputAudioTranscription", JSONObject()))
        .toString()

    fun tokenRequestBody(systemInstruction: String = SYSTEM_INSTRUCTION): String {
        val now = Instant.now()
        val setup = JSONObject()
            .put("model", "models/$MODEL")
            .put("generationConfig", JSONObject().put("responseModalities", JSONArray().put("AUDIO")))
            .put("systemInstruction", JSONObject().put("parts", JSONArray().put(JSONObject().put("text", systemInstruction))))
            .put("inputAudioTranscription", JSONObject())
            .put("outputAudioTranscription", JSONObject())
        return JSONObject()
            .put("uses", 1)
            .put("expireTime", now.plus(30, ChronoUnit.MINUTES).toString())
            .put("newSessionExpireTime", now.plus(1, ChronoUnit.MINUTES).toString())
            .put("bidiGenerateContentSetup", setup)
            .toString()
    }

    fun audioFrame(pcm16Base64: String): String = JSONObject()
        .put("realtimeInput", JSONObject().put("audio", JSONObject()
            .put("mimeType", "audio/pcm;rate=16000").put("data", pcm16Base64)))
        .toString()

    fun parseServerMessage(raw: String): List<GeminiLiveEvent> {
        val root = JSONObject(raw)
        if (root.has("setupComplete")) return listOf(GeminiLiveEvent.SetupComplete)
        root.optJSONObject("error")?.let { error ->
            return listOf(GeminiLiveEvent.Failure("O Gemini encerrou a sessão de voz. Confira a chave e tente de novo."))
        }
        val serverContent = root.optJSONObject("serverContent") ?: return emptyList()
        val events = mutableListOf<GeminiLiveEvent>()
        serverContent.optJSONObject("inputTranscription")?.optString("text")?.trim()
            ?.takeIf(String::isNotEmpty)?.let { events += GeminiLiveEvent.Transcript("user", it) }
        serverContent.optJSONObject("outputTranscription")?.optString("text")?.trim()
            ?.takeIf(String::isNotEmpty)?.let { events += GeminiLiveEvent.Transcript("assistant", it) }
        val parts = serverContent.optJSONObject("modelTurn")?.optJSONArray("parts")
        if (parts != null) for (index in 0 until parts.length()) {
            val inlineData = parts.optJSONObject(index)?.optJSONObject("inlineData") ?: continue
            val data = inlineData.optString("data")
            if (data.isNotBlank()) events += GeminiLiveEvent.AudioChunk(data)
        }
        if (serverContent.optBoolean("turnComplete")) events += GeminiLiveEvent.TurnComplete
        if (serverContent.optBoolean("interrupted")) events += GeminiLiveEvent.TurnComplete
        return events
    }

    fun decodePcm16(base64: String): ByteArray = Base64.decode(base64, Base64.DEFAULT)

}
