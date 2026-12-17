import { apiRequest, buildQuery, formatDate, formatMoney } from "./api.js";
import { errorMessage, escapeHtml, mountChrome, showEmpty, showLoading } from "./common.js";
import { getLanguage, initLanguage, t } from "./language.js";

await initLanguage();
mountChrome();
const patientsTarget = document.querySelector("#home-patients");
const fundsTarget = document.querySelector("#home-funds");
const donationsTarget = document.querySelector("#home-donations");
let patients = [];
let donations = [];

function draw() {
  if (!patients.length) showEmpty(patientsTarget, "emptyPatients");
  else patientsTarget.innerHTML = patients.slice(0, 3).map((patient) => `<article class="card patient-card"><h3>${escapeHtml(patient.display_name)}</h3><p>${t("confirmedDonationTotal")}: <strong>${formatMoney(patient.total_donations_paise, getLanguage())}</strong></p><div class="card-footer"><a href="./patient-details.html?id=${patient.id}">${t("details")}</a></div></article>`).join("");
  if (!donations.length) showEmpty(donationsTarget, "emptyDonations");
  else donationsTarget.innerHTML = `<table class="data-table"><thead><tr><th>${t("patient")}</th><th>${t("donor")}</th><th>${t("amount")}</th><th>${t("method")}</th><th>${t("date")}</th></tr></thead><tbody>${donations.slice(0, 5).map((item) => `<tr><td><a href="./patient-details.html?id=${item.patient_id}">${escapeHtml(item.patient_display_name)}</a></td><td>${escapeHtml(item.donor_name)}</td><td>${formatMoney(item.amount_paise, getLanguage())}</td><td>${item.payment_method === "CASH" ? t("paymentCash") : t("paymentOnline")}</td><td>${formatDate(item.created_at, getLanguage())}</td></tr>`).join("")}</tbody></table>`;
}

async function load() {
  showLoading(patientsTarget, "loadingPatients");
  showLoading(donationsTarget, "loadingDonations");
  showLoading(fundsTarget);
  try {
    const [patientPage, donationPage] = await Promise.all([
      apiRequest(`/api/public/patients${buildQuery({ limit: 6, offset: 0 })}`),
      apiRequest(`/api/public/donations${buildQuery({ limit: 6, offset: 0 })}`),
    ]);
    patients = patientPage.items;
    donations = donationPage.items;
    document.querySelector("#home-counts").innerHTML = `<article class="metric-card"><span>${t("publicPatientCount")}</span><strong>${patientPage.total}</strong></article><article class="metric-card"><span>${t("confirmedRecords")}</span><strong>${donationPage.total}</strong></article>`;
    const summaries = await Promise.allSettled(patients.slice(0, 6).map((patient) => apiRequest(`/api/public/patients/${patient.id}/fund-summary`)));
    const available = summaries.filter((result) => result.status === "fulfilled").map((result) => result.value);
    if (!available.length) showEmpty(fundsTarget, "noPatientFunds");
    else fundsTarget.innerHTML = available.map((fund) => `<article class="card fund-card"><h3><a href="./patient-details.html?id=${fund.patient_id}">${escapeHtml(fund.patient_display_name)}</a></h3><dl><dt>${t("confirmedDonations")}</dt><dd>${formatMoney(fund.confirmed_donations_paise, getLanguage())}</dd><dt>${t("recordedDistributions")}</dt><dd>${formatMoney(fund.recorded_distributions_paise, getLanguage())}</dd><dt>${t("availableBalance")}</dt><dd>${formatMoney(fund.available_balance_paise, getLanguage())}</dd></dl></article>`).join("");
    draw();
  } catch (error) {
    for (const target of [patientsTarget, donationsTarget, fundsTarget]) target.innerHTML = `<p class="notice error">${errorMessage(error)}</p>`;
  }
}

document.addEventListener("vmh:languagechange", () => { draw(); if (patients.length) load(); });
document.querySelector("#home-counts").innerHTML = `<article class="metric-card"><span>${t("publicPatientCount")}</span><strong>—</strong></article><article class="metric-card"><span>${t("confirmedRecords")}</span><strong>—</strong></article>`;
await load();
