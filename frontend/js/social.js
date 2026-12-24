const shareSection = document.getElementById("share-section");
const linksList = document.getElementById("links-list");
const shareMessage = document.getElementById("share-message");
const achievementsSection = document.getElementById("achievements-section");
const myAchievements = document.getElementById("my-achievements");

async function loadAchievements() {
  achievementsSection.classList.remove("hidden");
  try {
    renderAchievements(myAchievements, await api("/api/social/achievements"));
  } catch (err) {
    myAchievements.replaceChildren(el("p", "message error", err.message));
  }
}

function hideAchievements() {
  achievementsSection.classList.add("hidden");
  myAchievements.replaceChildren();
}

function refreshAchievementsSoon() {
  setTimeout(loadAchievements, 1000);
  setTimeout(loadAchievements, 3000);
}

function shareInfo(text, type = "error") {
  shareMessage.textContent = text;
  shareMessage.className = `message ${type}`;
}

function fullUrl(link) {
  return new URL(link.url, location.href).href;
}

async function loadLinks() {
  shareSection.classList.remove("hidden");
  try {
    const links = await api("/api/social/links");
    linksList.replaceChildren(...links.map(renderLink));
    if (!links.length) linksList.append(el("p", "small", "Активних посилань поки немає."));
  } catch (err) {
    shareInfo(err.message);
  }
}

function hideLinks() {
  shareSection.classList.add("hidden");
  linksList.replaceChildren();
  shareMessage.textContent = "";
}

function renderLink(link) {
  const box = el("div", "link");

  const input = el("input");
  input.readOnly = true;
  input.value = fullUrl(link);
  input.onclick = () => input.select();

  const copy = el("button", "secondary", "Копіювати");
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(input.value);
      shareInfo("Посилання скопійовано", "success");
    } catch {
      input.select();
      shareInfo("Натисніть Ctrl+C, щоб скопіювати", "success");
    }
  };

  const open = el("a", "", "Відкрити");
  open.href = link.url;
  open.target = "_blank";

  const revoke = el("button", "icon", "Відкликати");
  revoke.onclick = async () => {
    if (!confirm("Відкликати посилання? Після цього за ним нічого не буде видно.")) return;
    await runSocial(() => api(`/api/social/links/${link.id}`, { method: "DELETE" }), "Посилання відкликано");
  };

  const row = el("div", "link-row");
  row.append(input, copy);
  const meta = el("div", "link-meta");
  meta.append(
    el("span", "small", `Створено ${new Date(link.created_at).toLocaleString("uk-UA")} · коментарів: ${link.comments_count}`),
    open, revoke,
  );
  box.append(row, meta);
  return box;
}

async function runSocial(action, okText = "") {
  try {
    await action();
    await loadLinks();
    if (okText) shareInfo(okText, "success");
  } catch (err) {
    if (err.status === 401) { clearToken(); showGuest("Сесія завершилась, увійдіть знову"); return; }
    shareInfo(err.message);
  }
}

document.getElementById("create-link").onclick = () =>
  runSocial(() => api("/api/social/links", { method: "POST" }), "Посилання створено");
