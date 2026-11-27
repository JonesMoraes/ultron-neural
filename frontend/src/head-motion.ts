export type HeadPose = { yaw: number; tilt: number };
export type HeadGestureKind = "yes" | "no";
export type HeadGesturePose = { yaw: number; pitch: number; tilt: number; weight: number };

const smooth01 = (v: number) => {
  const c = Math.max(0, Math.min(1, v));
  return c * c * (3 - 2 * c);
};

/**
 * Gestos expressivos discretos e naturais da cabeça:
 * - 'yes': 3 acenos rápidos verticais (baixo/cima) de confirmação positiva (~0.86s)
 * - 'no': balanço lateral suave esquerda ↔ direita de negação (~0.96s)
 */
export function createHeadGesture() {
  let activeKind: HeadGestureKind | null = null;
  let startedAt = -1;
  let duration = 0;
  const pose: HeadGesturePose = { yaw: 0, pitch: 0, tilt: 0, weight: 0 };

  return {
    trigger(kind: HeadGestureKind, nowSeconds: number) {
      activeKind = kind;
      startedAt = nowSeconds;
      duration = kind === "yes" ? 0.86 : 0.96;
    },
    clear() {
      activeKind = null;
      startedAt = -1;
      duration = 0;
      pose.yaw = pose.pitch = pose.tilt = pose.weight = 0;
    },
    isActive() {
      return activeKind !== null;
    },
    update(nowSeconds: number, active: boolean): HeadGesturePose {
      pose.yaw = pose.pitch = pose.tilt = pose.weight = 0;
      if (!active || !activeKind || startedAt < 0 || duration <= 0) {
        if (!active) {
          activeKind = null;
          startedAt = -1;
        }
        return pose;
      }

      const elapsed = nowSeconds - startedAt;
      if (elapsed < 0) return pose;
      const u = elapsed / duration;
      if (u >= 1) {
        activeKind = null;
        startedAt = -1;
        duration = 0;
        return pose;
      }

      if (activeKind === "yes") {
        // 3 acenos rápidos positivos: desce mais (pitch > 0) e sobe sutilmente (pitch < 0)
        const env = smooth01(u / 0.10) * (1 - smooth01((u - 0.82) / 0.18));
        const wave = Math.sin(u * Math.PI * 6);
        const amp = wave >= 0 ? 0.24 : 0.08;
        pose.pitch = wave * amp * env;
        pose.tilt = wave * 0.015 * env;
        pose.weight = env;
      } else {
        // Balanço lateral de negação esquerda ↔ direita (~2.5 ciclos suaves)
        const env = smooth01(u / 0.14) * (1 - smooth01((u - 0.78) / 0.22));
        const wave = Math.sin(u * Math.PI * 5);
        pose.yaw = wave * 0.24 * env;
        pose.tilt = -pose.yaw * 0.14;
        pose.weight = env;
      }
      return pose;
    },
  };
}

