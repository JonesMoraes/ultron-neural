package br.com.jonesmoraes.ultron

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.os.Bundle
import android.webkit.CookieManager
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import org.json.JSONObject

class RemoteActivity : AppCompatActivity() {
    private lateinit var webView: WebView
    private lateinit var status: TextView
    private lateinit var remoteOrigin: String
    private var pendingPermission: PermissionRequest? = null
    private var reloadOnResume = false
    private var pageError = false
    private var pendingInvite: String? = null
    private var inviteDelivered = false
    private val mediaPermissions = mapOf(
        PermissionRequest.RESOURCE_AUDIO_CAPTURE to Manifest.permission.RECORD_AUDIO,
        PermissionRequest.RESOURCE_VIDEO_CAPTURE to Manifest.permission.CAMERA
    )
    private val permissionLauncher = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        completePermissionRequest()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        pendingInvite = RemoteUrlPolicy.pairingUrl(intent.getStringExtra(EXTRA_URL).orEmpty())
        val requested = pendingInvite ?: savedInstanceState?.getString("remote_origin") ?: intent.getStringExtra(EXTRA_URL).orEmpty()
        val url = RemoteUrlPolicy.pairingUrl(requested) ?: RemoteUrlPolicy.savedOrigin(requested)
        if (url == null) {
            Toast.makeText(this, "Use o QR Code ou o link gerado no computador.", Toast.LENGTH_LONG).show()
            finish()
            return
        }
        remoteOrigin = "https://${java.net.URI(url).host}"
        val layout = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; fitsSystemWindows = true }
        val toolbar = LinearLayout(this)
        toolbar.addView(Button(this).apply { text = "Voltar ao app"; setOnClickListener { finish() } })
        toolbar.addView(Button(this).apply { text = "Recarregar"; setOnClickListener { webView.reload() } })
        status = TextView(this).apply { text = "Conectando ao computador…"; setPadding(16, 8, 16, 8) }
        webView = WebView(this)
        layout.addView(toolbar)
        layout.addView(status)
        layout.addView(webView, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f))
        setContentView(layout)
        configureWebView()
        webView.loadUrl(url)
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() { finish() }
        })
    }

    private fun configureWebView() {
        webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            allowFileAccess = false
            allowContentAccess = false
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            useWideViewPort = true
            loadWithOverviewMode = true
        }
        CookieManager.getInstance().apply {
            setAcceptCookie(true)
            setAcceptThirdPartyCookies(webView, remoteOrigin.endsWith(".trycloudflare.com"))
        }
        // Remote pages never receive the local bridge, API key, or encrypted Android records.
        webView.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val allowed = RemoteUrlPolicy.canNavigate(request.url.toString(), remoteOrigin, request.isForMainFrame)
                if (!allowed && request.isForMainFrame) {
                    pageError = true
                    status.text = "Navegação bloqueada fora da conexão autorizada. Volte ao app e abra um novo convite."
                }
                return !allowed
            }

            override fun onPageStarted(view: WebView, url: String, favicon: Bitmap?) {
                denyPendingPermission()
                pageError = false
                status.text = "Conectando ao computador…"
            }

            override fun onPageFinished(view: WebView, url: String) {
                if (pageError) return
                if (RemoteUrlPolicy.sameOrigin(url, remoteOrigin) && hasPairedSession()) {
                    pendingInvite = null
                    intent.removeExtra(EXTRA_URL)
                    getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE).edit().putString("origin", remoteOrigin).apply()
                    CookieManager.getInstance().flush()
                    status.text = "PC remoto · ${java.net.URI(remoteOrigin).host}"
                } else {
                    val invite = pendingInvite
                    val token = invite?.let { RemoteUrlPolicy.tokenForPairingPage(it, url) }
                    if (token != null && !inviteDelivered) {
                        inviteDelivered = true
                        view.evaluateJavascript("""
                            (() => {
                                const input = document.getElementById('pair-token');
                                if (input) {
                                    input.value = ${JSONObject.quote(token)};
                                    input.dispatchEvent(new Event('input', {bubbles:true}));
                                } else if (document.getElementById('pair-button')?.hidden) {
                                    location.replace(${JSONObject.quote(invite)});
                                }
                            })();
                        """.trimIndent(), null)
                    }
                    status.text = if (token != null) "Toque em Vincular este navegador para concluir."
                        else "Conclua a verificação de e-mail do Cloudflare para continuar."
                }
            }

            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                if (request.isForMainFrame) connectionError()
            }

            override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, response: WebResourceResponse) {
                if (request.isForMainFrame && response.statusCode >= 400) connectionError()
            }
        }
        webView.webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(request: PermissionRequest) {
                runOnUiThread {
                    denyPendingPermission()
                    if (!trustedMediaOrigin(request) || request.resources.any { it !in mediaPermissions }) {
                        request.deny()
                        return@runOnUiThread
                    }
                    pendingPermission = request
                    val missing = request.resources.mapNotNull(mediaPermissions::get).filter {
                        ContextCompat.checkSelfPermission(this@RemoteActivity, it) != PackageManager.PERMISSION_GRANTED
                    }.distinct()
                    if (missing.isEmpty()) completePermissionRequest() else permissionLauncher.launch(missing.toTypedArray())
                }
            }

            override fun onPermissionRequestCanceled(request: PermissionRequest) {
                if (pendingPermission === request) pendingPermission = null
            }
        }
    }

    private fun trustedMediaOrigin(request: PermissionRequest): Boolean =
        !isFinishing && !isDestroyed && lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED) &&
            RemoteUrlPolicy.sameOrigin(request.origin.toString(), remoteOrigin) &&
            RemoteUrlPolicy.sameOrigin(webView.url.orEmpty(), remoteOrigin) && hasPairedSession()

    private fun completePermissionRequest() {
        val request = pendingPermission ?: return
        pendingPermission = null
        if (!trustedMediaOrigin(request)) { request.deny(); return }
        val granted = request.resources.filter { resource ->
            mediaPermissions[resource]?.let {
                ContextCompat.checkSelfPermission(this, it) == PackageManager.PERMISSION_GRANTED
            } == true
        }
        if (granted.isEmpty()) request.deny() else request.grant(granted.toTypedArray())
    }

    private fun denyPendingPermission() {
        pendingPermission?.deny()
        pendingPermission = null
    }

    private fun hasPairedSession() = CookieManager.getInstance().getCookie(remoteOrigin)
        ?.split(';')?.any { it.trim().startsWith("__Host-ultron-remote=") } == true

    private fun connectionError() {
        pageError = true
        status.text = "Conexão indisponível. Confira a internet e se o PC está ligado; se necessário, gere outro QR Code."
    }

    override fun onSaveInstanceState(outState: Bundle) {
        if (::remoteOrigin.isInitialized) outState.putString("remote_origin", remoteOrigin)
        super.onSaveInstanceState(outState)
    }

    override fun onResume() {
        super.onResume()
        if (::webView.isInitialized) {
            webView.onResume()
            if (reloadOnResume) { reloadOnResume = false; webView.loadUrl("$remoteOrigin/") }
        }
    }

    override fun onPause() {
        if (::webView.isInitialized) { CookieManager.getInstance().flush(); webView.onPause() }
        super.onPause()
    }

    override fun onStop() {
        denyPendingPermission()
        if (::webView.isInitialized && hasPairedSession() && RemoteUrlPolicy.sameOrigin(webView.url.orEmpty(), remoteOrigin)) {
            webView.evaluateJavascript("window.dispatchEvent(new Event('pagehide'))", null)
            reloadOnResume = true
        }
        super.onStop()
    }

    override fun onDestroy() {
        denyPendingPermission()
        if (::webView.isInitialized) {
            webView.stopLoading()
            (webView.parent as? android.view.ViewGroup)?.removeView(webView)
            webView.destroy()
        }
        super.onDestroy()
    }

    companion object {
        const val EXTRA_URL = "remote_url"
        private const val PREFERENCES = "remote_connection"
        fun lastOrigin(context: Context): String? = context.getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)
            .getString("origin", null)?.let(RemoteUrlPolicy::savedOrigin)
    }
}
