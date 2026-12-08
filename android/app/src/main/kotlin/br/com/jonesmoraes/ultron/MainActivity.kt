package br.com.jonesmoraes.ultron

import android.app.AlertDialog
import android.content.Intent
import android.os.Bundle
import android.text.InputType
import android.text.method.PasswordTransformationMethod
import android.view.View
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.widget.EditText
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.webkit.WebViewAssetLoader
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import br.com.jonesmoraes.ultron.conversation.GeminiTextGateway
import br.com.jonesmoraes.ultron.conversation.GeminiLiveGateway
import br.com.jonesmoraes.ultron.conversation.LiveUiEvent
import br.com.jonesmoraes.ultron.conversation.HttpGeminiTextTransport
import br.com.jonesmoraes.ultron.conversation.AndroidUsageStateStore
import br.com.jonesmoraes.ultron.conversation.GeminiUsagePolicy
import br.com.jonesmoraes.ultron.data.KeystoreEncryptedRecordStorage
import br.com.jonesmoraes.ultron.data.LocalDataRepository
import br.com.jonesmoraes.ultron.security.ApiKeyStore
import android.Manifest
import android.content.pm.PackageManager
import org.json.JSONObject

class MainActivity : AppCompatActivity() {

    private lateinit var personalContext: br.com.jonesmoraes.ultron.conversation.PersonalContext
    private lateinit var webView: WebView
    private lateinit var apiKeyStore: ApiKeyStore
    private lateinit var localDataRepository: LocalDataRepository
    private lateinit var usagePolicy: GeminiUsagePolicy
    private lateinit var webAppBridge: WebAppBridge
    private lateinit var liveGateway: GeminiLiveGateway

