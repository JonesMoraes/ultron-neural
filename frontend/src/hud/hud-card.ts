export interface HudTimers {
  display: ReturnType<typeof setTimeout> | null;
  exit: ReturnType<typeof setTimeout> | null;
}

export function clearCardTimers(timers: HudTimers): void {
  if (timers.display !== null) clearTimeout(timers.display);
  if (timers.exit !== null) clearTimeout(timers.exit);
  timers.display = timers.exit = null;
}

export interface HudCard {
  container: HTMLElement | null;
  timers: HudTimers;
  clearAllHuds(): void;
  playSound(category: "morph" | "hud", volume: number): void;
  applyState(state: "executing"): void;
  escapeText(value: unknown): string;
}

export function safeHudText(value: unknown, fallback = ""): string {
  return typeof value === "string" && value ? value : fallback;
}

export function safeHudWebUrl(value: unknown): string {
  if (typeof value !== "string") return "";
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) && !url.username && !url.password ? url.href : "";
  } catch { return ""; }
}

export function safeHudImageSource(value: unknown): string {
  if (typeof value !== "string") return "";
  if (/^data:image\/(?:png|jpeg|gif|webp);base64,[A-Za-z0-9+/]+={0,2}$/i.test(value)) return value;
  return safeHudWebUrl(value);
}

export function setHudImageSource(image: HTMLImageElement, value: unknown, fallbackValue?: unknown): void {
  const source = safeHudImageSource(value);
  const fallback = safeHudImageSource(fallbackValue);
  const initial = source || fallback;
  if (!initial) { image.hidden = true; image.style.display = "none"; return; }
  let fallbackUsed = initial === fallback;
  image.addEventListener("error", () => {
    if (!fallbackUsed && fallback) {
      fallbackUsed = true;
      image.src = fallback;
    } else {
      image.hidden = true;
      image.style.display = "none";
      image.removeAttribute("src");
    }
  });
  image.src = initial;
}
