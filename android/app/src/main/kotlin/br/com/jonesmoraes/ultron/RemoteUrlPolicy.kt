package br.com.jonesmoraes.ultron

import java.net.URI
import java.util.Locale

object RemoteUrlPolicy {
    private val token = Regex("[A-Za-z0-9_-]{43}")

    private fun secureUri(value: String): URI? = runCatching { URI(value.trim()) }.getOrNull()
        ?.takeIf { it.scheme.equals("https", ignoreCase = true) && it.host != null &&
            it.rawUserInfo == null && it.port in setOf(-1, 443) }

    private fun supportedHost(host: String) = host.endsWith(".ts.net") || host.endsWith(".trycloudflare.com")
    private fun origin(uri: URI) = "https://${uri.host.lowercase(Locale.ROOT)}"

    fun pairingUrl(value: String): String? {
        val uri = secureUri(value) ?: return null
        if (!supportedHost(uri.host.lowercase(Locale.ROOT)) || uri.rawPath != "/remote/pair" ||
            uri.rawQuery != null || !token.matches(uri.rawFragment.orEmpty())) return null
        return "${origin(uri)}/remote/pair#${uri.rawFragment}"
    }

    fun savedOrigin(value: String): String? {
        val uri = secureUri(value) ?: return null
        if (!supportedHost(uri.host.lowercase(Locale.ROOT)) || uri.rawPath !in setOf("", "/") ||
            uri.rawQuery != null || uri.rawFragment != null) return null
        return origin(uri)
    }

    fun sameOrigin(value: String, expectedOrigin: String): Boolean {
        val uri = secureUri(value) ?: return false
        return origin(uri) == savedOrigin(expectedOrigin)
    }

    fun tokenForPairingPage(invite: String, page: String): String? {
        val invitation = pairingUrl(invite)?.let(::URI) ?: return null
        val current = secureUri(page) ?: return null
        return invitation.rawFragment.takeIf { origin(current) == origin(invitation) &&
            current.rawPath == "/remote/pair" && current.rawQuery == null }
    }

    fun canNavigate(value: String, expectedOrigin: String, mainFrame: Boolean = true): Boolean {
        val expected = savedOrigin(expectedOrigin) ?: return false
        val cloudflare = URI(expected).host.endsWith(".trycloudflare.com")
        if (!mainFrame && cloudflare && value in setOf("about:blank", "about:srcdoc")) return true
        val uri = secureUri(value) ?: return false
        val host = uri.host.lowercase(Locale.ROOT)
        return origin(uri) == expected || (cloudflare && host.endsWith(".cloudflareaccess.com")) ||
            (!mainFrame && cloudflare && host == "challenges.cloudflare.com")
    }
}
