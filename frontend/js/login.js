const loginForm = $("login-form");
const registerForm = $("register-form");

function goNext() {
  const next = new URLSearchParams(location.search).get("next") || "";
  location.href = /^(plans|plan|schedule|shared|achievements|profile|share)\.html(\?(id|t)=[\w-]+)?$/.test(next) ? next : "plans.html";
}
if (getToken()) goNext();

function switchTab(isLogin) {
  loginForm.classList.toggle("hidden", !isLogin);
  registerForm.classList.toggle("hidden", isLogin);
  $("tab-login").classList.toggle("active", isLogin);
  $("tab-register").classList.toggle("active", !isLogin);
  say("message");
}
$("tab-login").onclick = () => switchTab(true);
$("tab-register").onclick = () => switchTab(false);

async function login(email, password) {
  const body = new URLSearchParams({ username: email, password });
  const data = await api("/api/auth/login", {
    method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" }, body,
  });
  saveToken(data.access_token);
  goNext();
}

loginForm.onsubmit = async (e) => {
  e.preventDefault();
  const f = Object.fromEntries(new FormData(loginForm));
  try { await login(f.email, f.password); } catch (err) { say("message", err.message); }
};

registerForm.onsubmit = async (e) => {
  e.preventDefault();
  const f = Object.fromEntries(new FormData(registerForm));
  try {
    await apiJson("/api/auth/register", "POST", f);
    await login(f.email, f.password);
  } catch (err) { say("message", err.message); }
};
