package br.com.jonesmoraes.ultron

import android.net.Uri
import android.webkit.WebView
import androidx.webkit.JavaScriptReplyProxy
import androidx.webkit.WebMessageCompat
import androidx.webkit.WebViewCompat
import br.com.jonesmoraes.ultron.conversation.GeminiTextException
import br.com.jonesmoraes.ultron.conversation.GeminiTextGateway
import br.com.jonesmoraes.ultron.conversation.GeminiTextTurn
import br.com.jonesmoraes.ultron.conversation.GeminiUsagePolicy
import br.com.jonesmoraes.ultron.data.LocalDataRepository
import br.com.jonesmoraes.ultron.data.RecordCategory
import br.com.jonesmoraes.ultron.security.ApiKeyStore
import org.json.JSONObject
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

class WebAppBridge(
    private val apiKeyStore: ApiKeyStore,
    private val textGateway: GeminiTextGateway,
    private val localDataRepository: LocalDataRepository,
    private val usagePolicy: GeminiUsagePolicy,
    private val onRequestApiKeyEntry: () -> Unit,
    private val onRequestVoiceStart: () -> Unit,
    private val onRequestVoiceStop: () -> Unit,
    private val onRequestRemoteConnection: () -> Unit = {}
) : WebViewCompat.WebMessageListener, AutoCloseable {
    private val ioExecutor: ExecutorService = Executors.newSingleThreadExecutor()

    override fun onPostMessage(
        view: WebView,
        message: WebMessageCompat,
        sourceOrigin: Uri,
        isMainFrame: Boolean,
        replyProxy: JavaScriptReplyProxy
    ) {
        if (!isMainFrame || sourceOrigin.toString() != MainActivity.LOCAL_APP_ORIGIN) return
        val response = try {
            val request = JSONObject(message.data.orEmpty())
            val requestId = request.optString("requestId")
            val action = request.optString("action")
            when (action) {
                "app.ping" -> JSONObject()
                    .put("requestId", requestId)
                    .put("ok", true)
                    .put("data", JSONObject()
                        .put("version", BuildConfig.VERSION_NAME)
                        .put("keyConfigured", apiKeyStore.isConfigured())
                        .put("canSendText", usagePolicy.canSendText())
                        .put("canStartVoice", usagePolicy.canStartVoice()))
                "usage.get" -> JSONObject().put("requestId", requestId).put("ok", true)
                    .put("data", usageJson())
                "usage.configure" -> {
                    val payload = request.optJSONObject("payload") ?: JSONObject()
                    val tokenLimit = parseOptionalLimit(payload, "textTokenLimit")
                    val voiceLimit = parseOptionalLimit(payload, "voiceMinuteLimit")
                    usagePolicy.configureLimits(tokenLimit, voiceLimit)
                    JSONObject().put("requestId", requestId).put("ok", true).put("data", usageJson())
                }
                "remote.open" -> {
                    view.post {
                        onRequestRemoteConnection()
                        replyProxy.postMessage(JSONObject().put("requestId", requestId).put("ok", true)
                            .put("data", JSONObject().put("opened", true)).toString())
                    }
                    return
                }
                "key.open" -> {
                    val result = JSONObject()
                        .put("requestId", requestId)
                        .put("ok", true)
                        .put("data", JSONObject().put("opened", true))
                    view.post {
                        onRequestApiKeyEntry()
                        replyProxy.postMessage(result.toString())
                    }
                    return
                }
                "voice.start" -> {
                    val result = JSONObject().put("requestId", requestId).put("ok", true)
                        .put("data", JSONObject().put("started", true))
                    view.post {
                        onRequestVoiceStart()
                        replyProxy.postMessage(result.toString())
                    }
                    return
                }
                "voice.stop" -> {
                    onRequestVoiceStop()
                    JSONObject().put("requestId", requestId).put("ok", true)
                        .put("data", JSONObject().put("stopped", true))
                }
                "chat.send" -> {
                    val text = request.optJSONObject("payload")?.optString("text").orEmpty()
                    if (text.isBlank()) {
                        replyProxy.postMessage(errorResponse(requestId, "Digite uma mensagem antes de enviar."))
                        return
                    }
                    ioExecutor.execute {
                        val response = try {
                            val history = localDataRepository.list(RecordCategory.CONVERSATION)
                                .takeLast(GeminiTextGateway.MAX_HISTORY_TURNS)
                                .map { GeminiTextTurn(it.title, it.content) }
                            val answer = textGateway.reply(text, history)
                            localDataRepository.appendConversation("user", text)
                            localDataRepository.appendConversation("assistant", answer.text)
                            JSONObject()
                                .put("requestId", requestId)
                                .put("ok", true)
                                .put("data", JSONObject().put("text", answer.text).put("usageWarning", answer.usageWarning ?: ""))
                        } catch (error: GeminiTextException) {
                            errorResponse(requestId, error.message ?: "O Gemini não conseguiu responder.")
                        } catch (_: Exception) {
                            errorResponse(requestId, "O ULTRON não conseguiu concluir a solicitação. Tente novamente.")
                        }
                        view.post {
                            runCatching { replyProxy.postMessage(response.toString()) }
                        }
                    }
                    return
                }
                "chat.history" -> JSONObject()
                    .put("requestId", requestId)
                    .put("ok", true)
                    .put("data", JSONObject().put("records", recordsJson(RecordCategory.CONVERSATION)))
                "data.list" -> {
                    val category = parseCategory(request.optJSONObject("payload")?.optString("category"))
                    JSONObject().put("requestId", requestId).put("ok", true)
                        .put("data", JSONObject().put("records", recordsJson(category)))
                }
                "data.create" -> {
                    val payload = request.optJSONObject("payload") ?: JSONObject()
                    val category = parseCategory(payload.optString("category"))
                    if (category == RecordCategory.CONVERSATION) {
                        JSONObject().put("requestId", requestId).put("ok", false).put("error", "Mensagens são salvas pela conversa.")
                    } else {
                        val record = localDataRepository.create(category, payload.optString("title"), payload.optString("content"))
                        JSONObject().put("requestId", requestId).put("ok", true).put("data", record.toJson())
                    }
                }
                "data.update" -> {
                    val payload = request.optJSONObject("payload") ?: JSONObject()
                    val record = localDataRepository.update(payload.optString("id"), payload.optString("title"), payload.optString("content"))
                    JSONObject().put("requestId", requestId).put("ok", true).put("data", record.toJson())
                }
                "data.delete" -> {
                    localDataRepository.delete(request.optJSONObject("payload")?.optString("id").orEmpty())
                    JSONObject().put("requestId", requestId).put("ok", true).put("data", JSONObject().put("deleted", true))
                }
                else -> JSONObject()
                    .put("requestId", requestId)
                    .put("ok", false)
                    .put("error", "Esta função ainda está sendo conectada à camada Android.")
            }
        } catch (error: Exception) {
            val message = (error as? IllegalArgumentException)?.message
                ?: "Não foi possível interpretar a solicitação do app."
            JSONObject().put("ok", false).put("error", message)
        }
        replyProxy.postMessage(response.toString())
    }

    override fun close() {
        ioExecutor.shutdownNow()
    }

    private fun errorResponse(requestId: String, message: String): String = JSONObject()
        .put("requestId", requestId)
        .put("ok", false)
        .put("error", message)
        .toString()

    private fun recordsJson(category: RecordCategory) = org.json.JSONArray().apply {
        localDataRepository.list(category).forEach { put(it.toJson()) }
    }

    private fun usageJson(): JSONObject {
        val state = usagePolicy.snapshot()
        return JSONObject()
            .put("month", state.month)
            .put("textTokensUsed", state.textTokensUsed)
            .put("voiceSecondsUsed", state.voiceSecondsUsed)
            .put("textTokenLimit", state.textTokenLimit ?: JSONObject.NULL)
            .put("voiceMinuteLimit", state.voiceMinuteLimit ?: JSONObject.NULL)
            .put("canSendText", usagePolicy.canSendText())
            .put("canStartVoice", usagePolicy.canStartVoice())
    }

    private fun parseCategory(value: String?) = when (value?.lowercase()) {
        "memory", "memória", "memoria" -> RecordCategory.MEMORY
        "diary", "diário", "diario" -> RecordCategory.DIARY
        "agenda" -> RecordCategory.AGENDA
        else -> throw IllegalArgumentException("Categoria local inválida.")
    }

    private fun parseOptionalLimit(payload: JSONObject, field: String): Long? {
        val raw = payload.optString(field).trim()
        if (raw.isEmpty()) return null
        return raw.toLongOrNull() ?: throw IllegalArgumentException("Informe um limite numérico válido ou deixe o campo vazio.")
    }

    private fun br.com.jonesmoraes.ultron.data.LocalRecord.toJson() = JSONObject()
        .put("id", id).put("category", category.name.lowercase()).put("title", title)
        .put("content", content).put("createdAt", createdAt).put("updatedAt", updatedAt).put("version", version)
}
