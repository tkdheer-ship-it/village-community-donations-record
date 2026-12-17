import { apiRequest, buildQuery, formatDate } from "./api.js";
import { requireAuth } from "./auth.js";
import { errorMessage, escapeHtml, mountChrome, notify, renderPagination, showEmpty, showLoading } from "./common.js";
import { initLanguage, t } from "./language.js";

await initLanguage();
mountChrome({ committee: true });
if (!await requireAuth()) throw new Error("authentication required");
const table = document.querySelector("#committee-patients-table");
const pagination = document.querySelector("#committee-patient-pagination");
const limit = 20;
let offset = 0;
let search = "";
let pageData;

function render() {
  if (!pageData?.items.length) showEmpty(table, "emptyCommitteePatients");
  else table.innerHTML = `<div class="table-wrap"><table class="data-table"><thead><tr><th>${t("displayName")}</th><th>${t("status")}</th><th>${t("consent")}</th><th>${t("registered")}</th><th></th></tr></thead><tbody>${pageData.items.map((patient) => `<tr><td>${escapeHtml(patient.display_name)}</td><td><span class="badge">${patient.is_active ? t("active") : t("inactive")}</span></td><td>${patient.publication_consent ? t("yes") : t("no")}</td><td>${formatDate(patient.created_at)}</td><td><div class="table-actions"><button class="button button-outline edit-patient" data-id="${patient.id}" type="button">${t("edit")}</button><button class="button ${patient.is_active ? "button-danger" : "button-outline"} toggle-patient" data-id="${patient.id}" data-active="${patient.is_active}" type="button">${patient.is_active ? t("deactivate") : t("activate")}</button></div></td></tr>`).join("")}</tbody></table></div>`;
  renderPagination(pagination, { offset, limit, total: pageData?.total || 0, onPage: (nextOffset) => { offset = nextOffset; load(); } });
  table.querySelectorAll(".edit-patient").forEach((button) => button.addEventListener("click", () => openEditor(pageData.items.find((patient) => patient.id === Number(button.dataset.id)))));
  table.querySelectorAll(".toggle-patient").forEach((button) => button.addEventListener("click", () => toggleStatus(Number(button.dataset.id), button.dataset.active === "true")));
}

async function load() {
  showLoading(table, "loadingPatients");
  try { pageData = await apiRequest(`/api/committee/patients${buildQuery({ limit, offset, search })}`, { authenticated: true }); render(); }
  catch (error) { table.innerHTML = `<p class="notice error">${errorMessage(error)}</p>`; }
}

document.querySelector("#patient-create-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const error = document.querySelector("#create-error");
  error.textContent = "";
  try {
    await apiRequest("/api/committee/patients", { method: "POST", authenticated: true, body: {
      display_name: form.elements.display_name.value.trim(),
      internal_notes: form.elements.internal_notes.value.trim() || null,
      publication_consent: form.elements.publication_consent.checked,
    } });
    form.reset(); notify(t("patientSaved"), "success"); offset = 0; await load();
  } catch (problem) { error.textContent = errorMessage(problem); }
});

function openEditor(patient) {
  const form = document.querySelector("#patient-edit-form");
  form.elements.id.value = patient.id;
  form.elements.display_name.value = patient.display_name;
  form.elements.internal_notes.value = patient.internal_notes || "";
  form.elements.publication_consent.checked = patient.publication_consent;
  document.querySelector("#edit-error").textContent = "";
  document.querySelector("#patient-dialog").showModal();
}

document.querySelector("#patient-edit-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const error = document.querySelector("#edit-error");
  error.textContent = "";
  try {
    await apiRequest(`/api/committee/patients/${form.elements.id.value}`, { method: "PATCH", authenticated: true, body: {
      display_name: form.elements.display_name.value.trim(),
      internal_notes: form.elements.internal_notes.value.trim() || null,
      publication_consent: form.elements.publication_consent.checked,
    } });
    document.querySelector("#patient-dialog").close(); notify(t("patientUpdated"), "success"); await load();
  } catch (problem) { error.textContent = errorMessage(problem); }
});

async function toggleStatus(id, active) {
  if (!window.confirm(t(active ? "confirmDeactivate" : "confirmActivate"))) return;
  try {
    await apiRequest(`/api/committee/patients/${id}/status`, { method: "PATCH", authenticated: true, body: { is_active: !active } });
    notify(t("patientStatusUpdated"), "success"); await load();
  } catch (error) { notify(errorMessage(error), "error"); }
}

document.querySelector("#close-dialog").addEventListener("click", () => document.querySelector("#patient-dialog").close());
document.querySelector("#committee-patient-search").addEventListener("submit", (event) => { event.preventDefault(); search = document.querySelector("#committee-search").value.trim(); offset = 0; load(); });
document.addEventListener("vmh:languagechange", render);
await load();
