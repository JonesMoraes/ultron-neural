package br.com.jonesmoraes.ultron.conversation

import android.content.Context
import java.time.YearMonth

class AndroidUsageStateStore(context: Context) : UsageStateStore {
    private val preferences = context.applicationContext.getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)

    @Synchronized
    override fun read() = UsageSnapshot(
        month = preferences.getString(KEY_MONTH, YearMonth.now().toString()) ?: YearMonth.now().toString(),
        textTokensUsed = preferences.getLong(KEY_TEXT_USED, 0),
        voiceSecondsUsed = preferences.getLong(KEY_VOICE_USED, 0),
        textTokenLimit = preferences.getLong(KEY_TEXT_LIMIT, 0).takeIf { it > 0 },
        voiceMinuteLimit = preferences.getLong(KEY_VOICE_LIMIT, 0).takeIf { it > 0 }
    )

    @Synchronized
    override fun write(snapshot: UsageSnapshot) {
        check(preferences.edit()
            .putString(KEY_MONTH, snapshot.month)
            .putLong(KEY_TEXT_USED, snapshot.textTokensUsed)
            .putLong(KEY_VOICE_USED, snapshot.voiceSecondsUsed)
            .putLong(KEY_TEXT_LIMIT, snapshot.textTokenLimit ?: 0)
            .putLong(KEY_VOICE_LIMIT, snapshot.voiceMinuteLimit ?: 0)
            .commit()) { "Não foi possível salvar os limites locais de uso." }
    }

    private companion object {
        const val PREFERENCES = "ultron_gemini_usage"
        const val KEY_MONTH = "month"
        const val KEY_TEXT_USED = "text_tokens_used"
        const val KEY_VOICE_USED = "voice_seconds_used"
        const val KEY_TEXT_LIMIT = "text_token_limit"
        const val KEY_VOICE_LIMIT = "voice_minute_limit"
    }
}
