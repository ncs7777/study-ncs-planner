function renderAchievements(container, data) {
  const make = (tag, className = "", text = "") => {
    const e = document.createElement(tag);
    if (className) e.className = className;
    if (text) e.textContent = text;
    return e;
  };

  const badges = make("div", "ach-badges");
  for (const b of data.badges) {
    const badge = make("div", "ach-badge" + (b.earned ? " earned" : ""));
    badge.title = b.earned ? `Отримано: ${b.description}` : `Ще не отримано: ${b.description}`;
    badge.append(make("div", "ach-icon", b.icon), make("div", "ach-title", b.title));
    badges.append(badge);
  }

  const summary = make("p", "small",
    `Виконано завдань: ${data.tasks_done} · виконано планів: ${data.plans_done}`);

  const feed = make("div", "ach-feed");
  for (const a of data.feed) {
    const item = make("div", "ach-item" + (a.kind === "plan_completed" ? " plan" : ""));
    const text = a.kind === "plan_completed"
      ? `🏆 План «${a.title}» виконано на 100%`
      : `✅ Виконано «${a.title}»` + (a.plan_title ? ` · план «${a.plan_title}»` : "");
    item.append(make("span", "", text),
                make("span", "small", new Date(a.occurred_at).toLocaleString("uk-UA")));
    feed.append(item);
  }
  if (!data.feed.length) feed.append(make("p", "small", "Поки порожньо. Виконайте завдання, і воно з'явиться тут."));

  container.replaceChildren(badges, summary, make("h3", "ach-feed-title", "Стрічка"), feed);
}
