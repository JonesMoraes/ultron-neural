{
  const field = (id) => document.getElementById(id);
  const button = field("btn-location-current");
  const citySearch = field("btn-geocode-city");
  const feedback = field("location-current-feedback");
  const latitude = field("setting-latitude");
  const longitude = field("setting-longitude");
  const confirmed = field("setting-location-confirmed");
  const fields = [field("setting-city"), field("setting-state"), field("setting-country"), latitude, longitude];

  if (button && feedback && latitude && longitude && confirmed) {
    button.addEventListener("click", () => {
      if (!navigator.geolocation) {
        feedback.textContent = "Localização indisponível neste navegador. Preencha as coordenadas manualmente.";
        return;
      }

      const previous = fields.map((input) => input?.value);
      const previousConfirmation = confirmed.checked;
      const citySearchWasDisabled = citySearch?.disabled;
      button.disabled = true;
      if (citySearch) citySearch.disabled = true;
      feedback.textContent = "Buscando localização atual…";

      function finish(message) {
        feedback.textContent = message;
        button.disabled = false;
        if (citySearch) citySearch.disabled = citySearchWasDisabled;
      }

      function failed(error) {
        const messages = {
          1: "Permissão de localização negada. Autorize o acesso no navegador e tente novamente.",
          2: "A localização atual está indisponível. Confira o serviço de localização do dispositivo.",
          3: "A busca demorou demais. Tente novamente ou preencha as coordenadas manualmente.",
        };
        finish(messages[error.code] || "Não foi possível buscar a localização atual.");
      }

      try {
        navigator.geolocation.getCurrentPosition(({ coords }) => {
          if (fields.some((input, index) => input?.value !== previous[index]) ||
              confirmed.checked !== previousConfirmation) {
            finish("Os dados mudaram durante a busca. Use o botão novamente se quiser atualizar as coordenadas.");
            return;
          }
          latitude.value = String(coords.latitude);
          longitude.value = String(coords.longitude);
          latitude.dispatchEvent(new Event("input", { bubbles: true }));
          longitude.dispatchEvent(new Event("input", { bubbles: true }));
          confirmed.checked = false;
          finish("Coordenadas preenchidas. Confira a cidade e o país, marque a confirmação e salve.");
        }, failed, { timeout: 15000, maximumAge: 0 });
      } catch (error) {
        failed(error);
      }
    });
  }
}

