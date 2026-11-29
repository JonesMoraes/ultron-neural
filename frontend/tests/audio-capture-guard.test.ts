import test from "node:test";
import assert from "node:assert/strict";
import {
  createAudioCaptureGuard,
  isWebcamMicLabel,
} from "../src/audio-capture-guard.ts";

/** Generates a synthetic voiced-speech-like waveform (mixture of 220Hz + 660Hz + 1320Hz). */
function makeVoicedFrame(length: number, sampleRate: number, targetRms: number): Float32Array {
  const buf = new Float32Array(length);
  let sumSq = 0;
  for (let i = 0; i < length; i += 1) {
    const t = i / sampleRate;
    const v =
      0.6 * Math.sin(2 * Math.PI * 220 * t) +
      0.3 * Math.sin(2 * Math.PI * 660 * t) +
      0.15 * Math.sin(2 * Math.PI * 1320 * t);
    buf[i] = v;
    sumSq += v * v;
  }
  const curRms = Math.sqrt(sumSq / length) || 1;
  const scale = targetRms / curRms;
  for (let i = 0; i < length; i += 1) {
    buf[i] = Math.max(-1, Math.min(1, buf[i] * scale));
  }
  return buf;
}

/** Generates high-frequency hiss / click noise (very high zero-crossing rate). */
function makeHighFreqNoiseFrame(length: number, targetRms: number): Float32Array {
  const buf = new Float32Array(length);
  for (let i = 0; i < length; i += 1) {
    buf[i] = (i % 2 === 0 ? 1 : -1) * targetRms;
  }
  return buf;
}

test("isWebcamMicLabel distinguishes webcams from headsets and dedicated mics", () => {
  assert.equal(isWebcamMicLabel("HD Pro Webcam C920 (046d:082d)"), true);
  assert.equal(isWebcamMicLabel("Logitech BRIO"), true);
  assert.equal(isWebcamMicLabel("USB Video Camera Audio"), true);
  assert.equal(isWebcamMicLabel("DroidCam Virtual Audio"), true);
  assert.equal(isWebcamMicLabel("Fifine K669 USB Microphone"), false);
  assert.equal(isWebcamMicLabel("HyperX Cloud II Headset"), false);
  assert.equal(isWebcamMicLabel("Realtek High Definition Audio"), false);
});

test("when AI is silent, soft human voice passes through at full gain (never deaf)", () => {
  const guard = createAudioCaptureGuard({
    deviceLabel: "HD Pro Webcam C920",
    sampleRate: 16000,
  });
  const softSpeech = makeVoicedFrame(1024, 16000, 0.015);
  const res = guard.processFrame({
    samples: softSpeech,
    assistantSpeaking: false,
    assistantOutputRms: 0,
    nowMs: 1000,
  });

  assert.equal(res.suppressed, false);
  assert.equal(res.duckAssistant, false);
  assert.ok(res.appliedGain >= 0.98, `Expected full pass-through gain, got ${res.appliedGain}`);
});

test("webcam mic suppresses steady speaker echo while AI speaks (no self-interruption)", () => {
  const guard = createAudioCaptureGuard({
    deviceLabel: "Logitech C270 HD Webcam",
    sampleRate: 16000,
  });

  // Simulate 1.5 seconds of AI speaking loudly on desk speakers leaking ~0.12 RMS into webcam
  for (let step = 0; step < 24; step += 1) {
    const nowMs = 2000 + step * 64;
    const echoFrame = makeVoicedFrame(1024, 16000, 0.11 + (step % 3) * 0.01);
    const res = guard.processFrame({
      samples: echoFrame,
      assistantSpeaking: true,
      assistantOutputRms: 0.28,
      nowMs,
    });
    assert.equal(res.suppressed, true, `Echo leaked on frame ${step} (rms=${res.rms.toFixed(3)}, floor=${res.echoFloorRms.toFixed(3)})`);
    assert.equal(res.bargeInActive, false, `False barge-in on echo frame ${step}`);
    assert.equal(res.duckAssistant, false, `False ducking on echo frame ${step}`);
  }
});

test("webcam mic rejects single-frame transient spike or high-frequency click during AI speech", () => {
  const guard = createAudioCaptureGuard({
    deviceLabel: "Integrated Webcam",
    sampleRate: 16000,
  });

  // Let echo floor settle for 640ms
  for (let step = 0; step < 10; step += 1) {
    guard.processFrame({
      samples: makeVoicedFrame(1024, 16000, 0.09),
      assistantSpeaking: true,
      assistantOutputRms: 0.25,
      nowMs: 1000 + step * 64,
    });
  }

  // Single transient voiced spike (64ms) -> must NOT falsely trigger barge-in
  const spikeRes = guard.processFrame({
    samples: makeVoicedFrame(1024, 16000, 0.30),
    assistantSpeaking: true,
    assistantOutputRms: 0.25,
    nowMs: 1700,
  });
  assert.equal(spikeRes.bargeInActive, false);
  assert.equal(spikeRes.suppressed, true);

  // Sustained high-frequency hiss/clack (non-voice ZCR) -> must NOT trigger barge-in
  for (let step = 0; step < 5; step += 1) {
    const hissRes = guard.processFrame({
      samples: makeHighFreqNoiseFrame(1024, 0.35),
      assistantSpeaking: true,
      assistantOutputRms: 0.25,
      nowMs: 1800 + step * 64,
    });
    assert.equal(hissRes.bargeInActive, false);
  }
});

