package br.com.jonesmoraes.ultron.conversation

import org.json.JSONObject
import org.json.JSONArray
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

class HttpGeminiTextTransport(private val instructionProvider: () -> String = { SYSTEM_INSTRUCTION }) : GeminiTextTransport {
    override fun generateContent(model: String, apiKey: String, history: List<GeminiTextTurn>, prompt: String): GeminiTextResponse {
        val connection = (URL("https://generativelanguage.googleapis.com/v1beta/models/$model:generateContent")
            .openConnection() as HttpURLConnection)
        try {
            connection.requestMethod = "POST"
            connection.connectTimeout = CONNECT_TIMEOUT_MS
            connection.readTimeout = READ_TIMEOUT_MS
            connection.doOutput = true
            connection.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            connection.setRequestProperty("x-goog-api-key", apiKey)

            val contents = JSONArray()
            history.filter { it.role in setOf("user", "assistant") && it.text.isNotBlank() }.takeLast(MAX_HISTORY_TURNS)
                .forEach { turn -> contents.put(content(turn.role, turn.text)) }
            contents.put(content("user", prompt))
            val body = JSONObject()
                .put("systemInstruction", JSONObject().put("parts", JSONArray().put(JSONObject().put("text", instructionProvider()))))
                .put("contents", contents)
            connection.outputStream.use { output ->
                output.write(body.toString().toByteArray(Charsets.UTF_8))
            }

            val status = connection.responseCode
            if (status !in 200..299) {
                val errorBody = connection.errorStream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
                val error = runCatching { JSONObject(errorBody).optJSONObject("error") }.getOrNull()
                val firstDetail = error?.optJSONArray("details")?.optJSONObject(0)
                return GeminiTextResponse(
                    statusCode = status,
                    errorMessage = error?.optString("message")?.takeIf { it.isNotBlank() && it != "null" },
                    errorStatus = error?.optString("status")?.takeIf { it.isNotBlank() && it != "null" },
                    errorReason = firstDetail?.optString("reason")?.takeIf { it.isNotBlank() && it != "null" }
                )
            }
            val responseBody = connection.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() }
            val response = JSONObject(responseBody)
            val candidates = response.optJSONArray("candidates")
            val parts = candidates?.optJSONObject(0)?.optJSONObject("content")?.optJSONArray("parts")
            val text = parts?.optJSONObject(0)?.optString("text")
            val totalTokens = response.optJSONObject("usageMetadata")?.optLong("totalTokenCount")?.takeIf { it > 0 }
            return GeminiTextResponse(status, text, totalTokens)
        } catch (_: IOException) {
            throw IOException("Gemini connection failed")
        } finally {
            connection.disconnect()
        }
    }

    private companion object {
        const val CONNECT_TIMEOUT_MS = 15_000
        const val READ_TIMEOUT_MS = 30_000
        const val SYSTEM_INSTRUCTION = "Você é o ULTRON Neural, um assistente pessoal prestativo. Responda em português quando o usuário escrever em português."
        const val MAX_HISTORY_TURNS = 20
    }

    private fun content(role: String, text: String) = JSONObject()
        .put("role", if (role == "assistant") "model" else "user")
        .put("parts", JSONArray().put(JSONObject().put("text", text)))
}
