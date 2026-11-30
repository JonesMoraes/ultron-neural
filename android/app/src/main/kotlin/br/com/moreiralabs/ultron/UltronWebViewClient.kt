package br.com.moreiralabs.ultron

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.webkit.WebViewCompat

class UltronWebViewClient(
    private val activity: Activity,
    private val allowedHosts: Set<String>,
    private val onNavigate: (String) -> Unit
) : WebViewClient() {

    override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
        val url = request.url
        val host = url.host?.lowercase() ?: ""
        if (host in allowedHosts || host.endsWith(".ts.net") || host.endsWith(".trycloudflare.com")) {
            onNavigate(url.toString())
            return false
        }
        // External links open in the system browser.
        activity.startActivity(Intent(Intent.ACTION_VIEW, url))
        return true
    }

    override fun onPageFinished(view: WebView, url: String?) {
        super.onPageFinished(view, url)
        onNavigate(url ?: "")
    }
}
