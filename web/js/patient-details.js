import { apiRequest, formatDate, formatMoney } from "./api.js";
import { errorMessage, escapeHtml, mountChrome, showLoading } from "./common.js";
import { getLanguage, initLanguage, t } from "./language.js";

await initLanguage();
mountChrome();
const target = document.querySelector("#patient-detail");
const patientId = Number(new URLSearchParams(location.search).get("id"));
let patientData = null;
let fundData = null;
let donationData = null;

function draw() {
  if (!patientData) return;
  target.innerHTML = `<header class="page-heading"><p class="eyebrow" data-i18n="publicOnly">${t("publicOnly")}</p><div class="detail-header"><div><h1>${escapeHtml(patientData.display_name)}</h1><p>${t("registered")}: ${formatDate(patientData.registered_at, getLanguage())}</p></div><div class="metric-card"><span>${t("confirmedDonationTotal")}</span><strong>${formatMoney(fundData.confirmed_donations_paise, getLanguage())}</strong></div></div></header><section class="section"><h2>${t("fundSummary")}</h2><p class="notice">${t("recordedBalanceDisclaimer")}</p><div class="metric-grid"><article class="metric-card"><span>${t("confirmedDonations")}</span><strong>${formatMoney(fundData.confirmed_donations_paise, getLanguage())}</strong></article><article class="metric-card"><span>${t("recordedDistributions")}</span><strong>${formatMoney(fundData.recorded_distributions_paise, getLanguage())}</strong></article><article class="metric-card"><span>${t("availableBalance")}</span><strong>${formatMoney(fundData.available_balance_paise, getLanguage())}</strong></article></div></section><section class="section"><h2>${t("donationHistory")}</h2>${donationData.items.length ? `<div class="table-wrap"><table class="data-table"><thead><tr><th>${t("donor")}</th><th>${t("amount")}</th><th>${t("method")}</th><th>${t("receipt")}</th><th>${t("date")}</th></tr></thead><tbody>${donationData.items.map((donation) => `<tr><td>${escapeHtml(donation.donor_name)}</td><td>${formatMoney(donation.amount_paise, getLanguage())}</td><td>${donation.payment_method === "CASH" ? t("paymentCash") : t("paymentOnline")}</td><td>${escapeHtml(donation.receipt_code)}</td><td>${formatDate(donation.created_at, getLanguage(), true)}</td></tr>`).join("")}</tbody></table></div>` : `<p class="empty-state">${t("emptyDonations")}</p>`}</section>`;
}

async function load() {
  if (!Number.isInteger(patientId) || patientId < 1) { target.innerHTML = `<p class="notice error">${t("error404")}</p>`; return; }
  showLoading(target);
  try {
    [patientData, fundData, donationData] = await Promise.all([
      apiRequest(`/api/public/patients/${patientId}`),
      apiRequest(`/api/public/patients/${patientId}/fund-summary`),
      apiRequest(`/api/public/patients/${patientId}/donations?limit=100&offset=0`),
    ]);
    draw();
  } catch (error) { target.innerHTML = `<p class="notice error">${errorMessage(error)}</p>`; }
}

document.addEventListener("vmh:languagechange", draw);
await load();
