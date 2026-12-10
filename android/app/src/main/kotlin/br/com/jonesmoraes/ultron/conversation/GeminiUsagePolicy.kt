package br.com.jonesmoraes.ultron.conversation

import java.time.YearMonth

data class UsageSnapshot(
    val month: String,
    val textTokensUsed: Long = 0,
    val voiceSecondsUsed: Long = 0,
    val textTokenLimit: Long? = null,
    val voiceMinuteLimit: Long? = null
)

interface UsageStateStore {
    fun read(): UsageSnapshot
    fun write(snapshot: UsageSnapshot)
}

class InMemoryUsageStateStore(initial: UsageSnapshot? = null) : UsageStateStore {
    private var state = initial ?: UsageSnapshot(YearMonth.now().toString())
    @Synchronized override fun read() = state
    @Synchronized override fun write(snapshot: UsageSnapshot) { state = snapshot }
}

class GeminiUsagePolicy(
    private val store: UsageStateStore,
    private val currentMonth: () -> YearMonth = { YearMonth.now() }
) {
    @Synchronized
    fun snapshot(): UsageSnapshot = normalizedState()

    @Synchronized
    fun configureLimits(textTokenLimit: Long?, liveMinuteLimit: Long?) {
        require(textTokenLimit == null || textTokenLimit in 1..MAX_TEXT_TOKEN_LIMIT) { "Informe um limite de tokens válido (maior que zero)." }
        require(liveMinuteLimit == null || liveMinuteLimit in 1..MAX_VOICE_MINUTES) { "Informe um limite mensal de voz válido (maior que zero)." }
        val old = normalizedState()
        store.write(old.copy(textTokenLimit = textTokenLimit, voiceMinuteLimit = liveMinuteLimit))
    }

    @Synchronized
    fun canSendText(): Boolean {
        val state = normalizedState()
        return state.textTokenLimit?.let { state.textTokensUsed < it } ?: true
    }

    @Synchronized
    fun recordTextTokens(tokens: Long): String? {
        require(tokens >= 0) { "O uso de tokens não pode ser negativo." }
        val current = normalizedState()
        val state = current.copy(textTokensUsed = saturatedAdd(current.textTokensUsed, tokens))
        store.write(state)
        return warning(state.textTokensUsed, state.textTokenLimit, "tokens de texto")
    }

    @Synchronized
    fun canStartVoice(): Boolean {
        val state = normalizedState()
        return state.voiceMinuteLimit?.let { state.voiceSecondsUsed < it * 60 } ?: true
    }

    @Synchronized
    fun canContinueVoice(sessionSeconds: Long): Boolean {
        val state = normalizedState()
        return state.voiceMinuteLimit?.let { saturatedAdd(state.voiceSecondsUsed, sessionSeconds.coerceAtLeast(0)) < it * 60 } ?: true
    }

    @Synchronized
    fun recordVoiceSeconds(seconds: Long): String? {
        require(seconds >= 0) { "O uso de voz não pode ser negativo." }
        val current = normalizedState()
        val state = current.copy(voiceSecondsUsed = saturatedAdd(current.voiceSecondsUsed, seconds))
        store.write(state)
        return warning(state.voiceSecondsUsed, state.voiceMinuteLimit?.times(60), "minutos de voz", secondsPerUnit = 60)
    }

    private fun normalizedState(): UsageSnapshot {
        val state = store.read()
        val month = currentMonth().toString()
        if (state.month == month) return state
        return UsageSnapshot(month, textTokenLimit = state.textTokenLimit, voiceMinuteLimit = state.voiceMinuteLimit).also(store::write)
    }

    private fun warning(used: Long, limit: Long?, description: String, secondsPerUnit: Long = 1): String? {
        if (limit == null || limit <= 0) return null
        if (used >= limit) return "Seu limite mensal de $description foi atingido. Ajuste o limite em Uso ou aguarde o próximo mês."
        if (used.toDouble() / limit.toDouble() >= 0.8) {
            val displayUnit = if (secondsPerUnit == 60L) "minutos" else description
            return "Você já usou 80% do limite mensal de $displayUnit definido neste aparelho."
        }
        return null
    }

    private fun saturatedAdd(left: Long, right: Long): Long =
        if (Long.MAX_VALUE - left < right) Long.MAX_VALUE else left + right

    private companion object {
        const val MAX_TEXT_TOKEN_LIMIT = 1_000_000_000_000_000L
        const val MAX_VOICE_MINUTES = Long.MAX_VALUE / 60
    }
}
