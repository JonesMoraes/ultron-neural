package br.com.jonesmoraes.ultron.conversation

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.os.SystemClock
import android.util.Base64
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong

sealed interface LiveUiEvent {
    data object Connecting : LiveUiEvent
    data object Listening : LiveUiEvent
    data object Stopped : LiveUiEvent
    data class Transcript(val role: String, val text: String) : LiveUiEvent
    data class Error(val message: String) : LiveUiEvent
    data class UsageWarning(val message: String) : LiveUiEvent
}

class GeminiLiveGateway(
    private val apiKeyProvider: () -> String?,
    private val tokenProvider: HttpGeminiLiveTokenProvider = HttpGeminiLiveTokenProvider(),
    private val usagePolicy: GeminiUsagePolicy = GeminiUsagePolicy(InMemoryUsageStateStore()),
    private val instructionProvider: () -> String = { GeminiLiveProtocol.SYSTEM_INSTRUCTION },
    private val eventListener: (LiveUiEvent) -> Unit
) : AutoCloseable {
    @Volatile private var sessionInstruction = GeminiLiveProtocol.SYSTEM_INSTRUCTION
    private val active = AtomicBoolean(false)
    private val generation = AtomicLong(0)
    private val client = OkHttpClient.Builder().pingInterval(20, TimeUnit.SECONDS).build()
    private val startupExecutor: ExecutorService = Executors.newSingleThreadExecutor()
    private val audioExecutor: ExecutorService = Executors.newSingleThreadExecutor()
    private val playbackExecutor: ExecutorService = Executors.newSingleThreadExecutor()
    @Volatile private var socket: WebSocket? = null
    @Volatile private var recorder: AudioRecord? = null
    @Volatile private var player: AudioTrack? = null
    private val transcriptLock = Any()
    private var inputTranscript = StringBuilder()
    private var outputTranscript = StringBuilder()
    @Volatile private var voiceStartedAt = 0L
    @Volatile private var voiceAccountedSeconds = 0L

    fun start() {
        if (!usagePolicy.canStartVoice()) {
            eventListener(LiveUiEvent.Error("Seu limite mensal de voz foi atingido. Ajuste o limite em Uso ou aguarde o próximo mês."))
            return
        }
        if (!active.compareAndSet(false, true)) return
        val session = generation.incrementAndGet()
        clearTranscripts()
        eventListener(LiveUiEvent.Connecting)
        startupExecutor.execute {
            try {
                val apiKey = apiKeyProvider()?.takeIf(String::isNotBlank)
                    ?: throw GeminiTextException("Configure sua chave Gemini neste aparelho para usar voz.")
                sessionInstruction = instructionProvider()
                val token = tokenProvider.create(apiKey, sessionInstruction)
                if (!isCurrent(session)) return@execute
                val request = Request.Builder()
                    .url(GeminiLiveProtocol.WEBSOCKET_URL)
                    .header("Authorization", "Token $token")
                    .build()
                val opened = client.newWebSocket(request, listenerFor(session))
                if (isCurrent(session)) socket = opened else opened.cancel()
            } catch (error: Exception) {
                if (!isCurrent(session)) return@execute
                active.set(false)
                eventListener(LiveUiEvent.Error(error.message ?: "Não foi possível iniciar a conversa por voz."))
            }
        }
    }

    fun stop() {
        if (!active.getAndSet(false)) return
        generation.incrementAndGet()
        clearTranscripts()
        val usageWarning = recordActiveVoiceSession()
        socket?.close(1000, "Usuário encerrou a conversa")
        socket = null
        releaseAudio()
        eventListener(LiveUiEvent.Stopped)
        usageWarning?.let { eventListener(LiveUiEvent.UsageWarning(it)) }
    }

    override fun close() {
        stop()
        startupExecutor.shutdownNow()
        audioExecutor.shutdownNow()
        playbackExecutor.shutdownNow()
        client.dispatcher.executorService.shutdownNow()
        client.connectionPool.evictAll()
    }

    private fun isCurrent(session: Long) = active.get() && generation.get() == session

    private fun clearTranscripts() {
        synchronized(transcriptLock) {
            inputTranscript = StringBuilder()
            outputTranscript = StringBuilder()
        }
    }

    private fun listenerFor(session: Long) = object : WebSocketListener() {
        override fun onOpen(webSocket: WebSocket, response: Response) {
            if (!isCurrent(session)) { webSocket.cancel(); return }
            webSocket.send(GeminiLiveProtocol.setupFrame(sessionInstruction))
        }

        override fun onMessage(webSocket: WebSocket, text: String) {
            if (!isCurrent(session)) return
            try {
                for (event in GeminiLiveProtocol.parseServerMessage(text)) when (event) {
                    GeminiLiveEvent.SetupComplete -> if (isCurrent(session)) startAudio(session)
                    is GeminiLiveEvent.AudioChunk -> play(event.base64, session)
                    is GeminiLiveEvent.Transcript -> appendTranscript(event.role, event.text)
                    GeminiLiveEvent.TurnComplete -> completeTurn()
                    is GeminiLiveEvent.Failure -> fail(event.message)
                }
            } catch (_: Exception) {
                fail("O ULTRON recebeu uma resposta de voz inválida. Tente iniciar novamente.")
            }
        }

        override fun onFailure(webSocket: WebSocket, error: Throwable, response: Response?) {
            if (isCurrent(session)) fail("A conexão de voz foi interrompida. Confira a internet e tente novamente.")
        }

        override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
            if (generation.get() == session && active.getAndSet(false)) {
                val usageWarning = recordActiveVoiceSession()
                releaseAudio()
                eventListener(LiveUiEvent.Stopped)
                usageWarning?.let { eventListener(LiveUiEvent.UsageWarning(it)) }
            }
        }
    }

    private fun startAudio(session: Long) {
        try {
            val minInputBuffer = AudioRecord.getMinBufferSize(SAMPLE_RATE_IN, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
            check(minInputBuffer > 0) { "O microfone deste aparelho não está disponível." }
            val audioRecord = AudioRecord(
                MediaRecorder.AudioSource.VOICE_RECOGNITION, SAMPLE_RATE_IN, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT, maxOf(minInputBuffer, AUDIO_FRAME_BYTES * 2)
            )
            check(audioRecord.state == AudioRecord.STATE_INITIALIZED) { "Não foi possível abrir o microfone deste aparelho." }
            val minOutputBuffer = AudioTrack.getMinBufferSize(SAMPLE_RATE_OUT, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)
            val audioTrack = AudioTrack.Builder()
                .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
                .setAudioFormat(AudioFormat.Builder().setSampleRate(SAMPLE_RATE_OUT).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                .setBufferSizeInBytes(maxOf(minOutputBuffer, AUDIO_FRAME_BYTES * 2))
                .setTransferMode(AudioTrack.MODE_STREAM)
                .build()
            audioRecord.startRecording()
            audioTrack.play()
            recorder = audioRecord
            player = audioTrack
            eventListener(LiveUiEvent.Listening)
            voiceStartedAt = SystemClock.elapsedRealtime()
            voiceAccountedSeconds = 0
            audioExecutor.execute { streamMicrophone(audioRecord, session) }
        } catch (_: Exception) {
            fail("Não foi possível iniciar o áudio. Confira a permissão de microfone e tente novamente.")
        }
    }

    private fun streamMicrophone(audioRecord: AudioRecord, session: Long) {
        val buffer = ByteArray(AUDIO_FRAME_BYTES)
        while (isCurrent(session) && recorder === audioRecord) {
            val elapsed = ((SystemClock.elapsedRealtime() - voiceStartedAt) / 1000).coerceAtLeast(0)
            val unaccounted = (elapsed - voiceAccountedSeconds).coerceAtLeast(0)
            if (!usagePolicy.canContinueVoice(unaccounted)) {
                val warning = usagePolicy.recordVoiceSeconds(unaccounted)
                voiceStartedAt = 0
                voiceAccountedSeconds = 0
                stop()
                warning?.let { eventListener(LiveUiEvent.UsageWarning(it)) }
                return
            }
            if (unaccounted >= USAGE_CHECKPOINT_SECONDS) {
                usagePolicy.recordVoiceSeconds(unaccounted)?.let { eventListener(LiveUiEvent.UsageWarning(it)) }
                voiceAccountedSeconds = elapsed
            }
            var position = 0
            while (position < buffer.size && isCurrent(session)) {
                val count = audioRecord.read(buffer, position, buffer.size - position, AudioRecord.READ_BLOCKING)
                if (count <= 0) return
                position += count
            }
            if (position == buffer.size && isCurrent(session)) {
                val encoded = Base64.encodeToString(buffer, Base64.NO_WRAP)
                if (socket?.send(GeminiLiveProtocol.audioFrame(encoded)) != true) {
                    fail("A conexão de voz foi encerrada. Toque no microfone para iniciar outra sessão.")
                    return
                }
            }
        }
    }

    private fun play(encoded: String, session: Long) {
        playbackExecutor.execute {
            val bytes = runCatching { GeminiLiveProtocol.decodePcm16(encoded) }.getOrNull() ?: return@execute
            if (isCurrent(session)) player?.write(bytes, 0, bytes.size, AudioTrack.WRITE_BLOCKING)
        }
    }

    private fun appendTranscript(role: String, text: String) {
        synchronized(transcriptLock) {
            if (role == "user") inputTranscript.append(text) else outputTranscript.append(text)
        }
    }

    private fun completeTurn() {
        synchronized(transcriptLock) {
            inputTranscript.toString().trim().takeIf(String::isNotEmpty)?.let { eventListener(LiveUiEvent.Transcript("user", it)) }
            outputTranscript.toString().trim().takeIf(String::isNotEmpty)?.let { eventListener(LiveUiEvent.Transcript("assistant", it)) }
            inputTranscript = StringBuilder()
            outputTranscript = StringBuilder()
        }
    }

    private fun fail(message: String) {
        if (active.getAndSet(false)) {
            val usageWarning = recordActiveVoiceSession()
            socket?.cancel()
            socket = null
            releaseAudio()
            eventListener(LiveUiEvent.Error(message))
            usageWarning?.let { eventListener(LiveUiEvent.UsageWarning(it)) }
        }
    }

    private fun releaseAudio() {
        runCatching { recorder?.stop() }
        runCatching { recorder?.release() }
        recorder = null
        runCatching { player?.pause() }
        runCatching { player?.flush() }
        runCatching { player?.release() }
        player = null
    }

    private fun recordActiveVoiceSession(): String? {
        val startedAt = voiceStartedAt
        if (startedAt <= 0) return null
        voiceStartedAt = 0
        val totalSeconds = ((SystemClock.elapsedRealtime() - startedAt) / 1000).coerceAtLeast(0)
        val seconds = (totalSeconds - voiceAccountedSeconds).coerceAtLeast(0)
        voiceAccountedSeconds = 0
        return usagePolicy.recordVoiceSeconds(seconds)
    }

    private companion object {
        const val SAMPLE_RATE_IN = 16_000
        const val SAMPLE_RATE_OUT = 24_000
        const val AUDIO_FRAME_BYTES = 3_200 // 100 ms, mono 16-bit PCM at 16 kHz.
        const val USAGE_CHECKPOINT_SECONDS = 15L
    }
}
