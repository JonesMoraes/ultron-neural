function hasRemoteCookie() {
  try {
    return document.cookie.split(";").some(value => value.trim() === "ultron_remote=1");
  } catch {
    return false;
  }
}
export const isRemoteProject = location.protocol === "https:" && !location.port &&
  (hasRemoteCookie() || location.hostname.endsWith(".ts.net") || location.hostname.endsWith(".trycloudflare.com"));

export function ultronSocketAddress(kind, queryParameter, fallback) {
  if (isRemoteProject) return "wss://" + location.host + "/remote/ws/" + kind;
  const port = Number(new URLSearchParams(location.search).get(queryParameter)) || fallback;
  return "ws://" + (location.hostname || "127.0.0.1") + ":" + port + "/";
}

const computer = document.getElementById("ultron-remote-computer");
const mobile = document.getElementById("ultron-remote-mobile");
const field = name => document.getElementById("ultron-remote-" + name);
computer.hidden = isRemoteProject;
mobile.hidden = !isRemoteProject;

if (isRemoteProject) {
  const watch = field("watch");
  const frame = field("frame");
  const status = field("mobile-status");
  let watching = false;
  let revision = 0;
  let timer;
  let imageUrl;
  let controller;

  function stop(message) {
    watching = false;
    revision++;
    controller?.abort();
    clearTimeout(timer);
    if (imageUrl) URL.revokeObjectURL(imageUrl);
    imageUrl = undefined;
    frame.hidden = true;
    frame.removeAttribute("src");
    watch.textContent = "Ver tela do computador";
    status.textContent = message;
  }

  async function updateFrame(ticket) {
    controller = new AbortController();
    try {
      const reply = await fetch("/remote/screen.jpg", {
        cache: "no-store",
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(8000)]),
      });
      if (ticket !== revision) return;
      if (!reply.ok) {
        stop(reply.status === 403 ? "A visualização da tela precisa estar liberada no painel do computador."
          : reply.status === 401 ? "A sessão expirou. Abra um novo link de acesso."
          : "A tela não está disponível. Confira se o computador está com a sessão aberta.");
        return;
      }
      const picture = await reply.blob();
      if (ticket !== revision) return;
      const previous = imageUrl;
      imageUrl = URL.createObjectURL(picture);
      frame.src = imageUrl;
      frame.hidden = false;
      if (previous) URL.revokeObjectURL(previous);
      status.textContent = "Visualizando a tela do computador.";
      timer = setTimeout(() => void updateFrame(ticket), 1100);
    } catch {
      if (ticket === revision) stop("A conexão da tela foi interrompida.");
    }
  }

  watch.addEventListener("click", () => {
    if (watching) {
      stop("Visualização pausada.");
      return;
    }
    watching = true;
    watch.textContent = "Parar visualização";
    status.textContent = "Carregando a tela do computador…";
    void updateFrame(++revision);
  });
  field("logout").addEventListener("click", async () => {
    stop("Encerrando a sessão…");
    try {
      const reply = await fetch("/remote/logout", { method: "POST" });
      if (!reply.ok && reply.status !== 401) throw Error();
      location.replace("/remote/pair");
    } catch {
      status.textContent = "Não foi possível confirmar a revogação. Você pode revogar pelo computador.";
    }
  });
  window.addEventListener("pagehide", () => stop(""));
} else {
  const status = field("host-status");
  const pair = field("pair");
  const revoke = field("revoke");
  const provider = field("provider");
  const email = field("email");
  const screen = field("screen-allow");
  const inviteUrl = field("invite-url");
  const inviteForm = field("invite-form");
  const qrPreview = field("qr-preview");
  const qrImage = field("qr-image");
  let busy = false;
  let inviteExpiry;
  let invitePoll;

  function clearInvite() {
    clearTimeout(inviteExpiry);
    clearInterval(invitePoll);
    inviteUrl.value = "";
    inviteForm.hidden = true;
    qrPreview.hidden = true;
    qrImage.removeAttribute("src");
  }

  async function request(url, payload) {
    const reply = await fetch(url, {
      signal: AbortSignal.timeout(7000), cache: "no-store",
      ...(payload && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }),
    });
    const data = await reply.json();
    if (!reply.ok || data.ok === false) throw Error(data.error || "Não foi possível preparar o acesso remoto.");
    return data;
  }

  const tunnel = (action, fields) => request("/api/app/remote-start", { action, ...fields });
  const control = (path, data) => request("http://127.0.0.1:13027/control/" + path, data);
  const pause = () => new Promise(resolve => setTimeout(resolve, 650));

  function render(state) {
    const running = ["ready", "starting"].includes(state.state);
    const isFunnel = provider.value === "funnel";
    pair.disabled = busy || running;
    revoke.disabled = busy || !running;
    provider.disabled = busy || running;
    email.disabled = busy || running || isFunnel;
    screen.disabled = busy || running;
    if (!running) clearInvite();
    status.textContent = state.error || (state.state === "starting" ? "Iniciando o túnel protegido…" :
      state.state === "ready" ? "Túnel ativo. Use Revogar acesso para encerrá-lo." :
      isFunnel ? "Selecione o transporte e gere o QR Code." : "Informe o e-mail autorizado e gere o QR Code.");
  }

  async function refresh() {
    if (busy) return;
    try { render(await tunnel("status")); }
    catch (error) { status.textContent = error.message; }
  }

  async function showInvite(link, expiresIn) {
    clearInvite();
    inviteUrl.value = link;
    inviteForm.hidden = false;
    inviteExpiry = setTimeout(() => {
      clearInvite();
      status.textContent = "O convite expirou. Revogue o acesso para gerar outro.";
    }, (Number(expiresIn) || 600) * 1000);
    invitePoll = setInterval(async () => {
      if (busy) return;
      try {
        const next = await control("status");
        if (!busy && inviteUrl.value === link && !next.inviteActive) {
          clearInvite();
          status.textContent = next.sessionActive ? "O navegador remoto está vinculado." : "O convite encerrou.";
        }
      } catch {
        if (!busy) void refresh();
      }
    }, 2500);
    try {
      const { inviteQrDataURL } = await import("./ultron-remote-qr.js");
      if (inviteUrl.value === link) {
        qrImage.src = inviteQrDataURL(link);
        qrPreview.hidden = false;
      }
    } catch {
      if (inviteUrl.value === link) status.textContent = "QR Code indisponível. Copie o link para vincular.";
    }
  }

  pair.addEventListener("click", async () => {
    const isFunnel = provider.value === "funnel";
    if (busy || (!isFunnel && !email.reportValidity())) return;
    busy = true;
    render({ state: "starting" });
    try {
      let state = await tunnel("start", isFunnel
        ? { provider: "funnel" }
        : { provider: "cloudflare", email: email.value.trim() });
      for (let i = 0; i < 60 && state.state === "starting"; i++) {
        await pause();
        state = await tunnel("status");
      }
      if (state.state !== "ready") throw Error(state.error || "O túnel não ficou disponível.");
      const invite = await control("invite", { screen: screen.checked });
      busy = false;
      render(state);
      status.textContent = "Escaneie o QR Code e confirme o código recebido por e-mail.";
      void showInvite(invite.link, invite.expiresIn);
    } catch (error) {
      busy = false;
      try { render(await tunnel("status")); } catch { render({ state: "idle" }); }
      status.textContent = error.message;
    }
  });

  revoke.addEventListener("click", async () => {
    if (busy) return;
    busy = true;
    try {
      const state = await tunnel("stop");
      busy = false;
      render(state);
      status.textContent = "Acesso revogado e túnel encerrado.";
    } catch (error) {
      busy = false;
      await refresh();
      status.textContent = error.message;
    }
  });
  field("refresh").addEventListener("click", () => void refresh());
  field("copy").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(inviteUrl.value); status.textContent = "Link copiado."; }
    catch { inviteUrl.select(); status.textContent = "Copie o link selecionado."; }
  });
  document.querySelector('[data-tab="remote-access"]').addEventListener("click", () => void refresh());
  window.addEventListener("pagehide", clearInvite);
}
