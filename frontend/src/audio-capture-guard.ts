/**
 * Adaptive Audio Capture Guard & Smart Barge-In Engine — Balance 3.0
 *
 * Provides the perfect physical equilibrium:
 * 1. ZERO self-interruption / echo loopback:
 *    While AI speaks, mic audio is suppressed by default for ALL microphones,
 *    preventing the AI's voice from bouncing off speakers back into Gemini.
 * 2. Seamless intentional Barge-In:
 *    User speech over the AI triggers barge-in with pre-roll recovery and
 *    instant speaker cutoff so the rest of the user's sentence arrives crystal-clear.
 * 3. Dual-Threshold Voice Gate with Pre-Roll & 650ms Hangover:
 *    While AI is silent, background music, TV, and fan noise are suppressed
 *    so Gemini never hallucinates or talks to the music.
 *    When the user speaks, a 180ms circular pre-roll buffer is flushed immediately
 *    (preventing ANY lost first consonants/syllables) and a 650ms hangover keeps
 *    the gate wide open during inter-word pauses so words are NEVER cut off!
 * 4. Applies zero-click smooth gain ramps when opening/closing the gate.
 */

export interface AudioCaptureGuardOptions {
  deviceLabel?: string;
  sampleRate?: number;
  strictSpeechMute?: boolean;
}

export interface AudioFrameInput {
  samples: Float32Array;
  assistantSpeaking: boolean;
  assistantOutputRms: number;
  nowMs: number;
}

export interface AudioFrameDecision {
  samples: Float32Array;
  preRollFrames: Float32Array[];
  rms: number;
  peak: number;
  zcr16k: number;
  isWebcamMic: boolean;
  isVoiced: boolean;
  echoFloorRms: number;
  ambientRms: number;
  suppressed: boolean;
  bargeInActive: boolean;
  duckAssistant: boolean;
  appliedGain: number;
  isUserSpeech: boolean;
}

export interface AudioCaptureGuard {
  readonly isWebcamMic: boolean;
  strictSpeechMute: boolean;
  processFrame(input: AudioFrameInput): AudioFrameDecision;
  notifyAssistantInterrupted(): void;
  reset(): void;
}

const WEBCAM_MIC_RE =
  /webcam|web\s*cam|camera|câmera|c920|c922|c925|c930|c270|c310|c505|c525|brio|kiyo|facecam|lifecam|droidcam|iriun|epoccam|usb video|integrated camera|hd pro|hd camera/i;

export function isWebcamMicLabel(deviceLabel: string | null | undefined): boolean {
  return WEBCAM_MIC_RE.test(String(deviceLabel || ""));
}

function clamp(val: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, val));
}

function computeFrameStats(
  samples: Float32Array,
  sampleRate: number,
): { rms: number; peak: number; zcr16k: number } {
  const len = samples.length;
  if (len === 0) {
    return { rms: 0, peak: 0, zcr16k: 0 };
  }

  let sumSq = 0;
  let peak = 0;
  let zeroCrossings = 0;
  let prev = samples[0];

  for (let i = 0; i < len; i += 1) {
    const cur = samples[i];
    const abs = Math.abs(cur);
    if (abs > peak) peak = abs;
    sumSq += cur * cur;
    if (i > 0 && ((cur >= 0 && prev < 0) || (cur < 0 && prev >= 0))) {
      zeroCrossings += 1;
    }
    prev = cur;
  }

  const rms = Math.sqrt(sumSq / len);
  const rawZcr = len > 1 ? zeroCrossings / (len - 1) : 0;
  const zcr16k = rawZcr * (sampleRate / 16000);
  return { rms, peak, zcr16k };
}

function applySmoothGain(
  samples: Float32Array,
  fromGain: number,
  toGain: number,
  sampleRate: number,
): Float32Array {
  if (fromGain === toGain) {
    if (toGain >= 0.999) return samples;
    if (toGain <= 0.0001) return new Float32Array(samples.length);
  }

  const out = new Float32Array(samples.length);
  const rampLen = Math.min(samples.length, Math.max(32, Math.round(sampleRate * 0.012)));

  for (let i = 0; i < samples.length; i += 1) {
    let g = toGain;
    if (i < rampLen && fromGain !== toGain) {
      const t = i / rampLen;
      const eased = 0.5 * (1 - Math.cos(Math.PI * t));
      g = fromGain + (toGain - fromGain) * eased;
    }
    out[i] = samples[i] * g;
  }
  return out;
}