{
  const field = id => document.getElementById(id);
  const query = field("location-query");
  const find = field("location-find");
  const options = field("location-options");
  const status = field("location-search-status");
  const selection = field("location-selection");
  const panel = field("tab-panel-location");
  const city = field("setting-city");
  const state = field("setting-state");
  const country = field("setting-country");
  const lat = field("setting-latitude");
  const lon = field("setting-longitude");
  const confirmed = field("setting-location-confirmed");
  const weatherIdentity = field("setting-weather-identity");
  const weatherTest = field("location-weather-test");
  const weatherStatus = field("location-weather-status");
  let revision = 0;

  function describeSelection() {
    const name = [city.value, state.value, country.value].filter(Boolean).join(" · ");
    selection.textContent = confirmed.checked && lat.value && lon.value
      ? "Local da previsão: " + (name || "coordenadas confirmadas")
      : name ? `Cidade selecionada: ${name}. Confirme as coordenadas para usar a previsão.`
        : "Nenhuma cidade selecionada. Busque uma cidade para configurar a previsão.";
    if (weatherTest) weatherTest.disabled = !confirmed.checked || !lat.value || !lon.value;
  }

  function invalidate() {
    revision++;
    options.replaceChildren();
    status.textContent = "";
    if (weatherStatus) weatherStatus.textContent = "";
    find.disabled = false;
  }

  function choose(place) {
    invalidate();
    city.value = place.city;
    state.value = place.state;
    country.value = place.country;
    lat.value = String(place.latitude);
    lon.value = String(place.longitude);
    // Cancela buscas antigas dos campos manuais antes de confirmar a escolha.
    lat.dispatchEvent(new Event("input", { bubbles: true }));
    confirmed.checked = true;
    confirmed.dispatchEvent(new Event("change", { bubbles: true }));
    query.value = place.city;
    const ready = weatherIdentity.value.trim();
    status.textContent = ready ? "Cidade selecionada. Salve esta aba para aplicar."
      : "Cidade selecionada. Para testar o clima, informe a identificação do serviço abaixo.";
    describeSelection();
  }

  async function search() {
    invalidate();
    const text = query.value.trim();
    if (text.length < 2) {
      status.textContent = "Digite pelo menos duas letras da cidade.";
      query.focus();
      return;
    }
    const current = revision;
    find.disabled = true;
    status.textContent = "Buscando cidades…";
    try {
      const response = await fetch("/api/config/geocode", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ city: text, choices: true }),
      });
      const data = await response.json();
      if (current !== revision) return;
      if (!response.ok || !data.ok || !Array.isArray(data.choices)) {
        throw new Error(data.error || "Não foi possível buscar a cidade.");
      }
      for (const place of data.choices) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "settings-btn-inline";
        button.textContent = [place.city, place.state, place.country].filter(Boolean).join(" · ");
        button.addEventListener("click", () => choose(place));
        options.append(button);
      }
      status.textContent = options.childElementCount ? "Selecione a cidade na lista."
        : "Nenhuma cidade encontrada. Confira o nome ou use o GPS.";
    } catch (error) {
      if (current === revision) status.textContent = error.message || "Falha na busca. Tente novamente.";
    } finally {
      if (current === revision) find.disabled = false;
    }
  }

  if (panel && query && find) {
    query.addEventListener("input", invalidate);
    query.addEventListener("keydown", event => {
      if (event.key === "Enter") {
        event.preventDefault();
        void search();
      }
    });
    find.addEventListener("click", search);
    field("location-weather-default")?.addEventListener("click", () => {
      const identity = weatherIdentity;
      identity.value = "ULTRON-Neural/2.8.1 (Jones Moraes; https://github.com/JonesMoraes/ultron-neural)";
      identity.dispatchEvent(new Event("input", { bubbles: true }));
      status.textContent = "Identificação preenchida. Você já pode testar o clima e salvar esta aba para manter o contato.";
    });
    field("location-manual")?.addEventListener("input", () => { invalidate(); describeSelection(); });
    confirmed.addEventListener("change", describeSelection);
    new MutationObserver(() => { invalidate(); describeSelection(); }).observe(panel, { attributes: true, attributeFilter: ["class"] });
    window.addEventListener("elo:config-updated", () => { invalidate(); describeSelection(); });
    describeSelection();
  }

  if (weatherTest && weatherStatus) {
    weatherTest.addEventListener("click", async () => {
      const latitudeValue = Number(lat?.value);
      const longitudeValue = Number(lon?.value);
      if (!confirmed?.checked || !Number.isFinite(latitudeValue) || !Number.isFinite(longitudeValue)) {
        weatherStatus.textContent = "Selecione uma cidade e confirme as coordenadas antes do teste.";
        return;
      }
      weatherTest.disabled = true;
      weatherTest.textContent = "Testando conexão…";
      weatherStatus.textContent = "Consultando o MET Norway…";
      try {
        const response = await fetch("/api/config/weather/test", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            latitude: latitudeValue,
            longitude: longitudeValue,
            weather_user_agent: weatherIdentity?.value.trim() || "",
          }),
        });
        const data = await response.json();
        if (!response.ok || !data.ok) throw new Error(data.error || "Não foi possível consultar a previsão.");
        const temperature = Number.isFinite(data.temp_c) ? ` Temperatura: ${data.temp_c} °C.` : "";
        const updatedAt = data.updated_at ? new Date(data.updated_at).toLocaleString("pt-BR") : "horário não informado";
        weatherStatus.textContent = `Conexão funcionando com ${data.provider || "MET Norway"}.${temperature} Dados atualizados em ${updatedAt}.`;
      } catch (error) {
        weatherStatus.textContent = error?.message || "Falha ao testar a previsão. Verifique a internet e a identificação do serviço.";
      } finally {
        weatherTest.textContent = "Testar previsão";
        describeSelection();
      }
    });
  }
}
