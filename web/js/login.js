import { apiRequest } from "./api.js";
import { signIn, setLoginMessageFromQuery } from "./auth.js";
import { errorMessage, mountChrome, notify } from "./common.js";
import { initLanguage, t } from "./language.js";

await initLanguage();
mountChrome();
setLoginMessageFromQuery();
if (sessionStorage.getItem("vmh_access_token")) {
  try { await apiRequest("/api/auth/me", { authenticated: true }); location.replace("./dashboard.html"); }
  catch { sessionStorage.removeItem("vmh_access_token"); }
}

document.querySelector("#login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const errorTarget = document.querySelector("#login-error");
  const submit = form.querySelector("button[type=submit]");
  errorTarget.textContent = "";
  submit.disabled = true;
  try {
    await signIn(form.elements.username.value.trim(), form.elements.password.value);
    location.replace("./dashboard.html");
  } catch (error) {
    errorTarget.textContent = errorMessage(error);
    submit.disabled = false;
  }
});
