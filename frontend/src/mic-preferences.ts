const key = "elo_mic_mode";

export function readMicProtection(): boolean {
  try {
    return localStorage.getItem(key) === "protected";
  } catch {
    return false;
  }
}

export function saveMicProtection(enabled: boolean): void {
  try {
    localStorage.setItem(key, enabled ? "protected" : "open");
  } catch {
    // Storage may be blocked. Keep the current session and voice controls working.
  }
}
