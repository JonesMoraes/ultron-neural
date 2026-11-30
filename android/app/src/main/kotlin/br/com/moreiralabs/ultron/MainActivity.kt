package br.com.moreiralabs.ultron

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.view.WindowManager
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.ValueCallback
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature

class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView
    private lateinit var prefs: SharedPreferences

    private val cameraPermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { }
    private val micPermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { }

    private val pairingLauncher = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        if (result.resultCode == RESULT_OK) {
            val url = result.data?.getStringExtra(PairingActivity.EXTRA_PAIR_URL)
            if (!url.isNullOrBlank()) {
                webView.loadUrl(url)
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        prefs = encryptedPrefs()
        webView = WebView(this)
        setContentView(webView)
        configureWebView()
        val origin = prefs.getString(KEY_ORIGIN, null)
        if (origin.isNullOrBlank()) {
            openPairing()
        } else {
            webView.loadUrl(origin)
        }
    }

    private fun encryptedPrefs(): SharedPreferences {
        val masterKey = MasterKey.Builder(this)
            .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
            .build()
        return EncryptedSharedPreferences.create(
            this, "ultron_secure", masterKey,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
        )
    }

    private fun configureWebView() {
        val settings = webView.settings
        settings.javaScriptEnabled = true
        settings.domStorageEnabled = true
        settings.databaseEnabled = true
        settings.mediaPlaybackRequiresUserGesture = false
        settings.allowFileAccess = false
        settings.allowContentAccess = true
        settings.mixedContentMode = android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW
        settings.userAgentString = settings.userAgentString + " UltronAndroid/1.0"

        val allowedHosts = setOf("localhost", "127.0.0.1")
        val client = UltronWebViewClient(this, allowedHosts) { url ->
            val host = Uri.parse(url).host?.lowercase()
            if (!host.isNullOrBlank() && (host.endsWith(".ts.net") || host.endsWith(".trycloudflare.com"))) {
                prefs.edit().putString(KEY_ORIGIN, url.substringBefore("/remote/").trimEnd('/') + "/").apply()
            }
        }
        webView.webViewClient = client
        webView.webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(request: PermissionRequest) {
                val resources = request.resources
                val granted = mutableListOf<String>()
                for (r in resources) {
                    when (r) {
                        PermissionRequest.RESOURCE_AUDIO_CAPTURE -> {
                            if (hasPermission(Manifest.permission.RECORD_AUDIO)) granted += r
                            else micPermission.launch(Manifest.permission.RECORD_AUDIO)
                        }
                        PermissionRequest.RESOURCE_VIDEO_CAPTURE -> {
                            if (hasPermission(Manifest.permission.CAMERA)) granted += r
                            else cameraPermission.launch(Manifest.permission.CAMERA)
                        }
                    }
                }
                if (granted.isNotEmpty()) request.grant(granted.toTypedArray())
                else request.deny()
            }

            override fun onShowFileChooser(
                webView: WebView,
                filePathCallback: ValueCallback<Array<Uri>>,
                fileChooserParams: FileChooserParams
            ): Boolean {
                // Minimal: delegate to system file picker for single file.
                return false
            }
        }

        if (WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            WebViewCompat.addWebMessageListener(
                webView, "ultronBridge", setOf("https://*.ts.net", "https://*.trycloudflare.com"),
                WebAppBridge(this)
            )
        }
        webView.addJavascriptInterface(WebAppBridge(this), "UltronNative")
    }

    private fun hasPermission(permission: String): Boolean =
        ContextCompat.checkSelfPermission(this, permission) == PackageManager.PERMISSION_GRANTED

    private fun openPairing() {
        pairingLauncher.launch(Intent(this, PairingActivity::class.java))
    }

    override fun onBackPressed() {
        if (webView.canGoBack()) {
            webView.goBack()
        } else {
            super.onBackPressed()
        }
    }

    override fun onResume() {
        super.onResume()
        webView.onResume()
    }

    override fun onPause() {
        super.onPause()
        webView.onPause()
    }

    override fun onDestroy() {
        webView.destroy()
        super.onDestroy()
    }

    companion object {
        const val KEY_ORIGIN = "origin"
    }
}
