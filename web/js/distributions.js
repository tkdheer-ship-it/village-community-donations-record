import { apiRequest, buildQuery, formatDate, formatMoney, rupeesToPaise } from "./api.js";
import { requireAuth } from "./auth.js";
import { errorMessage, escapeHtml, mountChrome, notify, showEmpty, showLoading } from "./common.js";
import { getLanguage, initLanguage, t } from "./language.js";

await initLanguage();
mountChrome({ committee: true });
if (!await requireAuth()) throw new Error("authentication required");
const patientSelect = document.querySelector("#distribution-patient");
const summaryTarget = document.querySelector("#balance-summary");
const historyTarget = document.querySelector("#distribution-history");
let patients = [];
let summary = null;

function renderPatients() {
  const selected = patientSelect.value;
  patientSelect.innerHTML = `<option value="">${t("selectPatient")}</option>${patients.filter((patient) => patient.is_active).map((patient) => `<option value="${patient.id}">${escapeHtml(patient.display_name)}</option>`).join("")}`;
  if (patients.some((patient) => patient.is_active && String(patient.id) === selected)) patientSelect.value = selected;
}

async function loadBalanceAndHistory() {
  const patientId = Number(patientSelect.value);
  if (!patientId) {
    summary = null;
    summaryTarget.textContent = t("noPatientFunds");
    showEmpty(historyTarget, "emptyDistributions");
    return;
  }
  summaryTarget.textContent = t("loading");
  showLoading(historyTarget);
  try {
    const [fund, distributions] = await Promise.all([
      apiRequest(`/api/committee/patients/${patientId}/fund-summary`, { authenticated: true }),
      apiRequest(`/api/committee/distributions${buildQuery({ patient_id: patientId, limit: 20, offset: 0 })}`, { authenticated: true }),
    ]);
    summary = fund;
    summaryTarget.innerHTML = `<strong>${t("currentBalance")}: ${formatMoney(fund.available_balance_paise, getLanguage())}</strong><p>${t("confirmedDonations")}: ${formatMoney(fund.confirmed_donations_paise, getLanguage())} · ${t("recordedDistributions")}: ${formatMoney(fund.recorded_distributions_paise, getLanguage())}</p><small>${t("recordedBalanceDisclaimer")}</small>`;
    if (!distributions.items.length) { showEmpty(historyTarget, "emptyDistributions"); return; }
    historyTarget.innerHTML = `<div class="table-wrap"><table class="data-table"><thead><tr><th>${t("recipient")}</th><th>${t("amount")}</th><th>${t("note")}</th><th>${t("date")}</th></tr></thead><tbody>${distributions.items.map((entry) => `<tr><td>${escapeHtml(entry.recipient)}</td><td>${formatMoney(entry.amount_paise, getLanguage())}</td><td>${escapeHtml(entry.note || "—")}</td><td>${formatDate(entry.created_at, getLanguage(), true)}</td></tr>`).join("")}</tbody></table></div>`;
  } catch (error) {
    summary = null;
    summaryTarget.textContent = errorMessage(error);
    historyTarget.replaceChildren();
  }
}

patientSelect.addEventListener("change", loadBalanceAndHistory);
document.querySelector("#distribution-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const errorTarget = document.querySelector("#distribution-error");
  errorTarget.textContent = "";
  try {
    if (!summary) { errorTarget.textContent = t("noPatientFunds"); return; }
    const amountPaise = rupeesToPaise(document.querySelector("#distribution-amount").value);
    if (amountPaise > summary.available_balance_paise) { errorTarget.textContent = t("limitAmount"); return; }
    const recipient = document.querySelector("#recipient").value.trim();
    if (!window.confirm(t("confirmDistribution", { amount: formatMoney(amountPaise, getLanguage()), recipient }))) return;
    await apiRequest("/api/committee/distributions", { method: "POST", authenticated: true, body: {
      patient_id: Number(patientSelect.value),
      amount_paise: amountPaise,
      recipient,
      note: document.querySelector("#distribution-note").value.trim() || null,
    } });
    document.querySelector("#distribution-amount").value = "";
    document.querySelector("#recipient").value = "";
    document.querySelector("#distribution-note").value = "";
    notify(t("distributionSaved"), "success");
    await loadBalanceAndHistory();
  } catch (error) { errorTarget.textContent = errorMessage(error); }
});

async function initialize() {
  try {
    const page = await apiRequest("/api/committee/patients?limit=100&offset=0", { authenticated: true });
    patients = page.items;
    renderPatients();
    if (patients.some((patient) => patient.is_active)) {
      patientSelect.value = String(patients.find((patient) => patient.is_active).id);
      await loadBalanceAndHistory();
    } else await loadBalanceAndHistory();
  } catch (error) { summaryTarget.textContent = errorMessage(error); }
}

document.addEventListener("vmh:languagechange", () => { renderPatients(); loadBalanceAndHistory(); });
await initialize();
