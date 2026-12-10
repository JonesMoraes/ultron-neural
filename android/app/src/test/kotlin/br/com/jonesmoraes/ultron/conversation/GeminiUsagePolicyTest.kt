package br.com.jonesmoraes.ultron.conversation

import java.time.YearMonth
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class GeminiUsagePolicyTest {
    @Test
    fun warnsAtEightyPercentAndBlocksTextAtTheUserConfiguredLimit() {
        val policy = GeminiUsagePolicy(InMemoryUsageStateStore(), { YearMonth.of(2026, 12) })
        policy.configureLimits(textTokenLimit = 100, liveMinuteLimit = null)

        assertNull(policy.recordTextTokens(79))
        assertNotNull(policy.recordTextTokens(1))
        assertTrue(policy.canSendText())
        policy.recordTextTokens(20)
        assertFalse(policy.canSendText())
    }

    @Test
    fun blocksVoiceAtTheMinuteLimitAndWarnsAtEightyPercent() {
        val policy = GeminiUsagePolicy(InMemoryUsageStateStore(), { YearMonth.of(2026, 12) })
        policy.configureLimits(textTokenLimit = null, liveMinuteLimit = 5)

        assertTrue(policy.canStartVoice())
        assertNull(policy.recordVoiceSeconds(239))
        assertNotNull(policy.recordVoiceSeconds(1))
        assertFalse(policy.canContinueVoice(60))
    }

    @Test
    fun resetsMonthlyUsageWhilePreservingUserLimits() {
        val store = InMemoryUsageStateStore(UsageSnapshot("2026-11", 900, 400, 1_000, 10))
        val policy = GeminiUsagePolicy(store, { YearMonth.of(2026, 12) })

        val snapshot = policy.snapshot()

        assertEquals(0L, snapshot.textTokensUsed)
        assertEquals(0L, snapshot.voiceSecondsUsed)
        assertEquals(1_000L, snapshot.textTokenLimit)
        assertEquals(10L, snapshot.voiceMinuteLimit)
    }
}
