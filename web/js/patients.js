import { apiRequest, buildQuery, formatMoney } from "./api.js";
import { errorMessage, escapeHtml, mountChrome, renderPagination, showEmpty, showLoading } from "./common.js";
import { getLanguage, initLanguage, t } from "./language.js";

await initLanguage();
mountChrome();
const target = document.querySelector("#patients-grid");
const searchForm = document.querySelector("#patient-search");
const pagination = document.querySelector("#patient-pagination");
const limit = 12;
let offset = 0;
let search = "";
let lastPage = null;

function draw() {
  if (!lastPage?.items.length) showEmpty(target, "emptyPatients");
  else target.innerHTML = lastPage.items.map((patient) => `<article class="card patient-card"><h3>${escapeHtml(patient.display_name)}</h3><p>${t("confirmedDonationTotal")}: <strong>${formatMoney(patient.total_donations_paise, getLanguage())}</strong></p><div class="card-footer"><a href="./patient-details.html?id=${patient.id}">${t("details")}</a></div></article>`).join("");
  renderPagination(pagination, { offset, limit, total: lastPage?.total || 0, onPage: (nextOffset) => { offset = nextOffset; load(); } });
}

async function load() {
  showLoading(target, "loadingPatients");
  try {
    lastPage = await apiRequest(`/api/public/patients${buildQuery({ limit, offset, search })}`);
    draw();
  } catch (error) {
    target.innerHTML = `<p class="notice error">${errorMessage(error)}</p>`;
  }
}

searchForm.addEventListener("submit", (event) => { event.preventDefault(); search = document.querySelector("#search-name").value.trim(); offset = 0; load(); });
document.querySelector("#clear-search").addEventListener("click", () => { search = ""; document.querySelector("#search-name").value = ""; offset = 0; load(); });
document.addEventListener("vmh:languagechange", draw);
await load();
