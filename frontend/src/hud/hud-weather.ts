import { type HudCard, clearCardTimers, safeHudText } from "./hud-card";

export interface WeatherHudData {
  type?: "weather_hud";
  location: string;
  temp_c: number;
  feels_like_c: number;
  temp_min: number;
  temp_max: number;
  condition_text: string;
  condition_emoji?: string;
  temp_emoji?: string;
  icon_type: "sun" | "moon" | "cloudy_day" | "cloudy_night" | "cloudy" | "rainy_day" | "rainy_night" | "rain" | "storm" | "snow" | "fog" | string;
  is_day: boolean;
  humidity: number;
  wind_kmh: number;
  rain_prob: number;
  rain_mm: number;
  indoor_temp_c?: number | null;
  indoor_label?: string;
  source?: string;
  updated_at?: string;
  forecast_at?: string;
}

function renderWeatherCelestialIcon(iconType: string, _isDay: boolean): string {
  switch (iconType) {
    case "sun":
      return `
        <div class="weather-icon-sun-wrap">
          <div class="weather-sun-core"></div>
        </div>
      `;
    case "moon":
      return `
        <div class="weather-icon-moon-wrap">
          <div class="weather-moon-crescent"></div>
          <div class="weather-moon-stars">
            <span class="weather-star s1">✦</span>
            <span class="weather-star s2">✦</span>
            <span class="weather-star s3">✦</span>
          </div>
        </div>
      `;
    case "rainy_day":
      return `
        <div class="weather-icon-rain-wrap">
          <div class="weather-sun-mini"></div>
          <div class="weather-cloud"></div>
          <div class="weather-rain-drops">
            <span class="drop d1"></span>
            <span class="drop d2"></span>
            <span class="drop d3"></span>
            <span class="drop d4"></span>
          </div>
        </div>
      `;
    case "rainy_night":
      return `
        <div class="weather-icon-rain-wrap">
          <div class="weather-moon-mini"></div>
          <div class="weather-cloud"></div>
          <div class="weather-rain-drops">
            <span class="drop d1"></span>
            <span class="drop d2"></span>
            <span class="drop d3"></span>
            <span class="drop d4"></span>
          </div>
        </div>
      `;
    case "rain":
      return `
        <div class="weather-icon-rain-wrap">
          <div class="weather-cloud"></div>
          <div class="weather-rain-drops">
            <span class="drop d1"></span>
            <span class="drop d2"></span>
            <span class="drop d3"></span>
            <span class="drop d4"></span>
          </div>
        </div>
      `;
    case "storm":
      return `
        <div class="weather-icon-storm-wrap">
          <div class="weather-cloud storm-cloud"></div>
          <div class="weather-lightning-bolt">⚡</div>
          <div class="weather-rain-drops">
            <span class="drop d1"></span>
            <span class="drop d2"></span>
            <span class="drop d3"></span>
          </div>
        </div>
      `;
    case "snow":
      return `
        <div class="weather-icon-snow-wrap">
          <div class="weather-cloud"></div>
          <div class="weather-snow-flakes">
            <span class="flake f1">❄</span>
            <span class="flake f2">❄</span>
            <span class="flake f3">❄</span>
          </div>
        </div>
      `;
    case "fog":
      return `
        <div class="weather-icon-fog-wrap">
          <div class="fog-line f1"></div>
          <div class="fog-line f2"></div>
          <div class="fog-line f3"></div>
        </div>
      `;
    case "cloudy_day":
      return `
        <div class="weather-icon-cloud-wrap">
          <div class="weather-sun-mini"></div>
          <div class="weather-cloud"></div>
        </div>
      `;
    case "cloudy_night":
      return `
        <div class="weather-icon-cloud-wrap">
          <div class="weather-moon-mini"></div>
          <div class="weather-cloud"></div>
        </div>
      `;
    case "cloudy":
      return `
        <div class="weather-icon-cloud-wrap">
          <div class="weather-cloud cloud-neutral"></div>
        </div>
      `;
    default:
      return `
        <div class="weather-icon-neutral-wrap">
          <div class="weather-horizon-ring"></div>
          <div class="weather-horizon-line"></div>
        </div>
      `;
  }
}

