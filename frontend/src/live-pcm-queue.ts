export function createPcmQueue(playLivePcmSamples: (samples: Int16Array, audible: number) => void) {
  const livePcmQueue: Int16Array[] = [];
  let liveQueuedSamples = 0;
  let liveTurnStartedSpeech = false;
  let liveFlushTimer: ReturnType<typeof setTimeout> | null = null;
  const LIVE_MIN_BUFFER_SAMPLES = 1920;
  const LIVE_INITIAL_PREROLL_SAMPLES = 3840;

  function takeSamples(padEnd: boolean): Int16Array {
    // Playback reads synchronously. Never fade or pad the caller's buffer in place.
    if (!padEnd && livePcmQueue.length === 1) return livePcmQueue[0];

    // Quando padEnd = true (turn_complete), adicionamos 1440 amostras (~60ms) de silêncio
    // no final para garantir que o hardware de áudio e a Web Audio não cortem o último fonema
    const paddingSamples = padEnd ? 1440 : 0;
    const merged = new Int16Array(liveQueuedSamples + paddingSamples);
    let offset = 0;
    for (const chunk of livePcmQueue) {
      merged.set(chunk, offset);
      offset += chunk.length;
    }

    // Se é final de fala (padEnd=true), aplica fade out suave nos últimos 64 samples
    if (padEnd && liveQueuedSamples >= 64 && merged.length > 1500) {
      const fadeOutStart = liveQueuedSamples - 64;
      for (let i = 0; i < 64; i += 1) {
        const factor = 0.5 * (1 + Math.cos((Math.PI * i) / 64));
        merged[fadeOutStart + i] = Math.round(merged[fadeOutStart + i] * factor);
      }
    }

    return merged;
  }

  function flushLivePcmQueue(force = false, padEnd = force): void {
    if (liveFlushTimer !== null) {
      clearTimeout(liveFlushTimer);
      liveFlushTimer = null;
    }

    // Só exige o pre-roll inicial no começo real do turno; se o áudio oscilar no meio da fala,
    // mantém o limiar contínuo menor para não re-engatilhar pausa artificial.
    const requiredSamples = !liveTurnStartedSpeech
      ? LIVE_INITIAL_PREROLL_SAMPLES
      : LIVE_MIN_BUFFER_SAMPLES;

    if (!force && liveQueuedSamples < requiredSamples) {
      if (liveQueuedSamples > 0) {
        liveFlushTimer = setTimeout(() => {
          liveFlushTimer = null;
          flushLivePcmQueue(true, false);
        }, 90);
      }
      return;
    }
    if (liveQueuedSamples <= 0) return;

    const merged = takeSamples(padEnd);
    const audibleSamples = liveQueuedSamples;
    livePcmQueue.length = 0;
    liveQueuedSamples = 0;
    liveTurnStartedSpeech = true;
    playLivePcmSamples(merged, audibleSamples);
  }

  function enqueue(pcm: Int16Array): void {
    if (pcm.length < 64) return;

    livePcmQueue.push(pcm);
    liveQueuedSamples += pcm.length;
    flushLivePcmQueue();
  }

  function reset(): void {
    if (liveFlushTimer !== null) clearTimeout(liveFlushTimer);
    liveFlushTimer = null;
    liveTurnStartedSpeech = false;
    livePcmQueue.length = 0;
    liveQueuedSamples = 0;
  }

  return {
    enqueue, reset,
    get pending() { return liveQueuedSamples; },
    flush: () => flushLivePcmQueue(true),
    finishTurn() {
      flushLivePcmQueue(true);
      liveTurnStartedSpeech = false;
    },
  };
}
