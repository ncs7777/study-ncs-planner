async function load() {
  const me = await api("/api/auth/me");
  $("profile-form").elements.namedItem("name").value = me.name;
  $("profile-form").elements.namedItem("about").value = me.about || "";
  $("email").textContent = me.email;
  $("created").textContent = new Date(me.created_at).toLocaleDateString("uk-UA");
}

$("profile-form").onsubmit = (e) => {
  e.preventDefault();
  const f = e.target.elements;
  run("profile-message", async () => {
    const data = await apiJson("/api/auth/me", "PATCH", { name: f.namedItem("name").value, about: f.namedItem("about").value });
    saveToken(data.access_token);
    document.querySelector(".who .small").textContent = data.user.name;
    say("profile-message", "Збережено", "success");
  });
};

$("password-form").onsubmit = (e) => {
  e.preventDefault();
  const f = Object.fromEntries(new FormData(e.target));
  if (f.new_password !== f.repeat) return say("password-message", "Нові паролі не збігаються");
  run("password-message", async () => {
    await apiJson("/api/auth/me/password", "POST", { current_password: f.current_password, new_password: f.new_password });
    e.target.reset();
    say("password-message", "Пароль змінено", "success");
  });
};

$("delete-form").onsubmit = (e) => {
  e.preventDefault();
  if (!confirm("Видалити акаунт разом з усіма планами, доступами й коментарями? Відновити їх не вийде.")) return;
  run("delete-message", async () => {
    await apiJson("/api/auth/me/delete", "POST", { password: new FormData(e.target).get("password") });
    clearToken();
    location.href = "index.html";
  });
};

run("profile-message", load);
