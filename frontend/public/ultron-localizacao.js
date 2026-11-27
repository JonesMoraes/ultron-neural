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

