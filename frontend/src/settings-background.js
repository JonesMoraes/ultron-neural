const byId = id => document.getElementById(id);
const taskInput = byId("task-queue-query");
const taskStart = byId("task-queue-start");
const taskList = byId("task-queue-list");
const taskStatus = byId("task-queue-status");
const routineName = byId("routine-name");
const routineQuery = byId("routine-query");
const routineSchedule = byId("routine-schedule");
const routineCreate = byId("routine-create");
const routineStatus = byId("routine-status");
const routineList = byId("routine-list");
const settingsDrawer = byId("settings-drawer");
const taskLabels = new Map([
  ["queued", "Na fila"], ["running", "Em execução"], ["cancelling", "Cancelando"],
  ["cancelled", "Cancelada"], ["completed", "Concluída"], ["failed", "Falhou"],
  ["interrupted", "Interrompida ao fechar o aplicativo"],
]);
let taskRevision = 0;
let taskTimer;

function activePersona() {
  return document.documentElement.dataset.persona === "jinx" ? "jinx" : "elo";
}

function addButton(parent, label, action, payload) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "settings-btn-inline";
  button.textContent = label;
  button.addEventListener("click", () => void loadTasks({ action, ...payload }));
  parent.append(button);
}

function renderRoutines(routines) {
  if (!routineList) return;
  routineList.replaceChildren();
  for (const routine of routines) {
    const row = document.createElement("div");
    row.className = "background-task-row";
    const name = document.createElement("strong");
    name.textContent = routine.name;
    const detail = document.createElement("span");
    detail.textContent = `${routine.query} · ${routine.schedule ? `Diariamente às ${routine.schedule}` : "Manual"}${routine.enabled ? "" : " (pausada)"}`;
    row.append(name, detail);
    addButton(row, "Executar agora", "run-routine", { id: routine.id });
    if (routine.schedule) addButton(row, routine.enabled ? "Pausar horário" : "Reativar horário", "toggle-routine", { id: routine.id, enabled: !routine.enabled });
    addButton(row, "Excluir rotina", "remove-routine", { id: routine.id });
    routineList.append(row);
  }
}

function renderTasks(tasks) {
  if (!taskList || !taskStatus) return false;
  const openResults = new Set([...taskList.querySelectorAll("details[open]")].map(node => node.dataset.task));
  taskList.replaceChildren();
  let pending = false;
  for (const task of tasks) {
    const row = document.createElement("div");
    row.className = "background-task-row";
    const title = document.createElement("strong");
    title.textContent = task.routine_name ? `${task.routine_name} · ${task.query}` : task.query;
    const status = document.createElement("span");
    status.textContent = taskLabels.get(task.status) || task.status;
    row.append(title, status);
    if (["queued", "running", "cancelling"].includes(task.status)) {
      pending = true;
      const progress = document.createElement("progress");
      progress.max = 100;
      progress.value = task.progress;
      progress.setAttribute("aria-label", "Progresso da pesquisa");
      row.append(progress);
      if (task.status !== "cancelling") addButton(row, "Cancelar", "cancel", { id: task.id });
    }
    if (task.result) {
      const details = document.createElement("details");
      details.dataset.task = task.id;
      details.open = openResults.has(task.id);
      const summary = document.createElement("summary");
      summary.textContent = "Ver resultado";
      const result = document.createElement("p");
      result.textContent = task.result;
      details.append(summary, result);
      row.append(details);
    }
    if (task.error) {
      const error = document.createElement("span");
      error.textContent = task.error;
      row.append(error);
    }
    taskList.append(row);
  }
  taskStatus.textContent = tasks.length ? "" : "Nenhuma tarefa nesta persona.";
  return pending;
}

