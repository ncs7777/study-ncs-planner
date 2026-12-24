const $ = (id) => document.getElementById(id);

const MENU = [
  ["plans.html", "Плани", "Study Plan Service"],
  ["schedule.html", "Розклад", "Study Plan Service"],
  ["shared.html", "Спільний доступ", "Sharing & Social Service"],
  ["achievements.html", "Досягнення", "Sharing & Social Service"],
  ["profile.html", "Профіль", "Auth Service"],
  ["status.html", "Стан системи", "усі сервіси"],
];

const KINDS = {
  lecture: "Лекція", practice: "Практика", reading: "Читання",
  exam_prep: "Підготовка до іспиту", self_study: "Самостійне навчання",
  deadline: "Дедлайн", exam: "Іспит", test: "Контрольна",
};
const SESSION_KINDS = ["lecture", "practice", "reading", "exam_prep", "self_study"];
const ROLES = { observer: "Спостерігач", commenter: "Коментатор", editor: "Редактор", owner: "Власник" };

function el(tag, className = "", text = "") {
  const e = document.createElement(tag);
  if (className) e.className = className;
  if (text !== "") e.textContent = text;
  return e;
}

function option(value, text) {
  const o = el("option", "", text);
  o.value = value;
  return o;
}

function iconButton(symbol, title, onclick) {
  const b = el("button", "icon", symbol);
  b.type = "button";
  b.title = title;
  b.setAttribute("aria-label", title);
  b.onclick = onclick;
  return b;
}

function say(id, text = "", type = "error") {
  $(id).textContent = text;
  $(id).className = `message ${type}`;
}

function progressBar(percent, big = false) {
  const bar = el("div", big ? "bar big" : "bar");
  const fill = el("div");
  fill.style.width = percent + "%";
  bar.append(fill);
  return bar;
}

function apiJson(path, method, body) {
  return api(path, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

const pad = (n) => String(n).padStart(2, "0");
const isoDate = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const isoDateTime = (d) => `${isoDate(d)}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
const showTime = (iso) => iso.slice(11, 16);
const showDay = (iso) => new Date(iso).toLocaleDateString("uk-UA", { weekday: "short", day: "numeric", month: "long" });
const showDate = (iso) => new Date(iso.length === 10 ? iso + "T00:00:00" : iso).toLocaleDateString("uk-UA");
const showMoment = (iso) => new Date(iso).toLocaleString("uk-UA", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

function isOverdue(task) {
  return !task.is_done && new Date(task.ends_at || task.starts_at) < new Date();
}

function goLogin() {
  clearToken();
  location.href = "index.html?next=" + encodeURIComponent(location.pathname.split("/").pop() + location.search);
}

async function run(messageId, action) {
  say(messageId);
  try {
    await action();
    return true;
  } catch (err) {
    if (err.status === 401) goLogin();
    else say(messageId, err.message);
    return false;
  }
}

function tokenData() {
  try {
    const part = getToken().split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    return JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(part), (c) => c.charCodeAt(0))));
  } catch { return {}; }
}

function drawHeader() {
  const page = location.pathname.split("/").pop() || "index.html";
  const signedIn = Boolean(getToken());
  const active = page === "plan.html" ? "plans.html" : page;
  const header = el("header");
  const brand = el("a", "brand", "Study Necessary Planner");
  brand.href = signedIn ? "plans.html" : "index.html";
  header.append(brand);

  if (signedIn) {
    const nav = el("nav");
    nav.setAttribute("aria-label", "Головне меню");
    for (const [href, title] of MENU) {
      const a = el("a", "", title);
      a.href = href;
      if (href === active) a.setAttribute("aria-current", "page");
      nav.append(a);
    }
    const out = el("button", "secondary small-btn", "Вийти");
    out.onclick = () => { clearToken(); location.href = "index.html"; };
    const who = el("div", "who");
    who.append(el("span", "small", tokenData().name || ""), out);
    header.append(who, nav);
  } else if (page !== "index.html") {
    const a = el("a", "", "Увійти");
    a.href = "index.html";
    header.append(a);
  }
  document.body.prepend(header);

  const item = MENU.find(([href]) => href === active);
  if (page === "plan.html") document.body.append(el("footer", "small", "Записи надає Study Plan Service, доступ і обговорення надає Sharing & Social Service"));
  else if (item && page !== "status.html") document.body.append(el("footer", "small", `Дані цієї сторінки надає ${item[2]}`));
}

if ("private" in document.body.dataset && !getToken()) goLogin();
drawHeader();
