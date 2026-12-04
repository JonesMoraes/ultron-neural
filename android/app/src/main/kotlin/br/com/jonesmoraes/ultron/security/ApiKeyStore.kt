package br.com.jonesmoraes.ultron.security

import android.content.Context
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey

class ApiKeyStore(context: Context) {
    private val preferences = EncryptedSharedPreferences.create(
        context.applicationContext,
        PREFERENCES_NAME,
        MasterKey.Builder(context.applicationContext)
            .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
            .build(),
        EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
        EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
    )

    @Synchronized
    fun save(apiKey: String) {
        val normalized = apiKey.trim()
        require(normalized.isNotEmpty()) { "A chave Gemini não pode ficar vazia." }
        check(preferences.edit().putString(GEMINI_KEY, normalized).commit()) {
            "Não foi possível salvar a chave Gemini no armazenamento protegido."
        }
    }

    @Synchronized
    fun read(): String? = preferences.getString(GEMINI_KEY, null)

    fun isConfigured(): Boolean = !read().isNullOrBlank()

    @Synchronized
    fun delete() {
        check(preferences.edit().remove(GEMINI_KEY).commit()) {
            "Não foi possível remover a chave Gemini do armazenamento protegido."
        }
    }

    private companion object {
        const val PREFERENCES_NAME = "ultron_gemini_credentials"
        const val GEMINI_KEY = "gemini_api_key"
    }
}
