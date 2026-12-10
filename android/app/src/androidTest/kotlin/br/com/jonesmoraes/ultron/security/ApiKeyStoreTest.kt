package br.com.jonesmoraes.ultron.security

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class ApiKeyStoreTest {
    private lateinit var store: ApiKeyStore

    @Before
    fun setUp() {
        store = ApiKeyStore(InstrumentationRegistry.getInstrumentation().targetContext)
        store.delete()
    }

    @Test
    fun savesAndReadsKeyWithoutExposingItThroughConfiguredFlag() {
        store.save("ultron-test-key-not-a-real-credential")

        assertTrue(store.isConfigured())
        assertEquals("ultron-test-key-not-a-real-credential", store.read())
    }

    @Test
    fun deletesKeyAndReturnsToUnconfiguredState() {
        store.save("ultron-test-key-not-a-real-credential")
        store.delete()

        assertFalse(store.isConfigured())
        assertNull(store.read())
    }

    @Test(expected = IllegalArgumentException::class)
    fun refusesBlankKey() {
        store.save("  \n ")
    }
}
