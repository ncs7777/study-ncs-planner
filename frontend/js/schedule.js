let monday = new Date();
monday.setHours(0, 0, 0, 0);
monday.setDate(monday.getDate() - (monday.getDay() + 6) % 7);

const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);

async function load() {
  const sunday = addDays(monday, 6);
  const items = await api(`/api/plans/schedule?from=${isoDate(monday)}&to=${isoDate(sunday)}&shared=${$("shared").checked}`);
  $("period").textContent = `${monday.toLocaleDateString("uk-UA", { day: "numeric", month: "long" })} – `
    + sunday.toLocaleDateString("uk-UA", { day: "numeric", month: "long", year: "numeric" });
  const today = isoDate(new Date());

  $("week").replaceChildren(...Array.from({ length: 7 }, (_, i) => {
    const day = addDays(monday, i);
    const column = el("section", "week-day" + (isoDate(day) === today ? " today" : ""));
    const name = day.toLocaleDateString("uk-UA", { weekday: "short" });
    const h = el("h3");
    h.append(el("span", "", name), el("b", "", String(day.getDate())));
    column.append(h);
    const list = items.filter((t) => t.starts_at.startsWith(isoDate(day)));
    column.append(...list.map(card));
    if (!list.length) column.append(el("p", "small free", "вільно"));
    return column;
  }));
}

function card(t) {
  const a = el("a", `slot ${t.kind}` + (t.is_done ? " done" : ""));
  a.href = `plan.html?id=${t.plan_id}`;
  a.append(
    el("span", "slot-time", showTime(t.starts_at) + (t.ends_at ? `–${showTime(t.ends_at)}` : "")),
    el("span", "slot-title", t.title),
    el("span", "slot-kind", KINDS[t.kind]),
    el("span", "slot-plan", t.plan_title + (t.access === "owner" ? "" : " (спільний)")),
  );
  return a;
}

const move = (days) => { monday = addDays(monday, days); run("message", load); };
$("prev").onclick = () => move(-7);
$("next").onclick = () => move(7);
$("today").onclick = () => {
  const now = new Date();
  monday = addDays(now, -((now.getDay() + 6) % 7));
  run("message", load);
};
$("shared").onchange = () => run("message", load);

function numberInput(name, value, min, max, label) {
  const i = el("input");
  Object.assign(i, { type: "number", name, value, min, max, required: true });
  i.setAttribute("aria-label", label);
  return i;
}

async function loadSettings() {
  const rows = await api("/api/plans/settings");
  $("settings").replaceChildren(...rows.map((s) => {
    const tr = el("tr");
    tr.dataset.kind = s.kind;
    const cells = [el("td"), el("td"), el("td")];
    cells[0].append(el("span", `kind ${s.kind}`, KINDS[s.kind]));
    cells[1].append(numberInput("duration", s.duration_min, 5, 480, `Тривалість: ${KINDS[s.kind]}`));
    cells[2].append(numberInput("break", s.break_min, 0, 120, `Перерва: ${KINDS[s.kind]}`));
    tr.append(...cells);
    return tr;
  }));
}

$("settings-form").onsubmit = async (e) => {
  e.preventDefault();
  const body = [...$("settings").rows].map((tr) => ({
    kind: tr.dataset.kind,
    duration_min: Number(tr.querySelector("[name=duration]").value),
    break_min: Number(tr.querySelector("[name=break]").value),
  }));
  if (await run("settings-message", () => apiJson("/api/plans/settings", "PUT", body))) {
    say("settings-message", "Збережено. Діє для нових занять, уже створені не змінюються.", "success");
  }
};

run("message", load);
run("settings-message", loadSettings);
