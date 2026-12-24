function planCard(plan) {
  const card = el("a", "plan-card");
  card.href = `plan.html?id=${plan.id}`;
  const head = el("div", "plan-head");
  head.append(el("h3", "", plan.title));
  if (plan.access !== "owner") head.append(el("span", `role ${plan.access}`, ROLES[plan.access]));
  card.append(head);
  if (plan.access !== "owner") card.append(el("p", "small", `Власник: ${plan.owner_name}`));
  if (plan.description) card.append(el("p", "small", plan.description));
  card.append(progressBar(plan.percent), el("p", "small", `Виконано ${plan.done} з ${plan.total} (${plan.percent}%)`));
  const next = plan.tasks.find((t) => !t.is_done && !isOverdue(t));
  if (next) card.append(el("p", "small", `Далі: ${next.title}, ${showMoment(next.starts_at)}`));
  return card;
}
