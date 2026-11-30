package br.com.moreiralabs.ultron

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.webkit.JavascriptInterface
import android.widget.Toast

class WebAppBridge(private val context: Context) {
    @JavascriptInterface
    fun isNative(): Boolean = true

    @JavascriptInterface
    fun appVersion(): String = "2.8.1"

    @JavascriptInterface
    fun openExternal(url: String?) {
        if (url.isNullOrBlank()) return
        try {
            val uri = Uri.parse(url)
            if (uri.scheme == "https" || uri.scheme == "http") {
                context.startActivity(Intent(Intent.ACTION_VIEW, uri))
            }
        } catch (_: Exception) {
        }
    }

    @JavascriptInterface
    fun share(text: String?) {
        if (text.isNullOrBlank()) return
        val intent = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_TEXT, text)
        }
        context.startActivity(Intent.createChooser(intent, null))
    }

    @JavascriptInterface
    fun toast(message: String?) {
        if (message.isNullOrBlank()) return
        Toast.makeText(context, message, Toast.LENGTH_SHORT).show()
    }
}
