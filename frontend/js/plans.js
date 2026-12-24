async function load() {
  const [plans, p] = await Promise.all([api("/api/plans/"), api("/api/plans/progress")]);
  $("progress").replaceChildren(
    progressBar(p.percent, true),
    el("p", "", `Виконано ${p.done_tasks} з ${p.total_tasks} (${p.percent}%)`
      + (p.next_deadline ? ` · найближча важлива подія: ${showDate(p.next_deadline)}` : "")),
  );
  $("list").replaceChildren(...plans.map((plan) => planCard(plan)));
  if (!plans.length) $("list").append(el("p", "empty", "Планів ще немає. Створіть перший у формі вище, наприклад «Сесія зима 2026»."));
}

$("plan-form").onsubmit = (e) => {
  e.preventDefault();
  const f = Object.fromEntries(new FormData(e.target));
  run("message", async () => {
    const plan = await apiJson("/api/plans/", "POST", { title: f.title, description: f.description || null });
    location.href = `plan.html?id=${plan.id}`;
  });
};

run("message", load);
