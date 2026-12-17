import { apiRequest, buildQuery, formatDate, formatMoney } from "./api.js";
import { requireAuth } from "./auth.js";
import { errorMessage, escapeHtml, mountChrome, showEmpty, showLoading } from "./common.js";
import { getLanguage, initLanguage, t } from "./language.js";

await initLanguage();
mountChrome({ committee: true });
if (!await requireAuth()) throw new Error("authentication required");
const fundsTarget = document.querySelector("#dashboard-funds");
const activityTarget = document.querySelector("#dashboard-activity");

async function load() {
  showLoading(fundsTarget, "loadingDashboard");
  showLoading(activityTarget, "loadingDashboard");
  try {
    const [patients, donations, distributions] = await Promise.all([
      apiRequest("/api/committee/patients?limit=100&offset=0", { authenticated: true }),
      apiRequest(`/api/committee/donations${buildQuery({ limit: 6, offset: 0, payment_status: "SUCCESS" })}`, { authenticated: true }),
      apiRequest("/api/committee/distributions?limit=6&offset=0", { authenticated: true }),
    ]);
    document.querySelector("#dashboard-metrics").innerHTML = `<article class="metric-card"><span>${t("registeredPatients")}</span><strong>${patients.total}</strong></article><article class="metric-card"><span>${t("confirmedDonationEntries")}</span><strong>${donations.total}</strong></article><article class="metric-card"><span>${t("distributionEntries")}</span><strong>${distributions.total}</strong></article>`;
    const visiblePatients = patients.items.slice(0, 6);
    const summaryResults = await Promise.allSettled(visiblePatients.map((patient) => apiRequest(`/api/committee/patients/${patient.id}/fund-summary`, { authenticated: true })));
    const funds = summaryResults.filter((result) => result.status === "fulfilled").map((result) => result.value);
    if (!funds.length) showEmpty(fundsTarget, "noPatientFunds");
    else fundsTarget.innerHTML = funds.map((fund) => `<article class="card fund-card"><h3>${escapeHtml(fund.patient_display_name)}</h3><dl><dt>${t("confirmedDonations")}</dt><dd>${formatMoney(fund.confirmed_donations_paise, getLanguage())}</dd><dt>${t("recordedDistributions")}</dt><dd>${formatMoney(fund.recorded_distributions_paise, getLanguage())}</dd><dt>${t("availableBalance")}</dt><dd>${formatMoney(fund.available_balance_paise, getLanguage())}</dd></dl></article>`).join("");

    const activity = [
      ...donations.items.map((item) => ({ kind: "donation", date: item.created_at, text: `${t("donor")}: ${item.donor_name} · ${item.patient_display_name} · ${formatMoney(item.amount_paise, getLanguage())}` })),
      ...distributions.items.map((item) => ({ kind: "distribution", date: item.created_at, text: `${t("recipient")}: ${item.recipient} · ${item.patient_display_name} · ${formatMoney(item.amount_paise, getLanguage())}` })),
      ...patients.items.slice(0, 4).map((item) => ({ kind: "patient", date: item.created_at, text: `${t("registeredPatients")}: ${item.display_name}` })),
    ].sort((a, b) => new Date(b.date) - new Date(a.date)).slice(0, 8);
    if (!activity.length) showEmpty(activityTarget);
    else activityTarget.innerHTML = activity.map((entry) => `<div class="activity-item"><p>${escapeHtml(entry.text)}</p><small>${formatDate(entry.date, getLanguage(), true)}</small></div>`).join("");
  } catch (error) {
    fundsTarget.innerHTML = `<p class="notice error">${errorMessage(error)}</p>`;
    activityTarget.innerHTML = `<p class="notice error">${errorMessage(error)}</p>`;
  }
}

document.addEventListener("vmh:languagechange", load);
await load();
