import { type HudCard, clearCardTimers, safeHudText, safeHudWebUrl, setHudImageSource } from "./hud-card";

export interface SportsTeamInfo {
  name?: string;
  short?: string;
  abbreviation?: string;
  score?: string;
  logo?: string;
  color?: string;
}

export interface SportsMatchItem {
  is_live?: boolean;
  state?: string;
  id?: string;
  name?: string;
  short_name?: string;
  status?: string;
  status_desc?: string;
  detail?: string;
  clock?: string;
  period?: number;
  home_team?: SportsTeamInfo;
  away_team?: SportsTeamInfo;
  is_upcoming?: boolean;
  kickoff?: string;
}

export interface SportsScoreboardPayload {
  queried_at?: string;
  message?: string;
  partial?: boolean;
  league?: string;
  matches?: SportsMatchItem[];
  query?: string;
  source_label?: string;
  google_summary?: string;
}

export function showHolographicScoreboard(hud: HudCard, payload: SportsScoreboardPayload): void {
  const { container: hudSportsContainer, timers, clearAllHuds, playSound, applyState, escapeText: escapeDiaryText } = hud;
  if (!hudSportsContainer) return;
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) payload = {};
  clearAllHuds();
  playSound("hud", 0.32);

  clearCardTimers(timers);

  const matches = Array.isArray(payload.matches) ? payload.matches.filter(m =>
    m && typeof m === "object" && !Array.isArray(m)).slice(0, 3) : [];
  const esc = (value: unknown): string => escapeDiaryText(safeHudText(value));
  const score = (value: unknown): string => {
    const text = typeof value === "number" && Number.isFinite(value) && value >= 0 ? String(value) : safeHudText(value);
    return /^\d+(?:\.\d+)?$/.test(text) ? text : "-";
  };
  const card = document.createElement("div");
  card.className = "hud-sports-card";

  const sourceLabel = safeHudText(payload.source_label, "ESPN");
  const sourceTag = esc(sourceLabel);
  const isGoogleSource = sourceLabel.toUpperCase().includes("GOOGLE");
  const leagueName = esc(safeHudText(payload.league, isGoogleSource ? "Google Esportes" : "ESPN Esportes"));
  const firstMatch = matches[0] || {};
  const isLive = firstMatch.is_live === true;
  const isUpcomingHeader = firstMatch.is_upcoming === true;
  const statusClass = isLive ? "hud-sports-status-badge live" : (isUpcomingHeader ? "hud-sports-status-badge upcoming" : "hud-sports-status-badge");
  const statusText = isLive ? "AO VIVO" : (isUpcomingHeader ? "AGENDADO" : esc(safeHudText(firstMatch.status, isGoogleSource ? "BUSCA GOOGLE" : "CONSULTA ESPN")));

  let matchesHtml = "";
  for (const m of matches) {
    const home = m.home_team || {};
    const away = m.away_team || {};
    const homeLogo = `<img alt="" class="hud-sports-team-logo" />`;
    const awayLogo = `<img alt="" class="hud-sports-team-logo" />`;
    const homeName = esc(safeHudText(home.short) || safeHudText(home.name, "Casa"));
    const awayName = esc(safeHudText(away.short) || safeHudText(away.name, "Fora"));
    const homeScore = score(home.score);
    const awayScore = score(away.score);
    const isUpcoming = m.is_upcoming === true;
    const matchDetail = esc(isUpcoming ? (safeHudText(m.kickoff) || safeHudText(m.status)) :
      (safeHudText(m.status) || safeHudText(m.detail) || safeHudText(m.kickoff)));

    const scoreWrapContent = isUpcoming ? `
      <div class="hud-sports-score-display is-upcoming">
        <span class="hud-sports-vs-badge">VS</span>
      </div>
      <span class="hud-sports-kickoff-time">${matchDetail}</span>
    ` : `
      <div class="hud-sports-score-display">
        <span class="hud-sports-score-num">${homeScore}</span>
        <span class="hud-sports-score-vs">×</span>
        <span class="hud-sports-score-num">${awayScore}</span>
      </div>
      <span class="hud-sports-match-detail">${matchDetail}</span>
    `;

    matchesHtml += `
      <div class="hud-sports-match">
        <div class="hud-sports-team home">
          <span class="hud-sports-team-name" title="${esc(home.name)}">${homeName}</span>
          ${homeLogo}
        </div>
        <div class="hud-sports-score-wrap">
          ${scoreWrapContent}
        </div>
        <div class="hud-sports-team away">
          ${awayLogo}
          <span class="hud-sports-team-name" title="${esc(away.name)}">${awayName}</span>
        </div>
      </div>
    `;
  }

  const googleSummaryText = safeHudText(payload.google_summary);
  const googleSummaryHtml = googleSummaryText
    ? `<div class="hud-sports-google-summary">${esc(googleSummaryText)}</div>`
    : "";
  const emptyMessageHtml = (!matchesHtml && !googleSummaryHtml)
    ? `<p class="hud-sports-match-detail" style="padding:14px 20px">${esc(safeHudText(payload.message, "Sem partida correspondente na consulta."))}</p>`
    : "";

  card.innerHTML = `
    <div class="hud-sports-header">
      <div class="hud-sports-league-badge">
        <span class="hud-sports-espn-tag${isGoogleSource ? " is-google" : ""}">${sourceTag}</span>
        <span>${leagueName}</span>
      </div>
      <span class="${statusClass}">${statusText}</span>
    </div>
    <div class="hud-sports-matches">
      ${matchesHtml}${googleSummaryHtml}${emptyMessageHtml}
    </div>
    <div class="hud-sports-match-detail hud-sports-footer" style="padding:8px 14px;font-size:11px;opacity:.82">
      ${safeHudText(payload.queried_at) ? `Consultado ${esc(payload.queried_at)} · ` : ""}${sourceTag} · atualização por consulta${payload.partial === true ? " · cobertura parcial" : ""}
    </div>
  `;

  card.querySelectorAll<HTMLImageElement>(".hud-sports-team-logo").forEach((img, index) => {
    const match = matches[Math.floor(index / 2)];
    const team = index % 2 === 0 ? match.home_team : match.away_team;
    img.alt = safeHudText(team?.name);
    setHudImageSource(img, safeHudWebUrl(team?.logo));
  });
  hudSportsContainer.appendChild(card);
  applyState("executing");

  timers.display = setTimeout(() => {
    card.classList.add("is-exiting");
    timers.exit = setTimeout(() => {
      hudSportsContainer.innerHTML = "";
    }, 650);
  }, 7000);
}
