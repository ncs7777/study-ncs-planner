const planId = Number(new URLSearchParams(location.search).get("id"));
let plan = null;
let settings = {};
let editing = null;
const form = $("task-form");

const canEdit = () => plan.access === "owner" || plan.access === "editor";
const canWrite = () => plan.access !== "observer";

async function loadPlan() {
  const before = plan?.access;
  plan = await api(`/api/plans/${planId}`);
  document.title = `${plan.title} · Study Necessary Planner`;
  $("title").textContent = plan.title;
  $("role").textContent = ROLES[plan.access];
  $("role").className = `role ${plan.access}`;
  $("owner").textContent = plan.access === "owner" ? "" : `Власник: ${plan.owner_name}`;
  $("description").textContent = plan.description || "";
  $("progress").replaceChildren(progressBar(plan.percent, true),
    el("p", "small", `Виконано ${plan.done} з ${plan.total} (${plan.percent}%)`));

  const isOwner = plan.access === "owner";
  $("owner-buttons").classList.toggle("hidden", !isOwner);
  $("access-section").classList.toggle("hidden", !isOwner);
  form.classList.toggle("hidden", !canEdit());
  $("message-form").classList.toggle("hidden", !canWrite());
  $("read-only").classList.toggle("hidden", canWrite());
  $("content").classList.remove("hidden");
  renderTasks();
  if (isOwner && before !== "owner") loadAccess();
}

function renderTasks() {
  const days = Map.groupBy ? Map.groupBy(plan.tasks, (t) => t.starts_at.slice(0, 10)) : groupByDay(plan.tasks);
  const blocks = [...days].map(([day, tasks]) => {
    const block = el("div", "day");
    block.append(el("h3", "", showDay(day + "T00:00:00")), ...tasks.map(taskRow));
    return block;
  });
  $("tasks").replaceChildren(...blocks);
  if (!plan.tasks.length) {
    $("tasks").append(el("p", "empty", canEdit() ? "Записів ще немає. Додайте перше заняття або дедлайн." : "Записів ще немає."));
  }
}

function groupByDay(tasks) {
  const days = new Map();
  for (const t of tasks) {
    const day = t.starts_at.slice(0, 10);
    days.set(day, [...(days.get(day) || []), t]);
  }
  return days;
}

function taskRow(task) {
  const row = el("div", "task" + (task.is_done ? " done" : ""));
  const check = el("input");
  check.type = "checkbox";
  check.checked = task.is_done;
  check.disabled = !canEdit();
  check.setAttribute("aria-label", `Виконано: ${task.title}`);
  check.onchange = async () => {
    await run("task-message", () => apiJson(`/api/plans/tasks/${task.id}`, "PATCH", { is_done: check.checked }));
    await loadPlan();
  };

  const time = el("span", "time" + (isOverdue(task) ? " overdue" : ""),
    showTime(task.starts_at) + (task.ends_at ? `–${showTime(task.ends_at)}` : ""));
  const body = el("div", "task-body");
  body.append(el("span", "title", task.title));
  if (task.notes) body.append(el("span", "small", task.notes));
  if (task.updated_by) body.append(el("span", "small", `Останні зміни: ${task.updated_by}`));
  row.append(check, time, body, el("span", `kind ${task.kind}`, KINDS[task.kind]));

  if (canEdit()) {
    row.append(
      iconButton("✎", `Змінити «${task.title}»`, () => startEdit(task)),
      iconButton("✕", `Видалити «${task.title}»`, async () => {
        if (!confirm(`Видалити «${task.title}»?`)) return;
        if (editing?.id === task.id) stopEdit();
        if (await run("task-message", () => api(`/api/plans/tasks/${task.id}`, { method: "DELETE" }))) await loadPlan();
      }),
    );
  }
  return row;
}

const sessions = el("optgroup"), important = el("optgroup");
sessions.label = "Заняття";
important.label = "Важливі події";
for (const [kind, name] of Object.entries(KINDS)) (SESSION_KINDS.includes(kind) ? sessions : important).append(option(kind, name));
form.kind.append(sessions, important);

function syncDuration() {
  const isSession = SESSION_KINDS.includes(form.kind.value);
  $("duration-label").classList.toggle("hidden", !isSession);
  form.duration_min.disabled = !isSession;
  form.duration_min.placeholder = plan?.access === "owner" && settings[form.kind.value]
    ? `типово ${settings[form.kind.value].duration_min}` : "типова";
}
form.kind.onchange = syncDuration;

function startEdit(task) {
  editing = task;
  form.title.value = task.title;
  form.kind.value = task.kind;
  form.starts_at.value = task.starts_at.slice(0, 16);
  form.duration_min.value = task.duration_min || "";
  form.notes.value = task.notes || "";
  $("form-title").textContent = `Змінити «${task.title}»`;
  $("save").textContent = "Зберегти зміни";
  $("cancel").classList.remove("hidden");
  syncDuration();
  form.scrollIntoView({ behavior: "smooth", block: "center" });
  form.title.focus({ preventScroll: true });
}

function stopEdit() {
  editing = null;
  form.title.value = form.notes.value = form.duration_min.value = "";
  $("form-title").textContent = "Додати до плану";
  $("save").textContent = "Додати";
  $("cancel").classList.add("hidden");
  syncDuration();
}
$("cancel").onclick = stopEdit;

