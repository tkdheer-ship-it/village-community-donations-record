import { ApiError } from "./api.js";
import { applyTranslations, getLanguage, setLanguage, t } from "./language.js";

export function mountChrome({ committee = false } = {}) {
  const header = document.querySelector("#site-header");
  if (header) {
    header.innerHTML = `<a class="skip-link" href="#main-content">${t("skipToContent")}</a>
      <div class="topbar"><a class="brand" href="./index.html"><span class="brand-mark" aria-hidden="true">+</span><span><strong data-i18n="appName"></strong><small data-i18n="tagline"></small></span></a>
      <button class="menu-toggle" type="button" aria-expanded="false" aria-controls="primary-nav" data-i18n="menu">Menu</button>
      <nav id="primary-nav" data-i18n-aria-label="primaryNavigation" aria-label="Primary"><div class="nav-links">${committee ? `
        <a href="./dashboard.html" data-i18n="navDashboard"></a><a href="./manage-patients.html" data-i18n="navManagePatients"></a><a href="./add-donation.html" data-i18n="navAddDonation"></a><a href="./distributions.html" data-i18n="navDistributions"></a><a href="./index.html" data-i18n="navPublicSite"></a>` : `
        <a href="./index.html" data-i18n="navHome"></a><a href="./patients.html" data-i18n="navPatients"></a><a href="./donations.html" data-i18n="navDonations"></a><a href="./committee-login.html" data-i18n="navCommitteeLogin"></a>`}</div>
        <div class="nav-tools"><label class="sr-only" for="language-select" data-i18n="language"></label><select id="language-select" data-i18n-aria-label="language" aria-label="Language"><option value="en">English</option><option value="hi">हिंदी</option></select>${committee ? `<button class="button button-quiet logout-button" id="logout-button" type="button" data-i18n="navLogout"></button>` : ""}</div>
      </nav></div>`;
    const menu = header.querySelector(".menu-toggle");
    menu?.addEventListener("click", () => {
      const open = menu.getAttribute("aria-expanded") !== "true";
      menu.setAttribute("aria-expanded", String(open));
      header.querySelector("nav").classList.toggle("nav-open", open);
    });
    header.querySelector("#language-select").value = getLanguage();
    header.querySelector("#language-select").addEventListener("change", (event) => setLanguage(event.target.value));
    header.querySelector("#logout-button")?.addEventListener("click", () => {
      sessionStorage.removeItem("vmh_access_token");
      location.replace("./committee-login.html?loggedout=1");
    });
  }
  const footer = document.querySelector("#site-footer");
  if (footer) footer.innerHTML = `<div class="footer-inner"><span data-i18n="footerProject"></span><span data-i18n="footerPrivacy"></span></div>`;
  applyTranslations();
}

export function notify(message, kind = "info") {
  let region = document.querySelector("#toast-region");
  if (!region) {
    region = document.createElement("div");
    region.id = "toast-region";
    region.className = "toast-region";
    region.setAttribute("aria-live", "polite");
    document.body.append(region);
  }
  const toast = document.createElement("div");
  toast.className = `toast toast-${kind}`;
  toast.textContent = message;
  region.append(toast);
  window.setTimeout(() => toast.remove(), 5000);
}

export function errorMessage(error) {
  if (error instanceof ApiError) {
    if (error.status === 401) return t("error401");
    if (error.status === 403) return t("error403");
    if (error.status === 404) return t("error404");
    if (error.status === 409) {
      const amount = error.payload?.detail?.available_balance_paise;
      if (amount !== undefined) return t("errorBalance", { amount: amount.toLocaleString(getLanguage() === "hi" ? "hi-IN" : "en-IN") });
      return typeof error.payload?.detail === "string" ? error.payload.detail : t("error409");
    }
    if (error.status === 422) return t("error422");
    return t("errorGeneric");
  }
  if (error instanceof TypeError) return t("networkError");
  if (error?.message === "invalidAmount") return t("invalidAmount");
  return t("errorGeneric");
}

export function showLoading(target, messageKey = "loading") {
  target.innerHTML = `<div class="loading-state" role="status"><span class="spinner" aria-hidden="true"></span><span>${t(messageKey)}</span></div>`;
}

export function showEmpty(target, messageKey = "emptyState") {
  target.innerHTML = `<p class="empty-state">${t(messageKey)}</p>`;
}

export function renderPagination(target, { offset, limit, total, onPage }) {
  target.replaceChildren();
  if (total <= limit) return;
  const previous = document.createElement("button");
  previous.className = "button button-outline";
  previous.type = "button";
  previous.textContent = t("previous");
  previous.disabled = offset <= 0;
  previous.addEventListener("click", () => onPage(Math.max(0, offset - limit)));
  const next = document.createElement("button");
  next.className = "button button-outline";
  next.type = "button";
  next.textContent = t("next");
  next.disabled = offset + limit >= total;
  next.addEventListener("click", () => onPage(offset + limit));
  const page = document.createElement("span");
  page.className = "pagination-count";
  page.textContent = t("pageOf", { page: Math.floor(offset / limit) + 1, pages: Math.max(1, Math.ceil(total / limit)) });
  target.append(previous, page, next);
}

export function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;",
  })[character]);
}