test("strict speech mute protects Elo against background music and speaker echo while speaking", () => {
  const guard = createAudioCaptureGuard({
    deviceLabel: "HD Pro Webcam C920",
    strictSpeechMute: true,
    sampleRate: 16000,
  });

  // 1. AI speaks for 800ms; Music or loud sound in room (~0.26 RMS) -> strictly suppressed!
  for (let step = 0; step < 12; step += 1) {
    const res = guard.processFrame({
      samples: makeVoicedFrame(1024, 16000, 0.26),
      assistantSpeaking: true,
      assistantOutputRms: 0.26,
      nowMs: 1000 + step * 64,
    });
    assert.equal(res.suppressed, true, `Must stay strictly suppressed during AI speech at step ${step}`);
  }

  // 2. Right after AI speech ends, first frame is in echo tail (suppressed)
  const tailRes = guard.processFrame({
    samples: makeVoicedFrame(1024, 16000, 0.05),
    assistantSpeaking: false,
    assistantOutputRms: 0,
    nowMs: 1800,
  });
  assert.equal(tailRes.suppressed, true);

  // 3. Outside echo tail (120ms later), user speaks -> opens cleanly!
  const openRes = guard.processFrame({
    samples: makeVoicedFrame(1024, 16000, 0.05),
    assistantSpeaking: false,
    assistantOutputRms: 0,
    nowMs: 1920,
  });
  assert.equal(openRes.suppressed, false);
});

test("post-speech echo tail guard suppresses trailing reverb on webcam right after AI stops", () => {
  const guard = createAudioCaptureGuard({
    deviceLabel: "USB Webcam Audio",
    sampleRate: 16000,
  });

  // AI speaking up to t=2000ms
  for (let step = 0; step < 8; step += 1) {
    guard.processFrame({
      samples: makeVoicedFrame(1024, 16000, 0.09),
      assistantSpeaking: true,
      assistantOutputRms: 0.25,
      nowMs: 1500 + step * 64,
    });
  }

  // 60ms after AI stops, trailing speaker reverb (~0.06 RMS) hits webcam -> suppressed!
  const tailRes = guard.processFrame({
    samples: makeVoicedFrame(1024, 16000, 0.06),
    assistantSpeaking: false,
    assistantOutputRms: 0.01,
    nowMs: 2060,
  });
  assert.equal(tailRes.suppressed, true);

  // 300ms after AI stops (outside echo tail), user starts talking softly -> passes cleanly!
  const openRes = guard.processFrame({
    samples: makeVoicedFrame(1024, 16000, 0.025),
    assistantSpeaking: false,
    assistantOutputRms: 0,
    nowMs: 2320,
  });
  assert.equal(openRes.suppressed, false);
});

test("condenser desk mic (Fifine) and standard mics suppress speaker bleed while AI speaks (preventing self-interruption)", () => {
  const guard = createAudioCaptureGuard({
    deviceLabel: "Microfone (2- fifine Microphone) (3142:a010)",
    sampleRate: 16000,
  });

  // 1. While AI is speaking loudly (0.28 RMS), speaker bleeds ~0.035 RMS into desk mic -> suppressed!
  for (let step = 0; step < 6; step += 1) {
    const res = guard.processFrame({
      samples: makeVoicedFrame(1024, 16000, 0.035),
      assistantSpeaking: true,
      assistantOutputRms: 0.28,
      nowMs: 1000 + step * 64,
    });
    assert.equal(res.suppressed, true, `Speaker bleed must be suppressed at step ${step}`);
    assert.equal(res.bargeInActive, false);
    assert.equal(res.duckAssistant, false);
  }

  // 2. Right after speech ends (inside 50ms echo tail), trailing speaker reverb is suppressed
  const tailRes = guard.processFrame({
    samples: makeVoicedFrame(1024, 16000, 0.02),
    assistantSpeaking: false,
    assistantOutputRms: 0,
    nowMs: 1384,
  });
  assert.equal(tailRes.suppressed, true);

  // 3. Outside echo tail (70ms later), soft user speech passes 100% unmuted and never deaf
  const postRes = guard.processFrame({
    samples: makeVoicedFrame(1024, 16000, 0.02),
    assistantSpeaking: false,
    assistantOutputRms: 0,
    nowMs: 1460,
  });
  assert.equal(postRes.suppressed, false);
  assert.ok(postRes.appliedGain >= 0.98);
});

