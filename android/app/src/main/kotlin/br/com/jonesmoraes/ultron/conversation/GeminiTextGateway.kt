package br.com.jonesmoraes.ultron.conversation

data class GeminiTextResponse(
    val statusCode: Int,
    val text: String? = null,
    val totalTokens: Long? = null,
    val errorMessage: String? = null,
    val errorStatus: String? = null,
    val errorReason: String? = null
)
data class GeminiTextReply(val text: String, val usageWarning: String? = null)

data class GeminiTextTurn(val role: String, val text: String)

fun interface GeminiTextTransport {
    fun generateContent(model: String, apiKey: String, history: List<GeminiTextTurn>, prompt: String): GeminiTextResponse
}

class GeminiTextException(message: String) : Exception(message)

class GeminiTextGateway(
    private val apiKeyProvider: () -> String?,
    private val transport: GeminiTextTransport,
    private val usagePolicy: GeminiUsagePolicy = GeminiUsagePolicy(InMemoryUsageStateStore())
) {
    fun reply(prompt: String, history: List<GeminiTextTurn> = emptyList()): GeminiTextReply {
        val normalizedPrompt = prompt.trim()
        if (normalizedPrompt.isEmpty()) throw GeminiTextException("Digite uma mensagem antes de enviar.")
        if (!usagePolicy.canSendText()) throw GeminiTextException("Seu limite mensal de tokens de texto foi atingido. Ajuste o limite em Uso ou aguarde o próximo mês.")
        val apiKey = apiKeyProvider()?.takeIf(String::isNotBlank)
            ?: throw GeminiTextException("Configure sua chave Gemini neste aparelho para conversar.")

        var lastRetryableStatus: Int? = null
        for (model in TEXT_MODELS) {
            val response = try {
                transport.generateContent(model, apiKey, history.takeLast(MAX_HISTORY_TURNS), normalizedPrompt)
            } catch (_: Exception) {
                throw GeminiTextException("Não foi possível conectar ao Gemini. Confira sua internet e tente novamente.")
            }

            if (response.statusCode in 200..299) {
                val text = response.text?.trim()?.takeIf(String::isNotEmpty)
                    ?: throw GeminiTextException("O Gemini retornou uma resposta vazia. Tente novamente.")
                val estimatedTokens = response.totalTokens?.coerceAtLeast(1) ?: maxOf(1, (normalizedPrompt.length + text.length) / 4L)
                return GeminiTextReply(text, usagePolicy.recordTextTokens(estimatedTokens))
            }

            if (response.statusCode in RETRYABLE_MODEL_STATUSES) {
                lastRetryableStatus = response.statusCode
                continue
            }

            throw when (response.statusCode) {
                401, 403 -> GeminiTextException("O Gemini recusou a chave. Confira ou substitua a chave configurada.")
                429 -> GeminiTextException("A cota do Gemini foi atingida. Aguarde ou confira os limites da sua conta.")
                400 -> {
                    if (response.errorReason == "API_KEY_INVALID") {
                        GeminiTextException("O Google rejeitou a chave Gemini (API_KEY_INVALID). Confira se ela está ativa e restrita à Gemini API.")
                    } else {
                        val detail = response.errorMessage?.take(300)
                        val status = response.errorStatus?.takeIf(String::isNotBlank)
                        val diagnostic = listOfNotNull(status, detail).joinToString(": ")
                        GeminiTextException(
                            if (diagnostic.isNotBlank()) "O Gemini recusou a solicitação (HTTP 400): $diagnostic"
                            else "O Gemini recusou a solicitação (HTTP 400)."
                        )
                    }
                }
                else -> {
                    val detail = response.errorMessage?.take(300)
                    GeminiTextException(
                        if (!detail.isNullOrBlank()) "O Gemini respondeu HTTP ${response.statusCode}: $detail"
                        else "O Gemini não conseguiu processar a mensagem (HTTP ${response.statusCode})."
                    )
                }
            }
        }

        throw when (lastRetryableStatus) {
            429 -> GeminiTextException("A cota do Gemini foi atingida nos modelos disponíveis.")
            else -> GeminiTextException("Os modelos Gemini aprovados não estão disponíveis agora. Tente novamente mais tarde.")
        }
    }

    companion object {
        private val TEXT_MODELS = listOf("gemini-3.7-flash", "gemini-3.8-flash", "gemini-3.6-flash")
        private val RETRYABLE_MODEL_STATUSES = setOf(404, 429, 500, 502, 503, 504)
        const val MAX_HISTORY_TURNS = 20
    }
}
