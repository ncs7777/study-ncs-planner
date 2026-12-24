const $ = (id) => document.getElementById(id);
const loginForm = $("login-form");
const registerForm = $("register-form");
const message = $("message");

function showMessage(text, type = "error") {
  message.textContent = text;
  message.className = `message ${type}`;
}

function switchTab(tab) {
  const isLogin = tab === "login";
  loginForm.classList.toggle("hidden", !isLogin);
  registerForm.classList.toggle("hidden", isLogin);
  $("tab-login").classList.toggle("active", isLogin);
  $("tab-register").classList.toggle("active", !isLogin);
  showMessage("");
}
$("tab-login").onclick = () => switchTab("login");
$("tab-register").onclick = () => switchTab("register");

async function login(email, password) {
  const body = new URLSearchParams({ username: email, password });
  const data = await api("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });
  saveToken(data.access_token);
}

loginForm.onsubmit = async (e) => {
  e.preventDefault();
  const f = new FormData(loginForm);
  try {
    await login(f.get("email"), f.get("password"));
    loginForm.reset();
    await showProfile();
  } catch (err) {
    showMessage(err.message);
  }
};

registerForm.onsubmit = async (e) => {
  e.preventDefault();
  const f = new FormData(registerForm);
  const user = { name: f.get("name"), email: f.get("email"), password: f.get("password") };
  try {
    await api("/api/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(user),
    });
    await login(user.email, user.password);
    registerForm.reset();
    await showProfile();
  } catch (err) {
    showMessage(err.message);
  }
};

async function showProfile() {
  try {
    const me = await api("/api/auth/me");
    $("p-name").textContent = me.name;
    $("p-email").textContent = me.email;
    $("p-created").textContent = new Date(me.created_at).toLocaleString("uk-UA");
    $("guest").classList.add("hidden");
    const next = new URLSearchParams(location.search).get("next");
    if (next && /^share\.html\?t=[\w-]+$/.test(next)) { location.href = next; return; }
    $("profile").classList.remove("hidden");
    loadPlans();
    loadAchievements();
    loadLinks();
  } catch (err) {
    clearToken();
    showGuest(err.status === 401 ? "Сесія завершилась, увійдіть знову" : err.message);
  }
}

function showGuest(text = "") {
  $("profile").classList.add("hidden");
  hidePlans();
  hideLinks();
  hideAchievements();
  $("guest").classList.remove("hidden");
  switchTab("login");
  if (text) showMessage(text);
}

$("logout").onclick = () => {
  clearToken();
  showGuest("Ви вийшли з акаунта", );
  message.className = "message success";
};

if (getToken()) showProfile(); else showGuest();
