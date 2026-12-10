package br.com.jonesmoraes.ultron.data

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class KeystoreEncryptedRecordStorage(context: Context) : LocalRecordStorage {
    private val dataFile = File(context.applicationContext.filesDir, DATA_FILE_NAME)
    private val keyStore = KeyStore.getInstance(ANDROID_KEYSTORE).apply { load(null) }

    @Synchronized
    override fun readAll(): List<LocalRecord> {
        if (!dataFile.exists()) return emptyList()
        val encoded = dataFile.readBytes()
        require(encoded.size > IV_LENGTH) { "Os dados locais do ULTRON estão incompletos." }
        val iv = encoded.copyOfRange(0, IV_LENGTH)
        val ciphertext = encoded.copyOfRange(IV_LENGTH, encoded.size)
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.DECRYPT_MODE, getOrCreateKey(), GCMParameterSpec(TAG_LENGTH_BITS, iv))
        val json = JSONObject(String(cipher.doFinal(ciphertext), Charsets.UTF_8))
        val array = json.optJSONArray("records") ?: JSONArray()
        return (0 until array.length()).mapNotNull { index -> array.optJSONObject(index)?.toLocalRecord() }
    }

    @Synchronized
    override fun writeAll(records: List<LocalRecord>) {
        val array = JSONArray()
        records.forEach { record -> array.put(record.toJson()) }
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey())
        val encrypted = cipher.doFinal(JSONObject().put("records", array).toString().toByteArray(Charsets.UTF_8))
        val temporary = File(dataFile.parentFile, "$DATA_FILE_NAME.tmp")
        temporary.writeBytes(cipher.iv + encrypted)
        try {
            try {
                Files.move(temporary.toPath(), dataFile.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE)
            } catch (_: AtomicMoveNotSupportedException) {
                Files.move(temporary.toPath(), dataFile.toPath(), StandardCopyOption.REPLACE_EXISTING)
            }
        } catch (error: Exception) {
            temporary.delete()
            throw IllegalStateException("Não foi possível concluir a gravação local do ULTRON.", error)
        }
    }

    private fun getOrCreateKey(): SecretKey {
        (keyStore.getEntry(KEY_ALIAS, null) as? KeyStore.SecretKeyEntry)?.let { return it.secretKey }
        val generator = KeyGenerator.getInstance("AES", ANDROID_KEYSTORE)
        generator.init(android.security.keystore.KeyGenParameterSpec.Builder(
            KEY_ALIAS,
            android.security.keystore.KeyProperties.PURPOSE_ENCRYPT or android.security.keystore.KeyProperties.PURPOSE_DECRYPT
        ).setBlockModes("GCM").setEncryptionPaddings("NoPadding").setKeySize(256).build())
        return generator.generateKey()
    }

    private fun LocalRecord.toJson() = JSONObject()
        .put("id", id).put("category", category.name).put("title", title).put("content", content)
        .put("createdAt", createdAt).put("updatedAt", updatedAt).put("version", version)

    private fun JSONObject.toLocalRecord() = LocalRecord(
        id = getString("id"), category = RecordCategory.valueOf(getString("category")),
        title = getString("title"), content = getString("content"), createdAt = getLong("createdAt"),
        updatedAt = getLong("updatedAt"), version = getLong("version")
    )

    companion object {
        private const val ANDROID_KEYSTORE = "AndroidKeyStore"
        private const val KEY_ALIAS = "ultron_local_records_v1"
        private const val DATA_FILE_NAME = "ultron-local-records.bin"
        private const val TRANSFORMATION = "AES/GCM/NoPadding"
        private const val IV_LENGTH = 12
        private const val TAG_LENGTH_BITS = 128
    }
}