export function showHolographicWeather(hud: HudCard, data: WeatherHudData): void {
  const { container: hudMediaContainer, timers, clearAllHuds, playSound, applyState, escapeText: escapeDiaryText } = hud;
  if (!hudMediaContainer) return;
  if (!data || typeof data !== "object" || Array.isArray(data)) data = {} as WeatherHudData;
  clearAllHuds();
  playSound("hud", 0.34);

  clearCardTimers(timers);

  const esc = (value: unknown, fallback = ""): string => escapeDiaryText(safeHudText(value, fallback));
  const reading = (value: unknown, digits: number | null = null, min = -Infinity, max = Infinity): string => {
    if (typeof value !== "number" || !Number.isFinite(value) || value < min || value > max) return "—";
    return digits === null ? String(value) : value.toFixed(digits);
  };
  const location = safeHudText(data.location, "Local não informado");
  const isDay = data.is_day === true ? true : data.is_day === false ? false : null;
  const knownIcon = ["sun","moon","cloudy_day","cloudy_night","cloudy","rainy_day","rainy_night","rain","storm","snow","fog","unknown"].includes(data.icon_type);
  const indoorValid = typeof data.indoor_temp_c === "number" && Number.isFinite(data.indoor_temp_c);
  const fallbackCondEmoji = (iconType: string): string => {
    switch (iconType) {
      case "sun": return "☀️";
      case "moon": return "🌙";
      case "cloudy_day": return "⛅";
      case "cloudy_night":
      case "cloudy": return "☁️";
      case "rainy_day": return "🌦️";
      case "rainy_night":
      case "rain": return "🌧️";
      case "storm": return "⛈️";
      case "snow": return "❄️";
      case "fog": return "🌫️";
      default: return "";
    }
  };
  const fallbackTempEmoji = (tempVal: unknown): string => {
    if (typeof tempVal !== "number" || !Number.isFinite(tempVal)) return "";
    if (tempVal >= 32) return "🔥";
    if (tempVal >= 25) return "☀️";
    if (tempVal >= 18) return "🌤️";
    if (tempVal >= 11) return "🧥";
    return "❄️";
  };
  const condEmojiText = safeHudText(data.condition_emoji, fallbackCondEmoji(data.icon_type));
  const tempEmojiText = safeHudText(data.temp_emoji, fallbackTempEmoji(data.temp_c));
  const card = document.createElement("div");
  card.className = "hud-weather-card";
  card.innerHTML = `
    <div class="hud-weather-header">
      <div class="hud-weather-badge">
        <span class="hud-weather-badge-dot"></span>
        <span>PREVISÃO METEOROLÓGICA • ESTIMATIVA</span>
      </div>
      <span class="hud-weather-location-tag">${esc(location)}</span>
    </div>

    <div class="hud-weather-body">
      <!-- Bloco Celestial com Ícone Dinâmico -->
      <div class="hud-weather-celestial-block">
        <div class="hud-weather-icon-stage">
          ${knownIcon ? renderWeatherCelestialIcon(data.icon_type, isDay === true) : ""}
        </div>
        <div class="hud-weather-condition-row">
          ${condEmojiText ? `<span class="hud-weather-condition-emoji">${esc(condEmojiText)}</span>` : ""}
          <span class="hud-weather-condition-title">${esc(data.condition_text, "Condição não informada")}</span>
        </div>
        <span class="hud-weather-time-indicator">${isDay === null ? 'Período não informado' : isDay ? '✦ Período Diurno' : '✦ Noite Estelar'}</span>
        <span class="hud-weather-time-indicator">${esc(data.source, "Fonte não informada")} • ${esc(data.updated_at, "Atualização não informada")}</span>
        <span class="hud-weather-time-indicator">Intervalo: ${esc(data.forecast_at, "Intervalo não informado")} • previsão de modelo, não medição local</span>
        ${data.source === 'MET Norway' ? '<span class="hud-weather-time-indicator"><a href="https://www.met.no/" target="_blank" rel="noopener noreferrer">MET Norway</a> • <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a></span>' : ''}
      </div>

      <!-- Externa e leitura interna opcional -->
      <div class="hud-weather-data-block">
        <!-- Externa -->
        <div class="hud-temp-card outdoor">
          <div class="hud-temp-tag">
            <span class="hud-temp-dot outdoor-dot"></span>
            <span>EXTERNA • ${esc(location.split(',')[0])}</span>
          </div>
          <div class="hud-temp-main-row">
            <span class="hud-temp-digits">${reading(data.temp_c, 1)}°</span>
            ${tempEmojiText ? `<span class="hud-temp-emoji">${esc(tempEmojiText)}</span>` : ""}
            <div class="hud-temp-extra-col">
              <span class="hud-temp-feels">Sensação ${reading(data.feels_like_c, 1)}°C</span>
              <span class="hud-temp-range">Mín ${reading(data.temp_min, 0)}° • Máx ${reading(data.temp_max, 0)}°</span>
            </div>
          </div>
          <div class="hud-weather-metrics-grid">
            <div class="weather-metric-item">
              <span class="weather-metric-label">🌧️ Chuva</span>
              <span class="weather-metric-val">${reading(data.rain_prob, null, 0, 100)}% (${reading(data.rain_mm, null, 0)}mm)</span>
            </div>
            <div class="weather-metric-item">
              <span class="weather-metric-label">💧 Umidade</span>
              <span class="weather-metric-val">${reading(data.humidity, null, 0, 100)}%</span>
            </div>
            <div class="weather-metric-item">
              <span class="weather-metric-label">💨 Vento</span>
              <span class="weather-metric-val">${reading(data.wind_kmh, null, 0)} km/h</span>
            </div>
          </div>
        </div>

        <!-- Leitura interna opcional, sem presumir fornecedor -->
        ${indoorValid ? `
        <div class="hud-temp-card indoor">
          <div class="hud-temp-tag">
            <span class="hud-temp-dot indoor-dot"></span>
            <span>INTERNA • LEITURA INFORMADA</span>
          </div>
          <div class="hud-temp-main-row">
            <span class="hud-temp-digits indoor-digits">${reading(data.indoor_temp_c, 1)}°</span>
            <div class="hud-temp-extra-col">
              <span class="hud-indoor-source">${esc(data.indoor_label, "Fonte não informada")}</span>
              <span class="hud-indoor-status">Origem e atualização não verificadas</span>
            </div>
          </div>
        </div>
        ` : ''}
      </div>
    </div>
  `;

  hudMediaContainer.appendChild(card);
  applyState("executing");

  timers.display = setTimeout(() => {
    card.classList.add("is-exiting");
    timers.exit = setTimeout(() => {
      hudMediaContainer.innerHTML = "";
    }, 650);
  }, 16000);
}
