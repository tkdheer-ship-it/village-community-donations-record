import { apiRequest } from "./api.js";
import { t } from "./language.js";
import { notify } from "./common.js";

const TOKEN_KEY = "vmh_access_token";

export async function requireAuth() {
  const token = sessionStorage.getItem(TOKEN_KEY);
  if (!token) {
    location.replace("./committee-login.html");
    return null;
  }
  try {
    return await apiRequest("/api/auth/me", { authenticated: true });
  } catch {
    sessionStorage.removeItem(TOKEN_KEY);
    location.replace("./committee-login.html?expired=1");
    return null;
  }
}

export async function signIn(username, password) {
  const result = await apiRequest("/api/auth/login", { method: "POST", body: { username, password } });
  sessionStorage.setItem(TOKEN_KEY, result.access_token);
  return result.user;
}

export function signOut() {
  sessionStorage.removeItem(TOKEN_KEY);
  location.replace("./committee-login.html?loggedout=1");
}

export function setLoginMessageFromQuery() {
  const params = new URLSearchParams(location.search);
  if (params.has("expired")) notify(t("sessionExpired"), "error");
  else if (params.has("loggedout")) notify(t("loggedOut"), "success");
}
