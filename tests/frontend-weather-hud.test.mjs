import assert from 'node:assert/strict';
import test from 'node:test';
import {readFileSync} from 'node:fs';
import {setupHud} from './hud-test-utils.mjs';
const setup = t => setupHud(t,'function renderWeatherCelestialIcon(',
  '(window as unknown as {', 'hudMediaContainer');
const base={location:'Cidade, Estado',temp_c:25,feels_like_c:26,temp_min:20,temp_max:30,
  condition_text:'Céu limpo',icon_type:'sun',is_day:true,humidity:50,wind_kmh:10,rain_prob:0,rain_mm:0};
test('weather metadata cannot create executable elements', t => {
  const {w,hud}=setup(t); const bad='<img src=x onerror="bad()"><script>bad()</script>';
  w.showHolographicWeather({...base,location:bad,condition_text:bad,indoor_temp_c:23,indoor_label:bad,
    source:bad,updated_at:bad});
  assert.equal(hud.querySelectorAll('img,script,[onerror]').length,0);
  assert.equal(hud.querySelector('.hud-weather-location-tag').textContent,bad);
  assert.equal(hud.querySelector('.hud-weather-condition-title').textContent,bad);
  assert.ok(hud.querySelector('.hud-indoor-source').textContent.includes(bad));
});
test('weather missing and malformed data stays legible without fictitious temperatures', t => {
  const {w,hud}=setup(t);
  for(const payload of [null,{}, {...base,temp_c:'25',feels_like_c:NaN,temp_min:Infinity,temp_max:{},
    humidity:'<img onerror="bad()">',wind_kmh:[],rain_prob:101,rain_mm:-1,indoor_temp_c:'23'}]) {
    w.showHolographicWeather(payload);
    assert.ok(hud.querySelector('.hud-weather-card'));
    assert.ok(!/NaN|Infinity|undefined|\[object Object\]/.test(hud.textContent));
    assert.equal(hud.querySelector('.hud-temp-digits').textContent,'—°');
    assert.equal(hud.querySelector('.hud-temp-card.indoor'),null);
    assert.equal(hud.querySelectorAll('img,[onerror]').length,0);
  }
});
test('weather zero readings remain zero and indoor labels come from payload not a personal sensor', t => {
  const {w,hud}=setup(t);
  w.showHolographicWeather({...base,temp_c:0,feels_like_c:0,temp_min:0,temp_max:0,humidity:0,wind_kmh:0,
    indoor_temp_c:0,indoor_label:'Sensor autorizado'});
  assert.equal(hud.querySelector('.hud-temp-digits').textContent,'0.0°');
  assert.equal(hud.querySelector('.indoor-digits').textContent,'0.0°');
  assert.equal(hud.querySelector('.hud-indoor-source').textContent,'Sensor autorizado');
  assert.ok(!/Home Assistant|Sensor Studio|Climatizado/.test(hud.textContent));
});
test('weather does not claim live measurements or invent a known day period', t => {
  const {w,hud}=setup(t);
  w.showHolographicWeather({...base,is_day:'false',source:'Serviço de previsão',updated_at:'2026-09-30 23:00 UTC'});
  assert.ok(!/EM TEMPO REAL|Período Diurno|Noite Estelar/.test(hud.textContent));
  assert.ok(hud.textContent.includes('Serviço de previsão'));
  assert.ok(hud.textContent.includes('2026-09-30 23:00 UTC'));
});
test('weather percentages and nonnegative readings reject out-of-range values', t => {
  const {w,hud}=setup(t);
  w.showHolographicWeather({...base,humidity:101,wind_kmh:-3,rain_prob:-1,rain_mm:-2});
  assert.ok([...hud.querySelectorAll('.weather-metric-val')].every(el=>el.textContent.includes('—')));
});

