package br.com.jonesmoraes.ultron

import android.app.Activity
import android.content.Intent
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import androidx.webkit.WebViewAssetLoader
import androidx.webkit.WebViewClientCompat

class UltronWebViewClient(
    private val activity: Activity,
    private val assetLoader: WebViewAssetLoader
) : WebViewClientCompat() {

    override fun shouldInterceptRequest(
        view: WebView,
        request: WebResourceRequest
    ): WebResourceResponse? = assetLoader.shouldInterceptRequest(request.url)

    override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
        val uri = request.url
        if (uri.scheme == "https" && uri.host == APP_ASSET_HOST) return false
        if (uri.scheme == "https" || uri.scheme == "http") {
            activity.startActivity(Intent(Intent.ACTION_VIEW, uri))
        }
        return true
    }

    private companion object {
        const val APP_ASSET_HOST = "appassets.androidplatform.net"
    }
}
