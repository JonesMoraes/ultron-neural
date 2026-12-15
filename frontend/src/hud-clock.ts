import { type HudCard, clearCardTimers, safeHudText } from "./hud-card";



export function showHolographicClock(
  hud: HudCard,
  timeInput: string | { time?: string; seconds?: string; date?: string },
  secondsInput?: string,
  dateInput?: string
): void {
  const { container: hudClockContainer, timers, clearAllHuds, playSound, applyState, escapeText: escapeDiaryText } = hud;
  if (!hudClockContainer) return;
  clearAllHuds();
  playSound("hud", 0.30);

  clearCardTimers(timers);

  const rawTime = safeHudText(typeof timeInput === "string" ? timeInput : timeInput?.time);
  const timeParts = rawTime.split(":");
  const now = new Date();
  const validTime = /^(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?$/.test(rawTime);
  const hours = validTime ? timeParts[0] : now.getHours().toString().padStart(2, "0");
  const minutes = validTime ? timeParts[1] : now.getMinutes().toString().padStart(2, "0");
  const rawSeconds = safeHudText(secondsInput) ||
    safeHudText(typeof timeInput === "object" ? timeInput?.seconds : undefined) ||
    (validTime ? timeParts[2] : "") || "";
  const seconds = /^[0-5]\d$/.test(rawSeconds) ? rawSeconds : now.getSeconds().toString().padStart(2, "0");
  const date = safeHudText(dateInput) ||
    safeHudText(typeof timeInput === "object" ? timeInput?.date : undefined) ||
    now.toLocaleDateString("pt-BR", { weekday: "long", day: "numeric", month: "long" }).toUpperCase();

  const card = document.createElement("div");
  card.className = "hud-clock-card";
  card.innerHTML = `
    <div class="hud-clock-header">
      <div class="hud-clock-badge">
        <span class="hud-clock-badge-dot"></span>
        <span>PROJEÇÃO TEMPORAL</span>
      </div>
      <span class="hud-clock-tz-tag">FUSO DO SISTEMA</span>
    </div>
    <div class="hud-clock-display">
      <span class="hud-clock-digits">${hours}<span class="hud-clock-colon">:</span>${minutes}</span>
      <div class="hud-clock-seconds-wrap">
        <span class="hud-clock-seconds">:${seconds}</span>
        <span class="hud-clock-sec-label">SEG</span>
      </div>
    </div>
    <div class="hud-clock-footer">
      <div class="hud-clock-date">${escapeDiaryText(date)}</div>
      <span class="hud-clock-sync-detail">HORÁRIO LOCAL</span>
    </div>
  `;

  hudClockContainer.appendChild(card);
  applyState("executing");

  timers.display = setTimeout(() => {
    card.classList.add("is-exiting");
    timers.exit = setTimeout(() => {
      hudClockContainer.innerHTML = "";
    }, 650);
  }, 6500);
}
