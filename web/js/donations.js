import { apiRequest, buildQuery, formatDate, formatMoney } from "./api.js";
import { errorMessage, escapeHtml, mountChrome, renderPagination, showEmpty, showLoading } from "./common.js";
import { getLanguage, initLanguage, t } from "./language.js";

await initLanguage();
mountChrome();
const target = document.querySelector("#donations-table");
const pagination = document.querySelector("#donations-pagination");
const limit = 20;
let offset = 0;
let pageData = null;

function draw() {
  if (!pageData?.items.length) showEmpty(target, "emptyDonations");
  else target.innerHTML = `<div class="table-wrap"><table class="data-table"><thead><tr><th>${t("patient")}</th><th>${t("donor")}</th><th>${t("amount")}</th><th>${t("method")}</th><th>${t("receipt")}</th><th>${t("date")}</th></tr></thead><tbody>${pageData.items.map((donation) => `<tr><td><a href="./patient-details.html?id=${donation.patient_id}">${escapeHtml(donation.patient_display_name)}</a></td><td>${escapeHtml(donation.donor_name)}</td><td>${formatMoney(donation.amount_paise, getLanguage())}</td><td>${donation.payment_method === "CASH" ? t("paymentCash") : t("paymentOnline")}</td><td>${escapeHtml(donation.receipt_code)}</td><td>${formatDate(donation.created_at, getLanguage(), true)}</td></tr>`).join("")}</tbody></table></div>`;
  renderPagination(pagination, { offset, limit, total: pageData?.total || 0, onPage: (nextOffset) => { offset = nextOffset; load(); } });
}

async function load() {
  showLoading(target, "loadingDonations");
  try { pageData = await apiRequest(`/api/public/donations${buildQuery({ limit, offset })}`); draw(); }
  catch (error) { target.innerHTML = `<p class="notice error">${errorMessage(error)}</p>`; }
}

document.addEventListener("vmh:languagechange", draw);
await load();
