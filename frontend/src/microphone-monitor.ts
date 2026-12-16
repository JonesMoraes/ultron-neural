interface MicrophoneFrame {
  peak: number;
  rms: number;
  assistantSpeaking: boolean;
  bargeIn: boolean;
  suppressed: boolean;
}

export function createMicrophoneMonitor(start: number) {
  let since = start;
  let total = 0, clipped = 0, assistant = 0, echo = 0;

  return (now: number, frame: MicrophoneFrame) => {
    total++;
    if (frame.peak >= 0.98) clipped++;
    // Protected or suppressed frames cannot leak assistant audio to the server.
    if (frame.assistantSpeaking && !frame.bargeIn && !frame.suppressed) {
      assistant++;
      if (frame.rms > 0.080) echo++;
    }
    if (now - since < 8000 || total < 12) return null;
    const rate = clipped / total;
    const leakage = !frame.suppressed && assistant >= 20 && echo / assistant >= 0.60;
    since = now;
    total = clipped = assistant = echo = 0;
    return rate >= 0.12 || leakage
      ? { clipping_rate: Number(rate.toFixed(3)), echo_leakage: leakage }
      : null;
  };
}
