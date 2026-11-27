export type PerformanceMode = "auto" | "lite" | "balanced" | "high";
export type ResolvedTier = "lite" | "balanced" | "high";

export interface HardwareHints {
  rendererString?: string;
  cores?: number;
  deviceMemoryGb?: number;
  reducedMotion?: boolean;
}

export interface HardwareClassification {
  recommendedTier: ResolvedTier;
  isIntegratedOrSoftwareGpu: boolean;
  cpuShareMode: boolean;
  gpuLabel: string;
}

export interface QualityBudgets {
  requestedMode: PerformanceMode;
  tier: ResolvedTier;
  isIntegratedOrSoftwareGpu: boolean;
  cpuShareMode: boolean;
  gpuLabel: string;
  pixelRatioCap: number;
  normalParticles: number;
  maxFaceParticles: number;
  maxLines: number;
  emberRatio: number;
  landscapeScale: number;
  enableVoiceRefraction: boolean;
  enableBlurFx: boolean;
  blurMode: "full" | "soft" | "off";
  targetFps: number;
}

export const QUALITY_PRESETS: Record<ResolvedTier, Omit<QualityBudgets, "requestedMode" | "tier" | "isIntegratedOrSoftwareGpu" | "cpuShareMode" | "gpuLabel">> = {
  lite: {
    pixelRatioCap: 1.0,
    normalParticles: 1600,
    maxFaceParticles: 18000,
    maxLines: 3200,
    emberRatio: 0.25,
    landscapeScale: 0.35,
    enableVoiceRefraction: false,
    enableBlurFx: false,
    blurMode: "off",
    targetFps: 60,
  },
  balanced: {
    pixelRatioCap: 1.4,
    normalParticles: 3200,
    maxFaceParticles: 38000,
    maxLines: 12000,
    emberRatio: 0.70,
    landscapeScale: 0.80,
    enableVoiceRefraction: true,
    enableBlurFx: false,
    blurMode: "soft",
    targetFps: 60,
  },
  high: {
    pixelRatioCap: 2,
    normalParticles: 4500,
    maxFaceParticles: 60000,
    maxLines: 24000,
    emberRatio: 1.0,
    landscapeScale: 1.0,
    enableVoiceRefraction: true,
    enableBlurFx: true,
    blurMode: "full",
    targetFps: 60,
  },
};

export function normalizePerformanceMode(raw: unknown): PerformanceMode {
  const val = String(raw || "auto").trim().toLowerCase();
  if (val === "lite" || val === "balanced" || val === "high" || val === "auto") {
    return val;
  }
  return "auto";
}

export function classifyHardware(hints: HardwareHints = {}): HardwareClassification {
  const rawGpu = String(hints.rendererString || "").trim();
  const low = rawGpu.toLowerCase();
  const cores = typeof hints.cores === "number" && hints.cores > 0 ? hints.cores : 4;
  const mem = typeof hints.deviceMemoryGb === "number" && hints.deviceMemoryGb > 0 ? hints.deviceMemoryGb : 8;

  const isSoftware = /swiftshader|llvmpipe|software|basic render driver|microsoft basic/i.test(low);
  const hasDedicatedBrand = /nvidia|geforce|rtx|gtx|quadro|radeon\s+rx|radeon\s+pro|arc\s+a\d/i.test(low);
  const isIntegrated =
    !hasDedicatedBrand &&
    (/intel.*(uhd|hd graphics|iris|graphics)|radeon\(tm\)|\bamd\s+radeon\s+graphics\b|radeon\s+vega|vega|mali|adreno/i.test(low));
  const isLegacyIntegrated =
    !hasDedicatedBrand &&
    (/intel.*?\bhd\s*graphics(?:\s*(?:[2-5]\d\d\d|[2-5]\d\d|6\d\d))?(?:\s|$)/i.test(low) ||
      /radeon\s*r[2-7]\b/i.test(low) ||
      /geforce\s*(?:gt\s*\d{3}|mx\d{3})/i.test(low));

  if (
    hints.reducedMotion ||
    isSoftware ||
    (cores <= 4 && mem <= 4) ||
    (isLegacyIntegrated && (cores <= 4 || mem <= 4 || /\bhd\s*graphics\s*(?:[2-4]\d\d\d|[2-4]\d\d)\b/i.test(low)))
  ) {
    return {
      recommendedTier: "lite",
      isIntegratedOrSoftwareGpu: true,
      cpuShareMode: true,
      gpuLabel: rawGpu || "Vídeo integrado / CPU compartilhada",
    };
  }

  // GPU integrada / notebook nunca sobe para 'high' no modo automático, mesmo com 8+ threads/8 GB: usa perfil suave.
  if (isIntegrated || isLegacyIntegrated) {
    return {
      recommendedTier: "balanced",
      isIntegratedOrSoftwareGpu: true,
      cpuShareMode: true,
      gpuLabel: rawGpu || "GPU Integrada / Notebook",
    };
  }

  return {
    recommendedTier: "high",
    isIntegratedOrSoftwareGpu: false,
    cpuShareMode: false,
    gpuLabel: rawGpu || "GPU Padrão (Qualidade Máxima)",
  };
}

export function resolveQualityProfile(mode: PerformanceMode, hints: HardwareHints = {}, tierOverride?: ResolvedTier): QualityBudgets {
  const hw = classifyHardware(hints);
  const cleanMode = normalizePerformanceMode(mode);
  const tier: ResolvedTier = tierOverride ?? (cleanMode === "auto" ? hw.recommendedTier : cleanMode);
  let preset = QUALITY_PRESETS[tier];
  if (hw.isIntegratedOrSoftwareGpu && tier === "balanced") {
    preset = {
      ...preset,
      pixelRatioCap: 1.2,
      normalParticles: 2400,
      maxFaceParticles: 28000,
      maxLines: 9000,
      emberRatio: 0.55,
      landscapeScale: 0.7,
      enableVoiceRefraction: false,
      enableBlurFx: false,
      blurMode: "soft",
      targetFps: 60,
    };
  }
  return {
    requestedMode: cleanMode,
    tier,
    isIntegratedOrSoftwareGpu: hw.isIntegratedOrSoftwareGpu,
    cpuShareMode: hw.cpuShareMode || tier === "lite",
    gpuLabel: hw.gpuLabel,
    ...preset,
  };
}

export function stepDownTier(current: ResolvedTier): ResolvedTier {
  if (current === "high") return "balanced";
  return "lite";
}

export function detectWebGLRendererString(gl: WebGLRenderingContext | WebGL2RenderingContext | null | undefined): string {
  if (!gl) return "";
  try {
    const ext = gl.getExtension("WEBGL_debug_renderer_info");
    if (ext) {
      const val = gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
      if (typeof val === "string" && val.trim()) return val.trim();
    }
    const fallback = gl.getParameter(gl.RENDERER);
    return typeof fallback === "string" ? fallback.trim() : "";
  } catch {
    return "";
  }
}