test('weather forecast interval and fixed attribution are visible without trusting payload links', t => {
  const {w,hud}=setup(t);
  w.showHolographicWeather({...base,source:'MET Norway',data_kind:'forecast',
    forecast_at:'2026-10-01T06:00:00Z',updated_at:'2026-10-01T03:00:00Z',
    license_url:'javascript:bad()',source_url:'https://untrusted.example/'});
  assert.ok(hud.textContent.includes('2026-10-01T06:00:00Z'));
  assert.ok(hud.textContent.includes('modelo'));
  const license=hud.querySelector('a[href="https://creativecommons.org/licenses/by/4.0/"]');
  assert.ok(license);
  assert.ok(hud.querySelector('a[href="https://www.met.no/"]'));
  assert.equal(hud.querySelector('a[href^="javascript:"]'),null);
});

test('weather absent interval remains explicit instead of inventing current time', t => {
  const {w,hud}=setup(t);
  w.showHolographicWeather({...base,source:'Serviço desconhecido'});
  assert.match(hud.textContent,/Intervalo não informado/);
  assert.equal(hud.querySelector('a[href="https://www.met.no/"]'),null);
});

test('weather attribution links remain readable against the dark preview background', t => {
  const {w,hud}=setup(t);
  const style=w.document.createElement('style');
  // JSDOM omits Chromium's default blue link rule, observed in the QA screenshot.
  style.textContent='a { color: rgb(0, 0, 238); }\n'+readFileSync(new URL('../frontend/src/style.css',import.meta.url),'utf8');
  w.document.head.appendChild(style);
  w.showHolographicWeather({...base,source:'MET Norway'});
  const color=w.getComputedStyle(hud.querySelector('a')).color;
  const channels=color.match(/\d+/g).slice(0,3).map(Number);
  const luminance=rgb=>rgb.map(n=>n/255).map(n=>n<=0.04045?n/12.92:((n+0.055)/1.055)**2.4)
    .reduce((sum,n,i)=>sum+n*[0.2126,0.7152,0.0722][i],0);
  const light=luminance(channels),dark=luminance([17,24,39]);
  assert.ok((Math.max(light,dark)+0.05)/(Math.min(light,dark)+0.05)>=4.5,'attribution contrast too low');
});

test('weather neutral rain, cloudy, and snow icons render visible visuals without inventing sun or moon', t => {
  const {w,hud}=setup(t);
  for(const [iconType, conditionText] of [
    ['rain', 'Chuva prevista'],
    ['cloudy', 'Nebulosidade prevista'],
    ['snow', 'Neve ou precipitação mista prevista'],
  ]) {
    w.showHolographicWeather({...base,icon_type:iconType,condition_text:conditionText,is_day:null});
    const stage=hud.querySelector('.hud-weather-icon-stage');
    assert.ok(stage && stage.children.length > 0, `expected non-empty icon stage for ${iconType}`);
    assert.equal(stage.querySelector('.weather-sun-mini,.weather-moon-mini,.weather-sun-core,.weather-moon-crescent'), null, iconType);
    assert.match(hud.textContent, /Período não informado/);
  }
});

test('weather HUD displays weather and temperature emojis safely without creating HTML elements', t => {
  const {w,hud}=setup(t);
  w.showHolographicWeather({...base, temp_c:33.5, icon_type:'sun', condition_text:'Céu limpo previsto',
    condition_emoji:'☀️', temp_emoji:'🔥', is_day:true});
  const condEmoji=hud.querySelector('.hud-weather-condition-emoji');
  const tempEmoji=hud.querySelector('.hud-temp-emoji');
  assert.ok(condEmoji && condEmoji.textContent.includes('☀️'));
  assert.ok(tempEmoji && tempEmoji.textContent.includes('🔥'));

  const bad='<img src=x onerror="bad()">';
  w.showHolographicWeather({...base, temp_c:10.0, condition_emoji:bad, temp_emoji:bad});
  assert.equal(hud.querySelectorAll('img,script,[onerror]').length, 0);
});
