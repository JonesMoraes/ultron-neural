package br.com.jonesmoraes.ultron

import android.content.Intent
import android.view.View
import android.view.ViewGroup
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.ByteArrayInputStream
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

@RunWith(AndroidJUnit4::class)
class RemotePairingActivityTest {
    private fun findWebView(view: View): WebView? {
        if (view is WebView) return view
        if (view is ViewGroup) for (index in 0 until view.childCount) {
            findWebView(view.getChildAt(index))?.let { return it }
        }
        return null
    }

    @Test fun rendersPairingAndRestoresInviteAfterAuthenticationRedirect() {
        val origin = "https://ultron-instrumented.trycloudflare.com"
        val token = "A".repeat(43)
        val intent = Intent(ApplicationProvider.getApplicationContext(), RemoteActivity::class.java)
            .putExtra(RemoteActivity.EXTRA_URL, "$origin/remote/pair#$token")
        val loaded = CountDownLatch(1)
        ActivityScenario.launch<RemoteActivity>(intent).use { scenario ->
            scenario.onActivity { activity ->
                val web = findWebView(activity.window.decorView)!!
                val original = web.webViewClient
                web.stopLoading()
                web.webViewClient = object : WebViewClient() {
                    override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse {
                        // A deterministic protected-page fixture: no production authentication is bypassed.
                        val html = "<html><meta name='viewport' content='width=device-width'><body style='background:#101421;color:white'><h1>Vincular ULTRON</h1><form><input id='pair-token'><button>Vincular este navegador</button></form></body></html>"
                        return WebResourceResponse("text/html", "UTF-8", ByteArrayInputStream(html.toByteArray()))
                    }
                    override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) =
                        original.shouldOverrideUrlLoading(view, request)
                    override fun onPageFinished(view: WebView, url: String) {
                        original.onPageFinished(view, url)
                        if (url == "$origin/remote/pair") loaded.countDown()
                    }
                }
                web.loadUrl("$origin/remote/pair")
            }
            assertTrue("Pairing page did not render", loaded.await(15, TimeUnit.SECONDS))
            var value: String? = null
            for (attempt in 0 until 30) {
                val read = CountDownLatch(1)
                scenario.onActivity { activity ->
                    val web = findWebView(activity.window.decorView)!!
                    assertTrue("Remote WebView has zero height", web.height > 0)
                    web.evaluateJavascript("document.getElementById('pair-token').value") { result ->
                        value = result
                        read.countDown()
                    }
                }
                assertTrue(read.await(2, TimeUnit.SECONDS))
                if (value == "\"$token\"") break
                Thread.sleep(100)
            }
            assertEquals("Invite lost after redirect", "\"$token\"", value)
        }
    }
}