test("headset/standard mic strictly mutes during AI speech and opens immediately when silent", () => {
  const guard = createAudioCaptureGuard({
    deviceLabel: "HyperX QuadCast Microphone",
    strictSpeechMute: true,
    sampleRate: 16000,
  });

  // During AI speech, loud sound is suppressed
  for (let step = 0; step < 4; step += 1) {
    const res = guard.processFrame({
      samples: makeVoicedFrame(1024, 16000, 0.065),
      assistantSpeaking: true,
      assistantOutputRms: 0.25,
      nowMs: 1600 + step * 64,
    });
    assert.equal(res.suppressed, true);
  }

  // Observe the falling edge, then sample after the 20 ms echo tail.
  guard.processFrame({ samples: new Float32Array(1024), assistantSpeaking: false, assistantOutputRms: 0, nowMs: 1900 });
  const res = guard.processFrame({
    samples: makeVoicedFrame(1024, 16000, 0.045),
    assistantSpeaking: false,
    assistantOutputRms: 0,
    nowMs: 1950,
  });
  assert.equal(res.suppressed, false);
});

test("low background music while AI is silent does NOT open gate to Gemini", () => {
  const guard = createAudioCaptureGuard({
    deviceLabel: "Microfone (Realtek)",
    sampleRate: 16000,
  });
  // Continuous background music at 0.010 RMS
  for (let step = 0; step < 8; step += 1) {
    const res = guard.processFrame({
      samples: makeVoicedFrame(1024, 16000, 0.010),
      assistantSpeaking: false,
      assistantOutputRms: 0,
      nowMs: 1000 + step * 64,
    });
    assert.equal(res.suppressed, true, "Low background music must be suppressed to prevent hallucinations");
  }
});

test("human voice after background music flushes pre-roll and opens gate with hangover", () => {
  const guard = createAudioCaptureGuard({
    deviceLabel: "Microfone (Realtek)",
    sampleRate: 16000,
  });
  // Music playing
  for (let step = 0; step < 6; step += 1) {
    guard.processFrame({
      samples: makeVoicedFrame(1024, 16000, 0.010),
      assistantSpeaking: false,
      assistantOutputRms: 0,
      nowMs: 1000 + step * 64,
    });
  }
  // Human speaks clearly (0.045 RMS)
  const res = guard.processFrame({
    samples: makeVoicedFrame(1024, 16000, 0.045),
    assistantSpeaking: false,
    assistantOutputRms: 0,
    nowMs: 1400,
  });
  assert.equal(res.suppressed, false);
  assert.ok(res.preRollFrames.length > 0, "Pre-roll frames must be flushed on speech start");

  // During 200ms pause between words, gate remains open via hangover
  const pauseRes = guard.processFrame({
    samples: makeVoicedFrame(1024, 16000, 0.005),
    assistantSpeaking: false,
    assistantOutputRms: 0,
    nowMs: 1600,
  });
  assert.equal(pauseRes.suppressed, false, "Gate must remain open during inter-word pause");
});

test("strictSpeechMute toggle switches between open barge-in and protected anti-eco mode", () => {
  const guard = createAudioCaptureGuard({
    deviceLabel: "Fone de Ouvido (JBL Quantum)",
    sampleRate: 16000,
    strictSpeechMute: false, // Modo Aberto / Fone
  });
  assert.equal(guard.strictSpeechMute, false);

  // In open mode, user speaking over the AI triggers barge-in after streak
  let bargeInTriggered = false;
  for (let step = 0; step < 6; step += 1) {
    const res = guard.processFrame({
      samples: makeVoicedFrame(1024, 16000, 0.065),
      assistantSpeaking: true,
      assistantOutputRms: 0.15,
      nowMs: 2000 + step * 64,
    });
    if (res.bargeInActive) {
      bargeInTriggered = true;
    }
  }
  assert.equal(bargeInTriggered, true, "Open mode must allow barge-in over assistant speech");

  // Toggle to protected mode (Caixa de Som / Anti-Eco)
  guard.strictSpeechMute = true;
  assert.equal(guard.strictSpeechMute, true);

  // Now speech is strictly silenced during AI speech
  const protectedRes = guard.processFrame({
    samples: makeVoicedFrame(1024, 16000, 0.080),
    assistantSpeaking: true,
    assistantOutputRms: 0.20,
    nowMs: 3000,
  });
  assert.equal(protectedRes.suppressed, true, "Protected mode must strictly silence mic during AI speech");
  assert.equal(protectedRes.bargeInActive, false);
});
