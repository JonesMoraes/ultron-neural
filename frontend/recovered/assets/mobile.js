(function () {
  "use strict";
  var root = document.documentElement;
  var isMobile = window.matchMedia("(max-width: 820px)").matches ||
    window.matchMedia("(pointer: coarse)").matches;
  if (!isMobile) return;
  root.classList.add("is-ultron-mobile");

  var ua = navigator.userAgent || "";
  if (/UltronAndroid/i.test(ua)) root.classList.add("is-ultron-webview");

  // Safe area / viewport height dinâmico para teclado virtual
  function updateVh() {
    var vv = window.visualViewport;
    var h = vv ? vv.height : window.innerHeight;
    root.style.setProperty("--ultron-dvh", h + "px");
  }
  updateVh();
  if (window.visualViewport) {
    window.visualViewport.addEventListener("resize", updateVh);
    window.visualViewport.addEventListener("scroll", updateVh);
  }
  window.addEventListener("resize", updateVh);

  // Oculta ações exclusivas do PC (instalador, atalho, escolher pasta local)
  function hidePcOnly() {
    var needles = ["installer", "desktop-shortcut", "pick-folder", "open-folder", "camera-pc", "screen-pc"];
    document.querySelectorAll("button, a, section, div").forEach(function (el) {
      var id = (el.id || "").toLowerCase();
      if (needles.some(function (n) { return id.indexOf(n) !== -1; })) {
        el.setAttribute("data-pc-only", "true");
      }
    });
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", hidePcOnly);
  } else {
    hidePcOnly();
  }

  // Evita que o app seja arrastado para baixo (pull-to-refresh) no WebView
  document.addEventListener("touchmove", function (e) {
    if (e.target && e.target.closest && e.target.closest("#conversation-log, .settings-body")) return;
    if (window.scrollY === 0) e.preventDefault();
  }, { passive: false });

  // Mantém a tela ligada quando suportado (durante voz ao vivo o app pode ligar)
  if ("wakeLock" in navigator) {
    window.__ultronWakeLock = null;
    window.ultronKeepScreenOn = async function (enabled) {
      try {
        if (enabled && !window.__ultronWakeLock) {
          window.__ultronWakeLock = await navigator.wakeLock.request("screen");
        } else if (!enabled && window.__ultronWakeLock) {
          await window.__ultronWakeLock.release();
          window.__ultronWakeLock = null;
        }
      } catch (err) {
        // silencioso: nem todo WebView suporta
      }
    };
  }
})();
