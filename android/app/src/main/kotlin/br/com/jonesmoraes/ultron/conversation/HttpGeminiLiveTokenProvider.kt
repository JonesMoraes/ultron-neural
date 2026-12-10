package br.com.jonesmoraes.ultron.conversation

import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

class HttpGeminiLiveTokenProvider {
    fun create(apiKey: String, instruction: String = GeminiLiveProtocol.SYSTEM_INSTRUCTION): String {
        require(apiKey.isNotBlank()) { "Configure sua chave Gemini neste aparelho para usar voz." }
        val connection = (URL(GeminiLiveProtocol.TOKEN_URL).openConnection() as HttpURLConnection)
        try {
            connection.requestMethod = "POST"
            connection.connectTimeout = 12_000
            connection.readTimeout = 12_000
            connection.doOutput = true
            connection.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            connection.setRequestProperty("x-goog-api-key", apiKey)
            connection.outputStream.use { it.write(GeminiLiveProtocol.tokenRequestBody(instruction).toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            if (status !in 200..299) {
                throw GeminiTextException(when (status) {
                    401, 403 -> "O Gemini recusou a chave. Confira ou substitua a chave configurada."
                    429 -> "A cota do Gemini foi atingida. Aguarde ou confira os limites da sua conta."
                    else -> "Não foi possível iniciar a voz Gemini (HTTP $status). Tente novamente."
                })
            }
            val response = connection.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() }
            return JSONObject(response).optString("name").takeIf(String::isNotBlank)
                ?: throw GeminiTextException("O Gemini não retornou uma autorização temporária para voz.")
        } catch (error: GeminiTextException) {
            throw error
        } catch (_: Exception) {
            throw GeminiTextException("Não foi possível conectar ao Gemini para iniciar voz. Confira sua internet e tente novamente.")
        } finally {
            connection.disconnect()
        }
    }
}
