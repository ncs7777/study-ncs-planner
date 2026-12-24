async function loadShared() {
  const [shares, plans] = await Promise.all([
    api("/api/social/shared-with-me"),
    api("/api/plans/shared").catch(() => []),
  ]);
  $("shared").replaceChildren(...shares.map((s) => {
    const box = el("div", "shared-item");
    const full = plans.find((p) => p.id === s.plan_id);
    if (full) box.append(planCard({ ...full, access: s.level }));
    else box.append(el("p", "", `${s.plan_title} · ${s.owner_name} · ${ROLES[s.level]}`));
    const leave = el("button", "link-btn", "Відмовитися від доступу");
    leave.onclick = async () => {
      if (!confirm(`Прибрати план «${s.plan_title}» зі свого списку?`)) return;
      if (await run("shared-message", () => api(`/api/social/access/${s.id}`, { method: "DELETE" }))) await loadShared();
    };
    box.append(leave);
    return box;
  }));
  if (!shares.length) {
    $("shared").append(el("p", "empty", "Вам ще не відкрили жодного плану. Власник може зробити це на сторінці свого плану, вказавши ваш email."));
  }
}

async function loadLinks() {
  const links = await api("/api/social/links");
  $("links").replaceChildren(...links.map((link) => {
    const box = el("div", "link");
    const input = el("input");
    input.readOnly = true;
    input.value = new URL(link.url, location.href).href;
    input.setAttribute("aria-label", "Адреса посилання");
    input.onclick = () => input.select();

    const copy = el("button", "secondary", "Копіювати");
    copy.onclick = async () => {
      try {
        await navigator.clipboard.writeText(input.value);
        say("links-message", "Посилання скопійовано", "success");
      } catch {
        input.select();
        say("links-message", "Натисніть Ctrl+C, щоб скопіювати", "success");
      }
    };
    const open = el("a", "", "Відкрити");
    open.href = link.url;
    open.target = "_blank";
    const revoke = el("button", "link-btn", "Відкликати");
    revoke.onclick = async () => {
      if (!confirm("Відкликати посилання? Після цього за ним нічого не буде видно.")) return;
      if (await run("links-message", () => api(`/api/social/links/${link.id}`, { method: "DELETE" }))) await loadLinks();
    };
    const row = el("div", "link-row");
    row.append(input, copy);
    const meta = el("div", "link-meta");
    meta.append(el("span", "small", `Створено ${showMoment(link.created_at)} · коментарів: ${link.comments_count}`), open, revoke);
    box.append(row, meta);
    return box;
  }));
  if (!links.length) $("links").append(el("p", "small", "Активних посилань немає."));
}

$("create-link").onclick = () => run("links-message", async () => {
  await api("/api/social/links", { method: "POST" });
  await loadLinks();
});

run("shared-message", loadShared);
run("links-message", loadLinks);