async function loadTasks(action) {
  if (!taskList || !taskStatus || !taskStart) return;
  clearTimeout(taskTimer);
  const revision = ++taskRevision;
  const persona = activePersona();
  const url = `/api/tasks?persona=${persona}`;
  taskStart.disabled = Boolean(action);
  if (routineCreate) routineCreate.disabled = Boolean(action);
  try {
    const response = await fetch(url, {
      cache: "no-store",
      ...(action && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(action) }),
    });
    const data = await response.json();
    if (revision !== taskRevision) return;
    if (!response.ok || !Array.isArray(data.tasks)) throw new Error(data.error || "Não foi possível consultar a fila.");
    if (action?.action === "search" && taskInput) taskInput.value = "";
    const routines = Array.isArray(data.routines) ? data.routines : [];
    renderRoutines(routines);
    if (routineStatus && action?.action === "create-routine") {
      routineStatus.textContent = "Rotina salva.";
      routineName.value = "";
      routineQuery.value = "";
      routineSchedule.value = "";
    } else if (routineStatus && action?.action === "run-routine") routineStatus.textContent = "Rotina enviada para a fila de tarefas.";
    else if (routineStatus && action?.action?.endsWith("-routine")) routineStatus.textContent = "";
    const pending = renderTasks(data.tasks);
    if ((pending || routines.some(item => item.schedule && item.enabled)) && !settingsDrawer?.classList.contains("is-closed")) {
      taskTimer = setTimeout(() => void loadTasks(), pending ? 900 : 10000);
    }
  } catch (error) {
    if (revision === taskRevision) {
      const status = action?.action?.endsWith("-routine") ? routineStatus : taskStatus;
      if (status) status.textContent = error instanceof Error ? error.message : "Não foi possível consultar as tarefas.";
      if (action && !settingsDrawer?.classList.contains("is-closed")) taskTimer = setTimeout(() => void loadTasks(), 1800);
    }
  } finally {
    if (revision === taskRevision) {
      taskStart.disabled = false;
      if (routineCreate) routineCreate.disabled = false;
    }
  }
}

taskStart?.addEventListener("click", () => {
  const query = taskInput?.value.trim() || "";
  if (!query) {
    if (taskStatus) taskStatus.textContent = "Digite um termo de busca.";
    taskInput?.focus();
    return;
  }
  void loadTasks({ action: "search", query });
});
taskInput?.addEventListener("keydown", event => {
  if (event.key === "Enter") { event.preventDefault(); taskStart?.click(); }
});
routineCreate?.addEventListener("click", () => {
  const name = routineName?.value.trim() || "";
  const query = routineQuery?.value.trim() || "";
  if (!name || !query) {
    if (routineStatus) routineStatus.textContent = "Preencha o nome e o termo de busca.";
    (name ? routineQuery : routineName)?.focus();
    return;
  }
  void loadTasks({ action: "create-routine", name, query, schedule: routineSchedule?.value || "" });
});
window.addEventListener("elo:open-settings", () => void loadTasks());
window.addEventListener("elo:persona-switch", () => void loadTasks());

const factsRoot = byId("settings-memory-facts");
const factsRefresh = byId("memory-facts-refresh");
const factsList = byId("memory-facts-list");
const factsStatus = byId("memory-facts-status");
let factsRevision = 0;
async function loadMemoryFacts(action, id) {
  if (!factsRoot || !factsList || !factsStatus) return;
  const revision = ++factsRevision;
  const persona = activePersona();
  factsRoot.disabled = true;
  factsList.replaceChildren();
  factsStatus.textContent = "Consultando memória…";
  try {
    let response = await fetch(`/api/memory/facts?persona=${persona}`, action && {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action, id }),
    });
    let data = await response.json();
    let notice = "";
    if (action && response.status === 400) {
      notice = data.error || "Ação indisponível.";
      response = await fetch(`/api/memory/facts?persona=${persona}`);
      data = await response.json();
    }
    if (revision !== factsRevision) return;
    if (!response.ok || !Array.isArray(data.pending) || !Array.isArray(data.approved)) throw new Error(data.error || "Não foi possível consultar a memória.");
    const renderGroup = (title, entries, needsReview) => {
      if (!entries.length) return;
      const heading = document.createElement("h4");
      heading.textContent = title;
      factsList.append(heading);
      for (const fact of entries) {
        const row = document.createElement("div");
        row.className = "memory-fact-row";
        const text = document.createElement("span");
        text.textContent = `${fact.label}: ${fact.value}`;
        row.append(text);
        const actionButton = (label, actionName) => {
          const button = document.createElement("button");
          button.type = "button";
          button.className = "settings-btn-inline";
          button.textContent = label;
          button.addEventListener("click", () => void loadMemoryFacts(actionName, fact.id));
          row.append(button);
        };
        if (needsReview) { actionButton("Aprovar", "approve"); actionButton("Rejeitar", "reject"); }
        else if (fact.can_undo) actionButton("Desfazer", "undo");
        factsList.append(row);
      }
    };
    renderGroup("Aguardando revisão", data.pending, true);
    renderGroup("Fatos aprovados", data.approved, false);
    factsStatus.textContent = notice || (data.pending.length || data.approved.length ? "" : "Nenhuma proposta ou fato aprovado nesta persona.");
  } catch (error) {
    if (revision === factsRevision) factsStatus.textContent = error instanceof Error ? error.message : "Não foi possível consultar a memória.";
  } finally {
    if (revision === factsRevision) factsRoot.disabled = false;
  }
}
factsRefresh?.addEventListener("click", () => void loadMemoryFacts());
window.addEventListener("elo:open-settings", () => void loadMemoryFacts());
window.addEventListener("elo:persona-switch", () => void loadMemoryFacts());

