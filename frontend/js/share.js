const linkToken = new URLSearchParams(location.search).get("t");

async function loadPage() {
  if (!linkToken) { $("title").textContent = "Посилання некоректне"; return; }
  let data;
  try {
    data = await api(`/api/social/shared/${encodeURIComponent(linkToken)}`);
  } catch (err) {
    $("title").textContent = "Прогрес недоступний";
    $("error").textContent = err.message;
    $("achievements-section").classList.add("hidden");
    $("comments-section").classList.add("hidden");
    return;
  }

  if (getToken() && !data.can_comment) clearToken();

  $("title").textContent = `Прогрес: ${data.owner_name}`;
  document.title = `Прогрес: ${data.owner_name} · Study Necessary Planner`;
  renderProgress(data);
  $("achievements-section").classList.remove("hidden");
  renderAchievements($("achievements"), data.achievements);
  renderComments(data);
}

function renderProgress(data) {
  if (!data.progress) {
    $("error").textContent = data.progress_error;
    $("progress").classList.add("hidden");
    return;
  }
  const p = data.progress;
  $("error").textContent = "";
  $("progress").classList.remove("hidden");
  $("total-bar").style.width = p.percent + "%";
  $("total-text").textContent = `Виконано ${p.done_tasks} з ${p.total_tasks} записів (${p.percent}%) · планів: ${p.plans}`;
  $("deadline-text").textContent = p.next_deadline ? `Найближча важлива подія: ${showDate(p.next_deadline)}` : "";

  const list = p.by_plan.map((plan) => {
    const box = el("div", "plan");
    const head = el("div", "plan-head");
    head.append(el("h3", "", plan.title), el("span", "small", `${plan.percent}%`));
    box.append(head, progressBar(plan.percent), el("p", "small", `Виконано ${plan.done} з ${plan.total}`));
    return box;
  });
  $("by-plan").replaceChildren(...list);
  if (!p.by_plan.length) $("by-plan").append(el("p", "small", "Планів поки немає."));
}

function renderComments(data) {
  $("comments-section").classList.remove("hidden");
  const items = data.comments.map((c) => {
    const box = el("div", "comment");
    const head = el("div", "comment-head");
    head.append(el("b", "", c.author_name), el("span", "small", new Date(c.created_at).toLocaleString("uk-UA")));
    if (c.can_delete) {
      const del = el("button", "icon", "✕");
      del.title = "Видалити коментар";
      del.onclick = () => runComment(() => api(`/api/social/comments/${c.id}`, { method: "DELETE" }));
      head.append(del);
    }
    box.append(head, el("p", "", c.text));
    return box;
  });
  $("comments").replaceChildren(...items);
  if (!items.length) $("comments").append(el("p", "small", "Коментарів поки немає."));

  $("comment-form").classList.toggle("hidden", !data.can_comment);
  $("login-hint").classList.toggle("hidden", data.can_comment);
  $("login-link").href = "index.html?next=" + encodeURIComponent(`share.html?t=${linkToken}`);
}

async function runComment(action) {
  const msg = $("comment-message");
  msg.textContent = "";
  try {
    await action();
    await loadPage();
  } catch (err) {
    if (err.status === 401) clearToken();
    msg.textContent = err.status === 401 ? "Сесія завершилась, увійдіть знову" : err.message;
    msg.className = "message error";
    if (err.status === 401) await loadPage();
  }
}

$("comment-form").onsubmit = async (e) => {
  e.preventDefault();
  const form = e.target;
  const text = new FormData(form).get("text");
  await runComment(() => api(`/api/social/shared/${encodeURIComponent(linkToken)}/comments`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  }));
  if (!$("comment-message").textContent) form.reset();
};

loadPage();
