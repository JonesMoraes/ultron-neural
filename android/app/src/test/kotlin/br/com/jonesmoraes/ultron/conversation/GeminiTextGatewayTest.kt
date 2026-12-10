package br.com.jonesmoraes.ultron.conversation

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class GeminiTextGatewayTest {
    @Test
    fun fallsBackThroughApprovedModelsAndReturnsResponseText() {
        val attemptedModels = mutableListOf<String>()
        val gateway = GeminiTextGateway(
            apiKeyProvider = { "test-key-not-a-real-credential" },
            transport = GeminiTextTransport { model, _, _, _ ->
                attemptedModels += model
                if (model == "gemini-3.6-flash") GeminiTextResponse(200, "Olá, Jones.")
                else GeminiTextResponse(404)
            }
        )

        assertEquals("Olá, Jones.", gateway.reply("Oi").text)
        assertEquals(listOf("gemini-3.7-flash", "gemini-3.8-flash", "gemini-3.6-flash"), attemptedModels)
    }

    @Test
    fun doesNotContactGeminiWithoutStoredKey() {
        var called = false
        val gateway = GeminiTextGateway(
            apiKeyProvider = { null },
            transport = GeminiTextTransport { _, _, _, _ ->
                called = true
                GeminiTextResponse(200, "unexpected")
            }
        )

        val error = runCatching { gateway.reply("Oi") }.exceptionOrNull()

        assertTrue(error is GeminiTextException)
        assertFalse(called)
    }

    @Test
    fun neverIncludesApiKeyInFailureMessage() {
        val secret = "test-key-not-a-real-credential"
        val gateway = GeminiTextGateway(
            apiKeyProvider = { secret },
            transport = GeminiTextTransport { _, _, _, _ -> GeminiTextResponse(401) }
        )

        val error = runCatching { gateway.reply("Oi") }.exceptionOrNull()

        assertTrue(error is GeminiTextException)
        assertFalse(error!!.message.orEmpty().contains(secret))
    }

    @Test
    fun forwardsRecentConversationHistoryWithTheCurrentPrompt() {
        var capturedHistory = emptyList<GeminiTextTurn>()
        val gateway = GeminiTextGateway(
            apiKeyProvider = { "test-key-not-a-real-credential" },
            transport = GeminiTextTransport { _, _, history, _ ->
                capturedHistory = history
                GeminiTextResponse(200, "Entendi.")
            }
        )

        gateway.reply("E agora?", listOf(GeminiTextTurn("user", "Guarde este contexto.")))

        assertEquals(listOf(GeminiTextTurn("user", "Guarde este contexto.")), capturedHistory)
    }

    @Test
    fun refusesTextBeforeOpeningNetworkWhenUserLimitIsReached() {
        val store = InMemoryUsageStateStore()
        val policy = GeminiUsagePolicy(store)
        policy.configureLimits(textTokenLimit = 5, liveMinuteLimit = null)
        policy.recordTextTokens(5)
        var called = false
        val gateway = GeminiTextGateway(
            apiKeyProvider = { "test-key-not-a-real-credential" },
            transport = GeminiTextTransport { _, _, _, _ ->
                called = true
                GeminiTextResponse(200, "unexpected")
            },
            usagePolicy = policy
        )

        val error = runCatching { gateway.reply("Oi") }.exceptionOrNull()

        assertTrue(error is GeminiTextException)
        assertFalse(called)
    }

    @Test
    fun displaysUsageWarningWhenTheProviderReportsEightyPercent() {
        val policy = GeminiUsagePolicy(InMemoryUsageStateStore())
        policy.configureLimits(textTokenLimit = 100, liveMinuteLimit = null)
        val gateway = GeminiTextGateway(
            apiKeyProvider = { "test-key-not-a-real-credential" },
            transport = GeminiTextTransport { _, _, _, _ -> GeminiTextResponse(200, "Resposta", totalTokens = 80) },
            usagePolicy = policy
        )

        val reply = gateway.reply("Oi")

        assertEquals("Resposta", reply.text)
        assertTrue(reply.usageWarning.orEmpty().contains("80%"))
    }
    @Test
    fun badRequestPreservesProviderDiagnosticInsteadOfLegacyGenericMessage() {
        val gateway = GeminiTextGateway(
            apiKeyProvider = { "test-key" },
            transport = GeminiTextTransport { _, _, _, _ ->
                GeminiTextResponse(400, errorMessage = "Invalid parts", errorStatus = "INVALID_ARGUMENT")
            }
        )
        val error = runCatching { gateway.reply("Oi") }.exceptionOrNull()
        assertTrue(error is GeminiTextException)
        assertEquals("O Gemini recusou a solicitação (HTTP 400): INVALID_ARGUMENT: Invalid parts", error?.message)
    }
}