const shortcut = byId("settings-desktop-shortcut");
const shortcutStatus = byId("settings-desktop-shortcut-status");
shortcut?.addEventListener("click", async () => {
  shortcut.disabled = true;
  if (shortcutStatus) shortcutStatus.textContent = "Criando atalho…";
  try {
    const response = await fetch("/api/app/desktop-shortcut", { method: "POST" });
    const result = await response.json();
    if (!response.ok || !result.ok) throw new Error(result.error || "Não foi possível criar o atalho.");
    if (shortcutStatus) shortcutStatus.textContent = "Atalho ULTRON Neural pronto na área de trabalho.";
  } catch (error) {
    if (shortcutStatus) shortcutStatus.textContent = error instanceof Error ? error.message : "Não foi possível criar o atalho.";
  } finally { shortcut.disabled = false; }
});

const installer = byId("settings-installer-generate");
const installerFolder = byId("settings-installer-folder");
const installerStatus = byId("settings-installer-status");
let installerTimer;
let installerRevision = 0;
async function installerRequest(action) {
  const response = await fetch("/api/app/installer", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action }),
    signal: AbortSignal.timeout(8000),
  });
  const result = await response.json();
  if (!response.ok || result.ok === false) throw new Error(result.error || "Não foi possível concluir esta ação.");
  return result;
}
function renderInstaller(result, revision) {
  if (revision !== installerRevision) return;
  const running = result.state === "running";
  if (installer) installer.disabled = running;
  if (installerFolder) installerFolder.hidden = result.state !== "done";
  if (installerStatus) installerStatus.textContent = running ? "Gerando instalador… Deixe o ULTRON aberto até terminar."
    : result.state === "done" ? `Instalador gerado: ${result.name}` : result.error || "";
  if (installerStatus) installerStatus.title = result.state === "done" ? result.path || "" : "";
  clearTimeout(installerTimer);
  if (running) installerTimer = setTimeout(() => void checkInstaller(revision), 1600);
}
async function checkInstaller(revision) {
  try { renderInstaller(await installerRequest("status"), revision); }
  catch (error) { if (revision === installerRevision && installerStatus) installerStatus.textContent = error.message; }
}
installer?.addEventListener("click", async () => {
  const revision = ++installerRevision;
  installer.disabled = true;
  if (installerStatus) installerStatus.textContent = "Preparando instalador…";
  try { renderInstaller(await installerRequest("start"), revision); }
  catch (error) { renderInstaller({ state: "error", error: error.message }, revision); }
});
installerFolder?.addEventListener("click", async () => {
  try { renderInstaller(await installerRequest("open-folder"), installerRevision); }
  catch (error) { if (installerStatus) installerStatus.textContent = error.message; }
});
