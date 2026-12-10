package br.com.jonesmoraes.ultron

import org.junit.Assert.*
import org.junit.Test

class RemoteUrlPolicyTest {
    private val token = "A".repeat(43)
    private val cloudflare = "https://ultron-example.trycloudflare.com"
    private val tailscale = "https://ultron.example-tailnet.ts.net"

    @Test fun acceptsBothProtectedTransportsAndNormalizesDefaultPort() {
        for (origin in listOf(cloudflare, tailscale)) {
            val invite = "$origin/remote/pair#$token"
            assertEquals(invite, RemoteUrlPolicy.pairingUrl(invite))
            assertEquals(invite, RemoteUrlPolicy.pairingUrl(origin + ":443/remote/pair#" + token))
            assertEquals(origin, RemoteUrlPolicy.savedOrigin("$origin/"))
        }
    }

    @Test fun rejectsMalformedOrUntrustedInvites() {
        val valid = "$cloudflare/remote/pair#$token"
        for (invalid in listOf(
            valid.replace("https:", "http:"), valid.replace("ultron-example.trycloudflare.com", "example.com"),
            valid.replace("ultron-example.trycloudflare.com", "ultron.trycloudflare.com.evil.test"),
            valid.replace("https://", "https://user:secret@"), valid.replace("/remote/pair", ":8443/remote/pair"),
            valid.replace("/remote/pair", "/remote%2fpair"), valid.replace("#$token", "?x=1#$token"),
            valid.replace(token, "bad"), "https://ts.net/remote/pair#$token", "javascript:alert(1)"
        )) assertNull(invalid, RemoteUrlPolicy.pairingUrl(invalid))
    }

    @Test fun doesNotPersistPairingTokensAsSavedConnections() {
        assertNull(RemoteUrlPolicy.savedOrigin("$cloudflare/remote/pair#$token"))
        assertNull(RemoteUrlPolicy.savedOrigin("$cloudflare/?token=$token"))
    }

    @Test fun restrictsNavigationAndMediaToTheSelectedComputer() {
        assertTrue(RemoteUrlPolicy.sameOrigin("$tailscale/remote/pair", tailscale))
        assertFalse(RemoteUrlPolicy.sameOrigin(cloudflare, tailscale))
        assertFalse(RemoteUrlPolicy.sameOrigin("https://team.cloudflareaccess.com/", cloudflare))
        assertTrue(RemoteUrlPolicy.canNavigate("https://team.cloudflareaccess.com/login", cloudflare))
        assertFalse(RemoteUrlPolicy.canNavigate("https://team.cloudflareaccess.com/login", tailscale))
        assertFalse(RemoteUrlPolicy.canNavigate("https://other.trycloudflare.com/", cloudflare))
        assertFalse(RemoteUrlPolicy.canNavigate("https://team.cloudflareaccess.com.evil.test/", cloudflare))
        assertFalse(RemoteUrlPolicy.canNavigate("https://appassets.androidplatform.net/", cloudflare))
    }

    @Test fun permitsCloudflareChallengeFramesWithoutAllowingTopLevelNavigation() {
        for (frame in listOf("about:blank", "about:srcdoc", "https://challenges.cloudflare.com/cdn-cgi/challenge-platform/")) {
            assertTrue(RemoteUrlPolicy.canNavigate(frame, cloudflare, mainFrame = false))
            assertFalse(RemoteUrlPolicy.canNavigate(frame, cloudflare))
            assertFalse(RemoteUrlPolicy.canNavigate(frame, tailscale, mainFrame = false))
        }
        assertFalse(RemoteUrlPolicy.canNavigate("https://challenges.cloudflare.com.evil.test/", cloudflare, mainFrame = false))
        assertFalse(RemoteUrlPolicy.canNavigate("file:///secret", cloudflare, mainFrame = false))
    }

    @Test fun restoresInviteOnlyOnTheSelectedPairingPage() {
        val invite = "$cloudflare/remote/pair#$token"
        assertEquals(token, RemoteUrlPolicy.tokenForPairingPage(invite, "$cloudflare/remote/pair"))
        assertNull(RemoteUrlPolicy.tokenForPairingPage(invite, "$cloudflare/cdn-cgi/access/login"))
        assertNull(RemoteUrlPolicy.tokenForPairingPage(invite, "$tailscale/remote/pair"))
    }
}