export function createAudioCaptureGuard(options: AudioCaptureGuardOptions = {}): AudioCaptureGuard {
  const isWebcam = isWebcamMicLabel(options.deviceLabel);
  const sampleRate = Math.max(8000, Number(options.sampleRate) || 16000);
  let strictSpeechMute = options.strictSpeechMute ?? false;

  let ambientRms = isWebcam ? 0.012 : 0.004;
  let echoFloorRms = isWebcam ? 0.095 : 0.030;
  let couplingRatio = isWebcam ? 0.38 : 0.14;
  let assistantPeakEnvelope = 0;

  let prevAssistantSpeaking = false;
  let assistantSpeechStartedAt = 0;
  let assistantSpeechEndedAt = -10_000;

  let candidateStreakMs = 0;
  let bargeInActive = false;
  let bargeInHoldUntil = 0;
  let lastGain = 1.0;

  let bargeInPreRollBuffer: Float32Array[] = [];
  const maxBargeInPreRollFrames = 4;

  let userPreRollBuffer: Float32Array[] = [];
  const maxUserPreRollFrames = 3;
  let speechActive = false;
  let speechHangoverUntil = 0;
  const speechHangoverMs = 780;

  const onsetGuardMs = isWebcam ? 140 : 80;
  const echoTailMs = isWebcam ? 95 : 50;
  const strictEchoTailMs = 20;
  const sustainRequiredMs = isWebcam ? 130 : 75;
  const bargeInHoldMs = 850;

  function reset(): void {
    ambientRms = isWebcam ? 0.012 : 0.004;
    echoFloorRms = isWebcam ? 0.095 : 0.030;
    couplingRatio = isWebcam ? 0.38 : 0.14;
    assistantPeakEnvelope = 0;
    prevAssistantSpeaking = false;
    assistantSpeechStartedAt = 0;
    assistantSpeechEndedAt = -10_000;
    candidateStreakMs = 0;
    bargeInActive = false;
    bargeInHoldUntil = 0;
    lastGain = 1.0;
    bargeInPreRollBuffer = [];
    userPreRollBuffer = [];
    speechActive = false;
    speechHangoverUntil = 0;
  }

  function notifyAssistantInterrupted(): void {
    candidateStreakMs = 0;
    bargeInActive = false;
    bargeInHoldUntil = 0;
    assistantPeakEnvelope = 0;
    prevAssistantSpeaking = false;
    assistantSpeechEndedAt = -10_000;
    bargeInPreRollBuffer = [];
    userPreRollBuffer = [];
    speechActive = true;
    speechHangoverUntil = (typeof performance !== "undefined" ? performance.now() : Date.now()) + speechHangoverMs;
  }

  function processFrame(input: AudioFrameInput): AudioFrameDecision {
    const { samples, assistantSpeaking, assistantOutputRms, nowMs } = input;
    const frameDurationMs = Math.max(16, (samples.length / sampleRate) * 1000);
    const { rms, peak, zcr16k } = computeFrameStats(samples, sampleRate);

    // Voiced + unvoiced consonant band (inclui fricativas/oclusivas PT-BR em 16kHz e 48kHz: f, s, c, p, t, ch)
    const isVoiced = zcr16k >= 0.003 && zcr16k <= (assistantSpeaking ? 0.55 : 1.85);

    // Detect assistant speaking edges
    if (assistantSpeaking && !prevAssistantSpeaking) {
      assistantSpeechStartedAt = nowMs;
      candidateStreakMs = 0;
      speechActive = false;
      userPreRollBuffer = [];
      if (!bargeInActive) {
        echoFloorRms = Math.max(echoFloorRms, isWebcam ? 0.090 : 0.028);
      }
    } else if (!assistantSpeaking && prevAssistantSpeaking) {
      assistantSpeechEndedAt = nowMs;
      candidateStreakMs = 0;
      bargeInPreRollBuffer = [];
      userPreRollBuffer = [];
      if (bargeInActive) {
        speechActive = true;
        speechHangoverUntil = Math.max(bargeInHoldUntil, nowMs + speechHangoverMs);
        bargeInActive = false;
      }
    }
    prevAssistantSpeaking = assistantSpeaking;

    const activeTailMs = strictSpeechMute ? strictEchoTailMs : echoTailMs;
    const inEchoTail = !assistantSpeaking && (nowMs - assistantSpeechEndedAt < activeTailMs);

    // 1. Adapt ambient noise/music floor gently during quiet non-speech periods
    if (!assistantSpeaking && !inEchoTail && !speechActive) {
      if (rms < Math.max(0.035, ambientRms * 1.5)) {
        ambientRms = clamp(ambientRms * 0.95 + rms * 0.05, 0.004, 0.038);
      }
    }

    // 2. Track room-reverb peak-hold envelope of AI output
    const decay = Math.exp(-frameDurationMs / 240);
    if (assistantSpeaking) {
      assistantPeakEnvelope = Math.max(assistantOutputRms, assistantPeakEnvelope * decay);
    } else {
      assistantPeakEnvelope *= decay;
    }

    // While AI is speaking, adapt echo-coupling floor
    if (assistantSpeaking && !bargeInActive) {
      const predictedFromOutput = assistantPeakEnvelope > 0.012
        ? clamp(couplingRatio * assistantPeakEnvelope, 0.012, 0.30)
        : 0;
      const referenceFloor = Math.max(echoFloorRms, predictedFromOutput);
      if (rms <= referenceFloor * 1.55) {
        const alpha = rms > echoFloorRms ? 0.30 : 0.06;
        echoFloorRms = clamp(echoFloorRms * (1 - alpha) + rms * alpha, 0.012, 0.30);
        if (assistantPeakEnvelope >= 0.025) {
          const observedRatio = clamp(rms / assistantPeakEnvelope, 0.02, 1.15);
          couplingRatio = couplingRatio * 0.88 + observedRatio * 0.12;
        }
      }
    }

    const predictedEcho = assistantPeakEnvelope > 0.012
      ? clamp(couplingRatio * assistantPeakEnvelope, 0.012, 0.30)
      : 0;
    const effectiveEchoFloor = Math.max(echoFloorRms, predictedEcho);

    // 3. Decision Logic across the 3 Acoustic Regimes
    let suppressed = false;
    let isUserSpeech = false;
    let flushedPreRoll: Float32Array[] = [];

    if (assistantSpeaking) {
      if (strictSpeechMute) {
        // Regime 1A: Assistant is speaking (Protegido / Caixa de som / Anti Retorno Mic).
        // Strict hard-mute during AI speech: Spotify music and speaker bleed are 100% silenced (pcm = 0).
        // Guarantees ULTRON is NEVER cut off mid-sentence by background music or self-echo!
        candidateStreakMs = 0;
        bargeInActive = false;
        bargeInPreRollBuffer = [];
        suppressed = true;
        isUserSpeech = false;
      } else {
        // Regime 1B: Open Microphone / Continuous Barge-In (ideal for headphones).
        // User speech can interrupt the AI smoothly when speaking over it.
        const bargeInThreshold = isWebcam
          ? Math.max(0.080, effectiveEchoFloor * 1.35)
          : Math.max(0.024, effectiveEchoFloor * 1.10);

        bargeInPreRollBuffer.push(samples.slice());
        if (bargeInPreRollBuffer.length > maxBargeInPreRollFrames) {
          bargeInPreRollBuffer.shift();
        }

        if (isVoiced && rms >= bargeInThreshold) {
          candidateStreakMs += frameDurationMs;
          if (candidateStreakMs >= sustainRequiredMs) {
            bargeInActive = true;
            bargeInHoldUntil = nowMs + bargeInHoldMs;
            speechActive = true;
            speechHangoverUntil = nowMs + speechHangoverMs;
            isUserSpeech = true;
            suppressed = false;
            flushedPreRoll = bargeInPreRollBuffer.slice(0, -1);
            bargeInPreRollBuffer = [];
          } else {
            suppressed = true;
          }
        } else {
          candidateStreakMs = Math.max(0, candidateStreakMs - frameDurationMs * 0.5);
          suppressed = true;
        }
      }
    } else if (inEchoTail) {
      // Regime 2: Cauda física ultra-curta logo após a IA parar de falar (~20ms no modo Anti Retorno Mic)
      bargeInPreRollBuffer = [];
      userPreRollBuffer = [];
      if (strictSpeechMute) {
        suppressed = true;
        isUserSpeech = false;
      } else {
        const tailThreshold = isWebcam
          ? Math.max(0.065, effectiveEchoFloor * 1.15)
          : Math.max(0.032, effectiveEchoFloor * 1.08);

        if (isVoiced && rms >= tailThreshold) {
          speechActive = true;
          speechHangoverUntil = nowMs + speechHangoverMs;
          isUserSpeech = true;
          suppressed = false;
        } else {
          suppressed = true;
        }
      }
    } else if (strictSpeechMute) {
      // Regime 3A (Modo Anti Retorno Mic): IA em silêncio -> retorna microfone IMEDIATAMENTE (latência zero!)
      // Sem gate agressivo que corte consoantes iniciais, sem rajada de pre-roll acumulada e sem hangover de 650ms.
      // O corte anti-eco acontece exclusivamente enquanto a IA está falando (Regime 1A + cauda de 20ms).
      bargeInPreRollBuffer = [];
      userPreRollBuffer = [];
      suppressed = false;
      isUserSpeech = rms >= Math.max(0.015, ambientRms * 1.35);
    } else {
      // Regime 3: AI is silent (Listening state).
      // Dual-Threshold Voice Activity Gate with Pre-Roll and Hangover.
      // High hold threshold prevents Spotify background music from trapping the mic in endless listening.
      bargeInPreRollBuffer = [];
      const openThreshold = Math.max(isWebcam ? 0.012 : 0.015, ambientRms * 1.15);
      const holdThreshold = Math.max(isWebcam ? 0.008 : 0.004, ambientRms * 0.85);

      if (speechActive) {
        if (isVoiced && rms >= holdThreshold) {
          // User continues talking! Reset hangover timer
          speechHangoverUntil = nowMs + speechHangoverMs;
          isUserSpeech = true;
          suppressed = false;
        } else if (nowMs <= speechHangoverUntil) {
          // Pause between words in a sentence — keep the gate 100% open!
          isUserSpeech = true;
          suppressed = false;
        } else {
          // User finished speaking and hangover expired — close gate so Spotify never loops
          speechActive = false;
          suppressed = true;
          isUserSpeech = false;
          userPreRollBuffer = [];
        }
      } else {
        const isSpeechStart = isVoiced && (rms >= openThreshold || peak >= openThreshold * 1.6);
        if (isSpeechStart) {
          speechActive = true;
          speechHangoverUntil = nowMs + speechHangoverMs;
          isUserSpeech = true;
          suppressed = false;

          // Flush pre-roll buffer so the very first millisecond of speech arrives intact!
          if (userPreRollBuffer.length > 0) {
            flushedPreRoll = userPreRollBuffer.map((buf, idx) =>
              idx === 0 ? applySmoothGain(buf, 0.0, 1.0, sampleRate) : buf,
            );
            userPreRollBuffer = [];
          }
        } else {
          // Background music / quiet room / keyboard — buffer into pre-roll and suppress
          userPreRollBuffer.push(new Float32Array(samples));
          if (userPreRollBuffer.length > maxUserPreRollFrames) {
            userPreRollBuffer.shift();
          }
          suppressed = true;
          isUserSpeech = false;
        }
      }
    }

    const targetGain = suppressed ? 0.0 : 1.0;
    const effectiveFromGain = flushedPreRoll.length > 0 ? 1.0 : lastGain;
    const processedSamples = applySmoothGain(samples, effectiveFromGain, targetGain, sampleRate);
    lastGain = targetGain;

    return {
      samples: processedSamples,
      preRollFrames: flushedPreRoll,
      rms,
      peak,
      zcr16k,
      isWebcamMic: isWebcam,
      isVoiced,
      echoFloorRms: effectiveEchoFloor,
      ambientRms,
      suppressed,
      bargeInActive,
      duckAssistant: false,
      appliedGain: targetGain,
      isUserSpeech,
    };
  }

  return {
    get isWebcamMic() {
      return isWebcam;
    },
    get strictSpeechMute() {
      return strictSpeechMute;
    },
    set strictSpeechMute(val: boolean) {
      strictSpeechMute = Boolean(val);
    },
    processFrame,
    notifyAssistantInterrupted,
    reset,
  };
}
