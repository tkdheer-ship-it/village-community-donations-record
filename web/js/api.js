const API_BASE = (document.querySelector('meta[name="api-base-url"]')?.content || "http://127.0.0.1:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(status, payload) {
    super(typeof payload?.detail === "string" ? payload.detail : "Request failed");
    this.status = status;
    this.payload = payload;
  }
}

export function buildQuery(values = {}) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const query = params.toString();
  return query ? `?${query}` : "";
}

export async function apiRequest(path, { method = "GET", body, authenticated = false, signal, headers: extraHeaders = {} } = {}) {
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (authenticated) {
    const token = sessionStorage.getItem("vmh_access_token");
    if (token) headers.Authorization = `Bearer ${token}`;
  }
  Object.assign(headers, extraHeaders);
  const response = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  });
  const payload = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, payload);
  return payload;
}

export function formatMoney(paise, language = document.documentElement.lang || "en") {
  const locale = language === "hi" ? "hi-IN" : "en-IN";
  return new Intl.NumberFormat(locale, { style: "currency", currency: "INR", maximumFractionDigits: 2 })
    .format(Number(paise) / 100);
}

export function formatDate(value, language = document.documentElement.lang || "en", includeTime = false) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(language === "hi" ? "hi-IN" : "en-IN", {
    dateStyle: "medium",
    ...(includeTime ? { timeStyle: "short" } : {}),
  }).format(date);
}

export function rupeesToPaise(value) {
  const normalized = String(value ?? "").trim();
  const match = normalized.match(/^(\d+)(?:\.(\d{1,2}))?$/);
  if (!match) throw new Error("invalidAmount");
  const rupees = BigInt(match[1]);
  const paise = BigInt((match[2] || "").padEnd(2, "0") || "0");
  const amount = rupees * 100n + paise;
  if (amount <= 0n || amount > BigInt(Number.MAX_SAFE_INTEGER)) throw new Error("invalidAmount");
  return Number(amount);
}
