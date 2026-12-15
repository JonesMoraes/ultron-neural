export function installUiSounds(isMuted: () => boolean) {
  const SOUND_FACE_MORPH = "/sounds/morph_face_custom.mp3";
  const SOUND_RESET_ORB = "/sounds/morph_reset_custom.mp3";

  const SFX_MORPH = [
    SOUND_FACE_MORPH,
    SOUND_RESET_ORB,
  ];

  const SFX_EXECUTION = [
    "/sounds/exec_affirmation.mp3",
    "/sounds/exec_confirm.mp3",
    "/sounds/exec_click.mp3",
  ];

  const SFX_HUD = [
    "/sounds/hud_load.mp3",
    "/sounds/hud_hint.mp3",
  ];

  const _preloadedAudio: Record<string, HTMLAudioElement> = {};
  [...SFX_MORPH, ...SFX_EXECUTION, ...SFX_HUD].forEach((src) => {
    try {
      const a = new Audio();
      a.src = src;
      a.preload = "auto";
      _preloadedAudio[src] = a;
    } catch {}
  });

  const lastPlayedSfx: Record<string, string> = {};
  const lastPlayTimestamp: Record<string, number> = {};
  let currentActiveMorphAudio: HTMLAudioElement | null = null;
  let eloAudioCtx: AudioContext | null = null;

  function getAudioCtx(): AudioContext | null {
    try {
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (!eloAudioCtx) {
        eloAudioCtx = new AudioCtx();
      }
      if (eloAudioCtx.state === "suspended") {
        void eloAudioCtx.resume();
      }
      return eloAudioCtx;
    } catch {
      return null;
    }
  }

  function playMorph(src: string, volume: number): void {
    if (isMuted()) return;
    try {
      if (currentActiveMorphAudio) {
        try {
          currentActiveMorphAudio.pause();
          currentActiveMorphAudio.currentTime = 0;
        } catch {}
      }
      const audio = new Audio(src);
      audio.volume = Math.max(0.1, Math.min(1.0, volume));
      currentActiveMorphAudio = audio;
      void audio.play()?.catch(() => {
        if (currentActiveMorphAudio !== audio || isMuted()) return;
        const fallback = new Audio(src.replace(/\.mp3$/, ".m4a"));
        fallback.volume = audio.volume;
        currentActiveMorphAudio = fallback;
        void fallback.play().catch(() => {});
      });
    } catch {}
  }

  function playFaceMorphSound(volume = 0.90): void {
    playMorph(SOUND_FACE_MORPH, volume);
  }

  function playResetOrbSound(volume = 0.90): void {
    playMorph(SOUND_RESET_ORB, volume);
  }

  function playSound(category: "morph" | "execution" | "hud", volume = 0.38): void {
    if (isMuted()) return;
    try {
      const now = performance.now();
      const lastTime = lastPlayTimestamp[category] || 0;
      const minInterval = category === "execution" ? 450 : 350;
      if (now - lastTime < minInterval) return;
      lastPlayTimestamp[category] = now;

      if (category === "morph") {
        playFaceMorphSound(volume * 1.5);
        return;
      }

      let pool: string[];
      if (category === "execution") pool = SFX_EXECUTION;
      else pool = SFX_HUD;

      const last = lastPlayedSfx[category];
      const available = pool.filter((s) => s !== last);
      const chosen = available.length > 0
        ? available[Math.floor(Math.random() * available.length)]
        : pool[Math.floor(Math.random() * pool.length)];
      lastPlayedSfx[category] = chosen;

      const audio = _preloadedAudio[chosen] || new Audio(chosen);
      audio.currentTime = 0;
      audio.volume = Math.max(0.05, Math.min(1.0, volume));
      void audio.play().catch(() => {});
    } catch {}
  }



  function playEloUiSound(mode: "open" | "close" = "open"): void {
    if (isMuted()) return;
    try {
      const ctx = getAudioCtx();
      if (!ctx) return;
      const now = ctx.currentTime;

      const masterGain = ctx.createGain();
      masterGain.gain.setValueAtTime(0.24, now);
      masterGain.connect(ctx.destination);
      setTimeout(() => {
        try {
          masterGain.disconnect();
        } catch {}
      }, 200);

      if (mode === "open") {
        // ULTRON HUD expansion sound:
        // High-tech arpeggiated electronic pulse (1400Hz -> 2800Hz, then 2400Hz -> 4200Hz with crisp decay)
        const osc1 = ctx.createOscillator();
        const gain1 = ctx.createGain();
        osc1.type = "sine";
        osc1.frequency.setValueAtTime(1400, now);
        osc1.frequency.exponentialRampToValueAtTime(2800, now + 0.06);
        gain1.gain.setValueAtTime(0.35, now);
        gain1.gain.exponentialRampToValueAtTime(0.001, now + 0.07);

        const osc2 = ctx.createOscillator();
        const gain2 = ctx.createGain();
        osc2.type = "triangle";
        osc2.frequency.setValueAtTime(2200, now + 0.035);
        osc2.frequency.exponentialRampToValueAtTime(4400, now + 0.11);
        gain2.gain.setValueAtTime(0.001, now);
        gain2.gain.setValueAtTime(0.3, now + 0.035);
        gain2.gain.exponentialRampToValueAtTime(0.001, now + 0.13);

        const clickOsc = ctx.createOscillator();
        const clickGain = ctx.createGain();
        clickOsc.type = "sine";
        clickOsc.frequency.setValueAtTime(900, now);
        clickOsc.frequency.exponentialRampToValueAtTime(200, now + 0.025);
        clickGain.gain.setValueAtTime(0.25, now);
        clickGain.gain.exponentialRampToValueAtTime(0.001, now + 0.025);

        osc1.connect(gain1);
        gain1.connect(masterGain);
        osc2.connect(gain2);
        gain2.connect(masterGain);
        clickOsc.connect(clickGain);
        clickGain.connect(masterGain);

        osc1.start(now);
        osc1.stop(now + 0.08);
        osc2.start(now + 0.035);
        osc2.stop(now + 0.14);
        clickOsc.start(now);
        clickOsc.stop(now + 0.03);
      } else {
        // ULTRON HUD collapse sound:
        // High-tech descending electronic chirp (3400Hz -> 1100Hz)
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.setValueAtTime(3400, now);
        osc.frequency.exponentialRampToValueAtTime(1100, now + 0.08);
        gain.gain.setValueAtTime(0.3, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.09);

        const subOsc = ctx.createOscillator();
        const subGain = ctx.createGain();
        subOsc.type = "triangle";
        subOsc.frequency.setValueAtTime(2000, now + 0.02);
        subOsc.frequency.exponentialRampToValueAtTime(750, now + 0.1);
        subGain.gain.setValueAtTime(0.001, now);
        subGain.gain.setValueAtTime(0.22, now + 0.02);
        subGain.gain.exponentialRampToValueAtTime(0.001, now + 0.11);

        osc.connect(gain);
        gain.connect(masterGain);
        subOsc.connect(subGain);
        subGain.connect(masterGain);

        osc.start(now);
        osc.stop(now + 0.1);
        subOsc.start(now + 0.02);
        subOsc.stop(now + 0.12);
      }
    } catch {}
  }


  function playAgendaNotificationChime(mode: "upcoming" | "due" = "due"): void {
    try {
      const ctx = getAudioCtx();
      if (!ctx) return;
      if (ctx.state === "suspended") {
        void ctx.resume().catch(() => {});
      }
      const now = ctx.currentTime;
      const masterGain = ctx.createGain();
      masterGain.gain.setValueAtTime(0.28, now);
      masterGain.connect(ctx.destination);
      setTimeout(() => {
        try { masterGain.disconnect(); } catch {}
      }, 1500);

      // Som harmônico cristalino de notificação para compromissos da agenda
      const notes = mode === "upcoming"
        ? [
            { freq: 880, offset: 0.0, dur: 0.24 },      // Lá5
            { freq: 1108.73, offset: 0.11, dur: 0.34 }, // Dó#6
            { freq: 1318.51, offset: 0.23, dur: 0.56 }, // Mi6
          ]
        : [
            { freq: 1046.5, offset: 0.0, dur: 0.22 },   // Dó6
            { freq: 1318.51, offset: 0.1, dur: 0.28 },  // Mi6
            { freq: 1567.98, offset: 0.21, dur: 0.45 }, // Sol6
            { freq: 1567.98, offset: 0.48, dur: 0.55 }, // Eco suave Sol6
          ];

      for (const note of notes) {
        const t0 = now + note.offset;
        const osc = ctx.createOscillator();
        const overtone = ctx.createOscillator();
        const gain = ctx.createGain();
        const overGain = ctx.createGain();

        osc.type = "sine";
        osc.frequency.setValueAtTime(note.freq, t0);
        overtone.type = "triangle";
        overtone.frequency.setValueAtTime(note.freq * 2, t0);

        gain.gain.setValueAtTime(0.001, t0);
        gain.gain.linearRampToValueAtTime(0.45, t0 + 0.018);
        gain.gain.exponentialRampToValueAtTime(0.001, t0 + note.dur);

        overGain.gain.setValueAtTime(0.001, t0);
        overGain.gain.linearRampToValueAtTime(0.11, t0 + 0.015);
        overGain.gain.exponentialRampToValueAtTime(0.001, t0 + Math.min(0.22, note.dur));

        osc.connect(gain);
        overtone.connect(overGain);
        gain.connect(masterGain);
        overGain.connect(masterGain);

        osc.start(t0);
        osc.stop(t0 + note.dur + 0.02);
        overtone.start(t0);
        overtone.stop(t0 + note.dur + 0.02);
      }
    } catch {}
  }

  const sounds = { playFaceMorphSound, playResetOrbSound, playSound, playEloUiSound, playAgendaNotificationChime };
  Object.assign(window, sounds, {
    playCyberMorphSound: playFaceMorphSound,
    playCyberDemorphSound: playResetOrbSound,
    playDarkCyberMorphSound: playFaceMorphSound,
    testCyberSound(type?: string) {
      if (type === "reset" || type === "normal") playResetOrbSound(0.95);
      else playFaceMorphSound(0.95);
    },
  });

  function close(): void {
    const active = currentActiveMorphAudio;
    currentActiveMorphAudio = null;
    const context = eloAudioCtx;
    eloAudioCtx = null;
    active?.pause();
    void context?.close().catch(() => {});
  }

  return { ...sounds, close };
}
