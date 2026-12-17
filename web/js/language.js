let translations = {};
let currentLanguage = "en";

export function t(key, values = {}) {
  let value = translations[key] ?? key;
  for (const [name, replacement] of Object.entries(values)) {
    value = value.replaceAll(`{${name}}`, String(replacement));
  }
  return value;
}

export async function setLanguage(language) {
  const safeLanguage = language === "hi" ? "hi" : "en";
  const response = await fetch(`./languages/${safeLanguage}.json`);
  if (!response.ok) throw new Error(`Could not load ${safeLanguage} translations`);
  translations = await response.json();
  currentLanguage = safeLanguage;
  localStorage.setItem("vmh_language", safeLanguage);
  document.documentElement.lang = safeLanguage;
  document.body.dataset.language = safeLanguage;
  applyTranslations();
  document.dispatchEvent(new CustomEvent("vmh:languagechange", { detail: { language: safeLanguage } }));
}

export async function initLanguage() {
  await setLanguage(localStorage.getItem("vmh_language") || "en");
}

export function getLanguage() {
  return currentLanguage;
}

export function applyTranslations(root = document) {
  root.querySelectorAll("[data-i18n]").forEach((element) => {
    element.textContent = t(element.dataset.i18n);
  });
  root.querySelectorAll("[data-i18n-placeholder]").forEach((element) => {
    element.placeholder = t(element.dataset.i18nPlaceholder);
  });
  root.querySelectorAll("[data-i18n-title]").forEach((element) => {
    element.title = t(element.dataset.i18nTitle);
  });
  root.querySelectorAll("[data-i18n-aria-label]").forEach((element) => {
    element.setAttribute("aria-label", t(element.dataset.i18nAriaLabel));
  });
  root.querySelectorAll("title[data-i18n]").forEach((title) => {
    const pageTitle = t(title.dataset.i18n);
    title.textContent = title.dataset.i18n === "appName" ? pageTitle : `${pageTitle} | ${t("appName")}`;
  });
}
