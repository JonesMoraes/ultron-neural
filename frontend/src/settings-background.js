const byId = id => document.getElementById(id);
const taskInput = byId("task-queue-query");
const taskStart = byId("task-queue-start");
const taskList = byId("task-queue-list");
const taskStatus = byId("task-queue-status");
const taskResult = byId("task-queue-result");
const routineName = byId("routine-name");
const routineQuery = byId("routine-query");
const routineSchedule = byId("routine-schedule");
const routineCreate = byId("routine-create");
const routineStatus = byId("routine-status");
const routineList = byId("routine-list");
const settingsDrawer = byId("settings-drawer");
const routineNew = byId("routine-new");
const routineForm = byId("routine-form");
const routineCancel = byId("routine-cancel");
const routineFrequency = byId("routine-frequency");
const routineTimeRow = byId("routine-time-row");
const routineWeekdayRow = byId("routine-weekday-row");
const routineWeekday = byId("routine-weekday");
const personaBadge = byId("memory-persona");
let editingRoutine = null;
let taskBusy = false;
let searchId = null;
const weekdays = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"];
const frequencies = { manual: "Manual", daily: "Diária", weekdays: "Dias úteis", weekly: "Semanal" };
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

function syncSearchButton() {
  if (taskStart) taskStart.disabled = taskBusy || !taskInput?.value.trim();
}

function syncTimeRow() {
  routineTimeRow.hidden = routineFrequency.value === "manual";
  routineWeekdayRow.hidden = routineFrequency.value !== "weekly";
}

function getRoutineFrequency(routine) {
  return routine?.frequency || (routine?.schedule ? "daily" : "manual");
}

function openRoutineForm(routine) {
  if (!routineForm || taskBusy) return;
  editingRoutine = routine?.id || null;
  routineName.value = routine?.name || "";
  routineQuery.value = routine?.query || "";
  routineSchedule.value = routine?.schedule || "";
  routineFrequency.value = getRoutineFrequency(routine);
  routineWeekday.value = String(routine?.weekday ?? 0);
  syncTimeRow();
  routineForm.hidden = false;
  routineNew.hidden = true;
  routineStatus.textContent = "";
  routineName.focus();
}

function closeRoutineForm() {
  if (!routineForm) return;
  editingRoutine = null;
  routineForm.hidden = true;
  routineNew.hidden = false;
}

function emptyNote(parent, text) {
  const note = document.createElement("p");
  note.className = "memory-note";
  note.textContent = text;
  parent.append(note);
}

