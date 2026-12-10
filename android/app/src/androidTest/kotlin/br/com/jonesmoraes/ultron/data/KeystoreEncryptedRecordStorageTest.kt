package br.com.jonesmoraes.ultron.data

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class KeystoreEncryptedRecordStorageTest {
    @Test
    fun persistsAcrossStorageInstancesAndDoesNotWritePlaintext() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val file = context.getFileStreamPath("ultron-local-records.bin")
        file.delete()
        val repository = LocalDataRepository(KeystoreEncryptedRecordStorage(context))
        repository.create(RecordCategory.DIARY, "Nota teste", "conteudo-ultron-nao-criptografado")

        val rawBytes = file.readBytes()
        val reopened = LocalDataRepository(KeystoreEncryptedRecordStorage(context))

        assertFalse(String(rawBytes, Charsets.ISO_8859_1).contains("conteudo-ultron-nao-criptografado"))
        assertEquals("conteudo-ultron-nao-criptografado", reopened.list(RecordCategory.DIARY).single().content)
        assertTrue(file.delete())
    }
}