form.onsubmit = async (e) => {
  e.preventDefault();
  const body = {
    title: form.title.value, kind: form.kind.value, starts_at: form.starts_at.value,
    notes: form.notes.value.trim() || null,
  };
  if (SESSION_KINDS.includes(body.kind) && form.duration_min.value) body.duration_min = Number(form.duration_min.value);
  let saved;
  const ok = await run("task-message", async () => {
    saved = editing
      ? await apiJson(`/api/plans/tasks/${editing.id}`, "PATCH", body)
      : await apiJson(`/api/plans/${planId}/tasks`, "POST", body);
  });
  if (!ok) return;
  stopEdit();
  
  if (saved.conflicts.length) say("task-message", `Збережено, але час перетинається з: ${saved.conflicts.join(", ")}`, "warning");
  else say("task-message", "Збережено", "success");
  await loadPlan();
};

$("rename").onclick = () => {
  $("plan-form").classList.toggle("hidden");
  $("plan-form").title.value = plan.title;
  $("plan-form").description.value = plan.description || "";
};
$("plan-form").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target;
  const ok = await run("plan-message", () =>
    apiJson(`/api/plans/${planId}`, "PATCH", { title: f.title.value, description: f.description.value }));
  if (ok) { f.classList.add("hidden"); await loadPlan(); }
};
$("delete-plan").onclick = async () => {
  if (!confirm(`Видалити план «${plan.title}» разом з усіма записами?`)) return;
  if (await run("plan-message", () => api(`/api/plans/${planId}`, { method: "DELETE" }))) location.href = "plans.html";
};

for (const role of ["observer", "commenter", "editor"]) $("access-form").level.append(option(role, ROLES[role]));

function setAccess(email, level) {
  return apiJson(`/api/social/plans/${planId}/access`, "POST", { email, level });
}

async function loadAccess() {
  await run("access-message", async () => {
    const people = await api(`/api/social/plans/${planId}/access`);
    $("people").replaceChildren(...people.map((p) => {
      const row = el("div", "person");
      const who = el("div", "task-body");
      who.append(el("span", "title", p.user_name), el("span", "small", p.user_email));
      const select = el("select");
      select.setAttribute("aria-label", `Роль: ${p.user_name}`);
      for (const role of ["observer", "commenter", "editor"]) select.append(option(role, ROLES[role]));
      select.value = p.level;
      select.onchange = async () => {
        const ok = await run("access-message", () => setAccess(p.user_email, select.value));
        await (ok ? say("access-message", "Роль змінено", "success") : (select.value = p.level));
      };
      row.append(who, select, iconButton("✕", `Закрити доступ: ${p.user_name}`, async () => {
        if (!confirm(`Закрити доступ для ${p.user_name}?`)) return;
        if (await run("access-message", () => api(`/api/social/access/${p.id}`, { method: "DELETE" }))) await loadAccess();
      }));
      return row;
    }));
    if (!people.length) $("people").append(el("p", "small", "План бачите лише ви."));
  });
}

$("access-form").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target;
  if (!await run("access-message", () => setAccess(f.email.value, f.level.value))) return;
  f.email.value = "";
  await loadAccess();
  say("access-message", "Доступ надано", "success");
};

function showMessages(update) {
  for (const id of update.deleted) document.querySelector(`[data-message="${id}"]`)?.remove();
  const box = $("messages");
  const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 60;
  for (const m of update.messages) {
    if (box.querySelector(`[data-message="${m.id}"]`)) continue;
    const item = el("div", m.kind === "change" ? "msg change" : "msg");
    item.dataset.message = m.id;
    if (m.kind === "change") {
      item.append(el("span", "", `${m.author_name}: ${m.text}`), el("span", "small", showMoment(m.created_at)));
    } else {
      const head = el("div", "msg-head");
      head.append(el("b", "", m.author_name), el("span", "small", showMoment(m.created_at)));
      if (m.can_delete) {
        head.append(iconButton("✕", "Видалити повідомлення", () =>
          run("chat-message", () => api(`/api/social/messages/${m.id}`, { method: "DELETE" }))));
      }
      item.append(head, el("p", "", m.text));
    }
    box.append(item);
  }
  $("no-messages").classList.toggle("hidden", box.children.length > 0);
  if (atBottom) box.scrollTop = box.scrollHeight;
}

let firstUpdate = true;
function onUpdate(update) {
  const planChanged = !firstUpdate && update.messages.some((m) => m.kind === "change");
  if (planChanged || update.level !== plan.access) {
    setTimeout(() => loadPlan().catch(() => {}), update.level !== plan.access ? 700 : 0);
  }
  firstUpdate = false;
  showMessages(update);
}

$("message-form").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target;
  if (await run("chat-message", () => apiJson(`/api/social/plans/${planId}/messages`, "POST", { text: f.text.value }))) f.reset();
};
$("message-form").text.onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("message-form").requestSubmit(); }
};

function closed(text) {
  $("content").classList.add("hidden");
  $("title").textContent = "План недоступний";
  $("role").textContent = "";
  say("plan-message", text);
}

(async () => {
  try {
    await loadPlan();
  } catch (err) {
    if (err.status === 401) goLogin();
    else closed(err.message);
    return;
  }
  const soon = new Date();
  soon.setHours(soon.getHours() + 1, 0, 0, 0);
  form.starts_at.value = isoDateTime(soon);
  settings = Object.fromEntries((await api("/api/plans/settings").catch(() => [])).map((s) => [s.kind, s]));
  syncDuration();
  connectLive(`/api/social/plans/${planId}/stream`, {
    onUpdate,
    onRevoked: () => closed("Власник закрив доступ до цього плану або видалив його."),
    onState: (online) => {
      $("live").textContent = online ? "наживо" : "з'єднання…";
      $("live").className = online ? "live on" : "live";
    },
  });
})();