function normalizeGestureText(raw: string): string {
  return (raw || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/["""''()[\]*_`~]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

const REASSURING_NEGATIVE_RE =
  /^(?:nao\s+(?:se\s+preocupe|precisa|tem\s+problema|ha\s+de\s+que|faz\s+mal|esquenta|e\s+nada))\b/;

const EXPLICIT_NO_RE =
  /^(?:(?:claro|com\s+certeza|obvio)\s+que\s+nao\b|nao\b|negativo\b|infelizmente\s+nao\b|de\s+jeito\s+nenhum\b|nunca\b|jamais\b|sem\s+chance\b|nao\s+(?:consigo|consegui|posso|encontrei|da|tem|ha|foi\s+possivel|esta|existe|funcionou|rolou)\b)/;

const EXPLICIT_YES_RE =
  /^(?:sim|claro|com\s+certeza|certo|positivo|combinado|fechado|perfeito|pode\s+deixar|tudo\s+certo|beleza|exatamente|isso\s+mesmo|exato|confirmado|afirmativo|com\s+prazer)(?:\b|[!,.:;])/;

const OPENING_FILLER_RE =
  /^(?:(?:ah|oh|oi|ola|ei|olha|bom|entao|dani|daniel)\s*[,!.:;—-]+\s*)+/;

/**
 * Detecta de forma seletiva afirmações ou negações claras na abertura da resposta,
 * evitando disparar gestos em frases neutras ou palavras soltas no meio de explicações.
 */
export function detectSpeechHeadGesture(text: string): HeadGestureKind | null {
  const norm = normalizeGestureText(text);
  if (!norm) return null;

  // Analisa apenas a cláusula inicial para manter o gesto natural e contido
  const firstClause = norm.split(/[.!?\n]/)[0].slice(0, 80).trim();
  const core = firstClause.replace(OPENING_FILLER_RE, "").trim();
  if (!core) return null;

  if (REASSURING_NEGATIVE_RE.test(core)) {
    return null;
  }
  if (EXPLICIT_NO_RE.test(core)) {
    return "no";
  }
  if (EXPLICIT_YES_RE.test(core)) {
    // Protege contra "claro que não" / "com certeza não"
    if (/^(?:claro|com\s+certeza|certo|perfeito)\s+(?:que\s+)?nao\b/.test(core)) {
      return "no";
    }
    return "yes";
  }
  return null;
}

/** Occasional gestures, with an actual stationary interval between them. */
export function createHeadMotion(random: () => number = Math.random) {
  let next = -1, started = -1, duration = 0, yaw = 0, tilt = 0;
  const pose: HeadPose = {yaw:0,tilt:0};
  return (time: number, active: boolean): HeadPose => {
    pose.yaw = pose.tilt = 0;
    if (!active) {next=-1;started=-1;return pose;}
    if (next < 0) next=time+5+random()*7;
    if (started < 0 && time >= next) {
      started=time;duration=3.6+random()*1.8;
      yaw=(random()<.5 ? -1:1)*(.16+random()*.10);
      tilt=(random()-.5)*.065;
    }
    if (started >= 0) {
      const u=(time-started)/duration;
      if (u>=1) {started=-1;next=time+6+random()*10;}
      else {
        const ease=(v:number)=>v*v*v*(v*(v*6-15)+10);
        const envelope=u<.32 ? ease(u/.32) : u<.55 ? 1 : 1-ease((u-.55)/.45);
        pose.yaw=yaw*envelope;pose.tilt=tilt*envelope;
      }
    }
    return pose;
  };
}

/** O rosto acompanha o ponteiro com amortecimento e volta ao centro ao sair. */
export function createPointerGaze() {
  let targetYaw = 0;
  let targetPitch = 0;
  let tracking = false;
  const pose = { yaw: 0, pitch: 0, tilt: 0, weight: 0 };
  const clamp = (value: number) => Math.max(-1, Math.min(1, value));
  return {
    point(x: number, y: number) {
      targetYaw = clamp(x) * 0.30;
      // A leve assimetria torna o olhar para baixo legível no busto frontal.
      targetPitch = clamp(-y) * (y < 0 ? 0.25 : 0.18);
      tracking = true;
    },
    clear() {
      targetYaw = targetPitch = 0;
      tracking = false;
    },
    update(dt: number, active: boolean) {
      if (!active) {
        pose.yaw = pose.pitch = pose.tilt = pose.weight = 0;
        return pose;
      }
      const ease = 1 - Math.exp(-dt * (tracking ? 8 : 5));
      pose.yaw += (targetYaw - pose.yaw) * ease;
      pose.pitch += (targetPitch - pose.pitch) * ease;
      pose.tilt = -pose.yaw * 0.14;
      pose.weight += ((tracking ? 1 : 0) - pose.weight) * ease;
      return pose;
    },
  };
}

export function makeHeadTransform(yaw: number, tilt: number, pitch: number) {
  return {
    sway: yaw * 7,
    nod: -pitch * 3.2,
    yawSin: Math.sin(yaw), yawCos: Math.cos(yaw),
    pitchSin: Math.sin(pitch), pitchCos: Math.cos(pitch),
    tiltSin: Math.sin(tilt), tiltCos: Math.cos(tilt),
  };
}

/** Neck blending keeps the chest fixed; shallow turns suit the frontal artwork. */
export function transformHeadPoint(
  x: number, y: number, z: number, pose: ReturnType<typeof makeHeadTransform>,
  out: Float32Array, index: number,
) {
  if (y <= -10) {
    out[index] = x;
    out[index + 1] = y;
    out[index + 2] = z;
    return;
  }
  const u = Math.min(1, (y + 10) / 9);
  const weight = u * u * (3 - 2 * u);
  const rx = x * pose.yawCos + z * pose.yawSin;
  const rz = z * pose.yawCos - x * pose.yawSin;
  const py = (y + 4) * pose.pitchCos - rz * pose.pitchSin;
  const pz = (y + 4) * pose.pitchSin + rz * pose.pitchCos;
  const tx = rx * pose.tiltCos - py * pose.tiltSin + pose.sway;
  const ty = rx * pose.tiltSin + py * pose.tiltCos - 4 + pose.nod;
  out[index] = x + (tx - x) * weight;
  out[index + 1] = y + (ty - y) * weight;
  out[index + 2] = z + (pz - z) * weight;
}