function renderRoutines(routines) {
  if (!routineList) return;
  routineList.replaceChildren();
  if (!routines.length) emptyNote(routineList, "Nenhuma rotina salva.");
  for (const routine of routines) {
    const row = document.createElement("div");
    row.className = "background-task-row";
    const name = document.createElement("strong");
    name.textContent = routine.name;
    const detail = document.createElement("span");
    const frequency = getRoutineFrequency(routine);
    const day = frequency === "weekly" ? weekdays[routine.weekday] : frequencies[frequency];
    const schedule = routine.schedule ? ` às ${routine.schedule}${routine.enabled ? "" : " (pausada)"}` : "";
    detail.textContent = `${routine.query} · ${day}${schedule}`;
    row.append(name, detail);
    if (routine.last_run) {
      const lastRun = document.createElement("span");
      lastRun.textContent = `Último acionamento: ${new Date(routine.last_run).toLocaleString("pt-BR")}`;
      row.append(lastRun);
    }
    addButton(row, "Executar agora", "run-routine", { id: routine.id });
    const edit = document.createElement("button");
    edit.type = "button";
    edit.className = "settings-btn-inline";
    edit.textContent = "Editar";
    edit.addEventListener("click", () => openRoutineForm(routine));
    row.append(edit);
    if (routine.schedule) addButton(row, routine.enabled ? "Pausar horário" : "Reativar horário", "toggle-routine", { id: routine.id, enabled: !routine.enabled });
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "settings-btn-inline";
    remove.textContent = "Excluir";
    remove.addEventListener("click", () => {
      if (taskBusy) return;
      if (!window.confirm(`Excluir a rotina "${routine.name}"?`)) return;
      void loadTasks({ action: "remove-routine", id: routine.id });
    });
    row.append(remove);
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
  if (!tasks.length) emptyNote(taskList, "Nenhuma tarefa nesta persona.");
  return pending;
}

async function loadTasks(action) {
  if (!taskList || !taskStatus || !taskStart || taskBusy) return;
  clearTimeout(taskTimer);
  const revision = ++taskRevision;
  const persona = activePersona();
  const url = `/api/tasks?persona=${persona}`;
  taskBusy = Boolean(action);
  syncSearchButton();
  if (personaBadge) personaBadge.textContent = persona === "jinx" ? "Persona: JINX" : "Persona: ULTRON";
  if (routineCreate) routineCreate.disabled = Boolean(action);
  if (routineCancel) routineCancel.disabled = Boolean(action);
  try {
    const response = await fetch(url, {
      cache: "no-store",
      ...(action && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(action) }),
    });
    const data = await response.json();
    if (revision !== taskRevision) return;
    if (!response.ok || !Array.isArray(data.tasks)) throw new Error(data.error || "Não foi possível consultar a fila.");
    if (action?.action === "search") {
      searchId = data.search_id;
      if (taskInput?.value.trim() === action.query) taskInput.value = "";
    }
    const routines = Array.isArray(data.routines) ? data.routines : [];
    renderRoutines(routines);
    if (routineStatus && ["create-routine", "update-routine"].includes(action?.action)) {
      routineStatus.textContent = "Rotina salva.";
      closeRoutineForm();
    } else if (routineStatus && action?.action === "run-routine") routineStatus.textContent = "Rotina enviada para a fila de tarefas.";
    else if (routineStatus && action?.action?.endsWith("-routine")) {
      routineStatus.textContent = "";
      if (action.action === "remove-routine" && editingRoutine === action.id) closeRoutineForm();
    }
    const pending = renderTasks(data.tasks);
    const search = data.tasks.find(task => task.id === searchId);
    if (search || searchId) {
      taskStatus.textContent = search ? `${search.query} · ${taskLabels.get(search.status)}` : "";
      taskResult.textContent = search?.result || search?.error || "";
    } else if (!pending) taskStatus.textContent = "";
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
      taskBusy = false;
      syncSearchButton();
      if (routineCreate) routineCreate.disabled = false;
      if (routineCancel) routineCancel.disabled = false;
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
taskInput?.addEventListener("input", syncSearchButton);
routineNew?.addEventListener("click", () => openRoutineForm());
routineCancel?.addEventListener("click", closeRoutineForm);
routineFrequency?.addEventListener("change", syncTimeRow);
for (const field of [routineName, routineQuery, routineSchedule]) {
  field?.addEventListener("keydown", event => {
    if (event.key === "Enter") { event.preventDefault(); routineCreate?.click(); }
  });
}
routineCreate?.addEventListener("click", () => {
  const name = routineName?.value.trim() || "";
  const query = routineQuery?.value.trim() || "";
  if (!name || !query) {
    if (routineStatus) routineStatus.textContent = "Preencha o nome e o termo de busca.";
    (name ? routineQuery : routineName)?.focus();
    return;
  }
  const frequency = routineFrequency.value;
  const schedule = frequency === "manual" ? "" : routineSchedule.value;
  if (frequency !== "manual" && !schedule) {
    if (routineStatus) routineStatus.textContent = "Escolha o horário.";
    routineSchedule?.focus();
    return;
  }
  const action = editingRoutine ? { action: "update-routine", id: editingRoutine } : { action: "create-routine" };
  const weekday = frequency === "weekly" ? Number(routineWeekday.value) : null;
  void loadTasks({ ...action, name, query, schedule, frequency, weekday });
});
window.addEventListener("elo:open-settings", () => void loadTasks());
window.addEventListener("elo:persona-switch", () => {
  closeRoutineForm();
  taskBusy = false;
  searchId = null;
  if (taskInput) taskInput.value = "";
  if (taskStatus) taskStatus.textContent = "";
  if (taskResult) taskResult.textContent = "";
  if (routineStatus) routineStatus.textContent = "";
  taskList?.replaceChildren();
  routineList?.replaceChildren();
  void loadTasks();
});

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