    private val microphonePermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) startLiveSession() else emitVoiceEvent("error", "Permita o acesso ao microfone nas configurações do Android para usar voz.")
    }
    private val pairingResult = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        if (result.resultCode == RESULT_OK) {
            result.data?.getStringExtra(PairingActivity.EXTRA_PAIR_URL)?.let(::openRemoteConnection)
        }
    }
    private val cameraPermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) pairingResult.launch(Intent(this, PairingActivity::class.java))
        else Toast.makeText(this, "Permita a câmera para ler o QR Code ou use Colar link.", Toast.LENGTH_LONG).show()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        apiKeyStore = ApiKeyStore(this)
        localDataRepository = LocalDataRepository(KeystoreEncryptedRecordStorage(this))
        personalContext = br.com.jonesmoraes.ultron.conversation.PersonalContext(localDataRepository) { assets.open("ULTRON_SOUL.md").bufferedReader().use { it.readText() } }
        usagePolicy = GeminiUsagePolicy(AndroidUsageStateStore(this))
        liveGateway = GeminiLiveGateway({ apiKeyStore.read() }, usagePolicy = usagePolicy, instructionProvider = { personalContext.instruction() }, eventListener = ::handleLiveEvent)
        webView = WebView(this)
        setContentView(webView)
        configureWebView()
        webView.loadUrl(LOCAL_APP_URL)
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (webView.canGoBack()) webView.goBack() else finish()
            }
        })
    }

    private fun configureWebView() {
        webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            allowFileAccess = false
            allowContentAccess = false
            mixedContentMode = android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW
            userAgentString = "$userAgentString UltronAndroid/1.0"
        }
        val assetLoader = WebViewAssetLoader.Builder()
            .addPathHandler("/", WebViewAssetLoader.AssetsPathHandler(this))
            .build()
        webView.webViewClient = UltronWebViewClient(this, assetLoader)
        webView.webChromeClient = WebChromeClient()

        webAppBridge = WebAppBridge(
            apiKeyStore,
            GeminiTextGateway({ apiKeyStore.read() }, HttpGeminiTextTransport { personalContext.instruction() }, usagePolicy),
            localDataRepository,
            usagePolicy,
            ::showApiKeyDialog,
            ::requestLiveSession,
            { liveGateway.stop() },
            ::showRemoteConnectionDialog
        )
        if (WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            WebViewCompat.addWebMessageListener(
                webView,
                BRIDGE_NAME,
                setOf(LOCAL_APP_ORIGIN),
                webAppBridge
            )
        }
    }

    private fun showRemoteConnectionDialog() {
        val previous = RemoteActivity.lastOrigin(this)
        val options = mutableListOf("Ler QR Code", "Colar link de acesso")
        if (previous != null) options.add("Reconectar ao PC")
        AlertDialog.Builder(this)
            .setTitle("Conectar ao PC")
            .setItems(options.toTypedArray()) { _, selected ->
                when (selected) {
                    0 -> cameraPermission.launch(Manifest.permission.CAMERA)
                    1 -> showRemoteLinkDialog()
                    2 -> previous?.let(::openRemoteConnection)
                }
            }
            .setNegativeButton("Cancelar", null)
            .show()
    }

    private fun showRemoteLinkDialog() {
        val input = EditText(this).apply {
            hint = "Cole o link gerado no computador"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS
            setSingleLine(true)
        }
        val dialog = AlertDialog.Builder(this)
            .setTitle("Link de acesso ao PC")
            .setMessage("Mantenha o computador ligado e gere o convite em Painel de Controle → Acesso remoto.")
            .setView(input)
            .setPositiveButton("Conectar", null)
            .setNegativeButton("Cancelar", null)
            .create()
        dialog.setOnShowListener {
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val url = RemoteUrlPolicy.pairingUrl(input.text.toString())
                if (url == null) input.error = "Use um link de convite HTTPS válido gerado no computador."
                else { input.text?.clear(); dialog.dismiss(); openRemoteConnection(url) }
            }
        }
        dialog.show()
    }

    private fun openRemoteConnection(url: String) {
        val validated = RemoteUrlPolicy.pairingUrl(url) ?: RemoteUrlPolicy.savedOrigin(url) ?: return
        startActivity(Intent(this, RemoteActivity::class.java).putExtra(RemoteActivity.EXTRA_URL, validated))
    }

    private fun showApiKeyDialog() {
        val input = EditText(this).apply {
            hint = "Cole sua chave Gemini"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD or
                InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            transformationMethod = PasswordTransformationMethod.getInstance()
            importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS
            setSingleLine(true)
        }
        val dialog = AlertDialog.Builder(this)
            .setTitle("Chave Gemini")
            .setMessage("A chave será armazenada protegida neste aparelho e não será enviada à página ou à nuvem.")
            .setView(input)
            .setPositiveButton("Salvar", null)
            .setNegativeButton("Cancelar", null)
            .apply {
                if (apiKeyStore.isConfigured()) {
                    setNeutralButton("Remover chave") { _, _ ->
                        runCatching { apiKeyStore.delete() }
                            .onSuccess { notifyKeyStateChanged() }
                            .onFailure { showKeyStorageError() }
                    }
                }
            }
            .create()
        dialog.setOnShowListener {
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val enteredKey = input.text.toString()
                input.text?.clear()
                runCatching { apiKeyStore.save(enteredKey) }
                    .onSuccess {
                        dialog.dismiss()
                        notifyKeyStateChanged()
                    }
                    .onFailure { showKeyStorageError() }
            }
        }
        dialog.show()
    }

    private fun notifyKeyStateChanged() {
        webView.post {
            webView.evaluateJavascript("window.dispatchEvent(new Event('ultron-key-updated'))", null)
        }
    }

    private fun showKeyStorageError() {
        Toast.makeText(this, "Não foi possível salvar a chave Gemini. Verifique o valor e tente novamente.", Toast.LENGTH_LONG).show()
    }

    private fun requestLiveSession() {
        if (apiKeyStore.read().isNullOrBlank()) {
            emitVoiceEvent("error", "Configure sua chave Gemini neste aparelho antes de usar voz.")
            return
        }
        if (!usagePolicy.canStartVoice()) {
            emitVoiceEvent("error", "Seu limite mensal de voz foi atingido. Ajuste o limite em Uso ou aguarde o próximo mês.")
            return
        }
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            emitVoiceEvent("connecting", "Aguardando permissão para usar o microfone…")
            microphonePermission.launch(Manifest.permission.RECORD_AUDIO)
            return
        }
        startLiveSession()
    }

    private fun startLiveSession() {
        liveGateway.start()
    }

    private fun handleLiveEvent(event: LiveUiEvent) {
        runOnUiThread {
            when (event) {
                LiveUiEvent.Connecting -> emitVoiceEvent("connecting", "Conectando à conversa por voz…")
                LiveUiEvent.Listening -> emitVoiceEvent("listening", "Estou ouvindo. Fale naturalmente.")
                LiveUiEvent.Stopped -> emitVoiceEvent("stopped", "Conversa por voz encerrada.")
                is LiveUiEvent.Error -> emitVoiceEvent("error", event.message)
                is LiveUiEvent.UsageWarning -> emitVoiceEvent("usage-warning", event.message)
                is LiveUiEvent.Transcript -> {
                    runCatching { localDataRepository.appendConversation(event.role, event.text) }
                    emitVoiceEvent("transcript", event.text, event.role)
                }
            }
        }
    }

    private fun emitVoiceEvent(type: String, text: String, role: String = "") {
        if (!::webView.isInitialized) return
        val detail = JSONObject().put("type", type).put("text", text).put("role", role).toString()
        webView.post { webView.evaluateJavascript("window.dispatchEvent(new CustomEvent('ultron-voice-event',{detail:$detail}))", null) }
    }

    override fun onResume() {
        super.onResume()
        webView.onResume()
    }

    override fun onPause() {
        liveGateway.stop()
        webView.onPause()
        super.onPause()
    }

    override fun onDestroy() {
        if (::webAppBridge.isInitialized) webAppBridge.close()
        if (::liveGateway.isInitialized) liveGateway.close()
        webView.destroy()
        super.onDestroy()
    }

    companion object {
        const val LOCAL_APP_ORIGIN = "https://appassets.androidplatform.net"
        const val LOCAL_APP_URL = "$LOCAL_APP_ORIGIN/android.html"
        private const val BRIDGE_NAME = "ultronBridge"
    }
}
