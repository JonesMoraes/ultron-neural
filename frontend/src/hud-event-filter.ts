function getHudEventDedupKey(data: Record<string, unknown>): string | undefined {
  const type = typeof data.type === "string" ? data.type : undefined;
  if (type === "close_visual_hud") {
    return `close_visual_hud:${String(data.target || "all")}`;
  }
  if (type === "news_hud") {
    const query = String(data.query || "");
    const title = String(data.title || "");
    const count = Array.isArray(data.articles) ? data.articles.length : 1;
    return `news_hud:${query}:${title}:${count}`;
  }
  if (type !== "music_hud") return type;
  const action = String(data.action || "");
  const track = data.track as { path?: string; filename?: string } | undefined;
  const trackId = track?.path || track?.filename || "";
  const vol = data.volume ?? data.percent ?? "";
  return `music_hud:${action}:${trackId}:${vol}`;
}

// Live and the event socket share one filter for the current persona.
export function createHudEventFilter(nowMs = () => performance.now()) {
  const recent = new Map<string, number>();

  function isDuplicateHudEvent(type?: string, customKey?: string): boolean {
    const key = customKey || type;
    if (!key) return false;
    const now = nowMs();
    const lastTime = recent.get(key);
    const windowMs = key.startsWith("music_hud:") ? 380 : 700;
    if (lastTime !== undefined && now - lastTime < windowMs) {
      return true;
    }
    recent.set(key, now);
    if (recent.size > 40) {
      for (const [k, t] of recent.entries()) {
        if (now - t > 2000) recent.delete(k);
      }
    }
    return false;
  }

  function shouldSkip(data: Record<string, unknown>): boolean {
    const type = data.type;
    if (typeof type !== "string" || type === "agents_health_hud" || type === "mcp_hud") return false;
    if (!(type.endsWith("_hud") || type.includes("morph") || type.startsWith("diary_") || type === "reset_orb")) {
      return false;
    }
    return isDuplicateHudEvent(type, getHudEventDedupKey(data));
  }

  return { shouldSkip, isDuplicateHudEvent, clear: () => recent.clear() };
}
