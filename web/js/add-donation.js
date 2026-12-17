import { apiRequest, buildQuery, formatDate, formatMoney, rupeesToPaise } from "./api.js";
import { requireAuth } from "./auth.js";
import { errorMessage, escapeHtml, mountChrome, notify, showEmpty, showLoading } from "./common.js";
import { initLanguage, t } from "./language.js";
import { beginDonation, currentDonationKey, finishDonation } from "./donation-idempotency.js";

await initLanguage();
mountChrome({ committee: true });
if (!await requireAuth()) throw new Error("authentication required");
const patientSelect = document.querySelector("#donation-patient");
const methodSelect = document.querySelector("#payment-method");
const historyTarget = document.querySelector("#committee-donations-table");
let patients = [];
let pendingDonation = null;
let submitting = false;
let uncertainRequest = null;
const form = document.querySelector("#donation-form");
const submitButton = document.querySelector("#donation-submit");

function lockForm(locked) {
  for (const control of form.elements) control.disabled = locked;
  submitButton.disabled = locked;
}

function renderRecovery(messageKey, allowRetry = false, allowNew = false) {
  const panel = document.querySelector("#donation-recovery");
  panel.hidden = false;
  panel.replaceChildren();
  const message = document.createElement("p");
  message.textContent = t(messageKey);
  const check = document.createElement("button");
  check.type = "button"; check.className = "button button-outline";
  check.textContent = t("checkExistingDonation"); check.addEventListener("click", checkExistingDonation);
  panel.append(message, check);
  if (allowRetry && uncertainRequest) {
    const retry = document.createElement("button"); retry.type = "button"; retry.className = "button button-outline";
    retry.textContent = t("retrySameDonation"); retry.addEventListener("click", () => sendDonation(uncertainRequest)); panel.append(retry);
  }
  if (allowNew) {
    const fresh = document.createElement("button"); fresh.type = "button"; fresh.className = "button button-outline";
    fresh.textContent = t("startNewDonation"); fresh.addEventListener("click", () => {
      finishDonation(); uncertainRequest = null; lockForm(false); panel.hidden = true;
      setPaymentHelp();
      document.querySelector("#donation-submit-status").textContent = "";
    }); panel.append(fresh);
  }
}

async function checkExistingDonation() {
  const key = currentDonationKey();
  if (!key) return;
  try {
    const result = await apiRequest(`/api/committee/donations/by-idempotency-key/${encodeURIComponent(key)}`, { authenticated: true });
    pendingDonation = result; finishDonation(); uncertainRequest = null; lockForm(false);
    document.querySelector("#donation-recovery").hidden = true; renderPending(); await loadHistory();
  } catch (error) {
    if (error?.status === 404) renderRecovery("noExistingDonation", false, true);
    else renderRecovery(errorMessage(error), false, false);
  }
}

async function sendDonation(request) {
  if (submitting) return;
  submitting = true; lockForm(true);
  document.querySelector("#donation-error").textContent = "";
  document.querySelector("#donation-submit-status").textContent = t("submittingDonation");
  try {
    pendingDonation = await apiRequest(request.path, {
      method: "POST", authenticated: true, body: request.body,
      headers: { "Idempotency-Key": request.key },
    });
    finishDonation(); uncertainRequest = null; lockForm(false);
    setPaymentHelp();
    document.querySelector("#donation-recovery").hidden = true;
    document.querySelector("#donation-submit-status").textContent = "";
    renderPending(); notify(t("donationCreated"), "success"); await loadHistory();
  } catch (error) {
    document.querySelector("#donation-error").textContent = error instanceof TypeError
      ? t("requestResultUnknown")
      : errorMessage(error);
    document.querySelector("#donation-submit-status").textContent = "";
    lockForm(true);
    if (uncertainRequest) {
      submitButton.textContent = t("retrySameDonation");
      submitButton.disabled = false;
    }
    renderRecovery(error?.status === 409 ? "duplicateDonation" : "requestResultUnknown", true, false);
  } finally { submitting = false; }
}

function renderPatients() {
  const selected = patientSelect.value;
  patientSelect.innerHTML = `<option value="">${t("selectPatient")}</option>${patients.filter((patient) => patient.is_active).map((patient) => `<option value="${patient.id}">${escapeHtml(patient.display_name)}</option>`).join("")}`;
  if (patients.some((patient) => patient.is_active && String(patient.id) === selected)) patientSelect.value = selected;
}

function setPaymentHelp() {
  const cash = methodSelect.value === "CASH";
  document.querySelector("#donation-help").textContent = t(cash ? "cashHelp" : "onlineDemoHelp");
  document.querySelector("#donation-submit").textContent = t(cash ? "startCash" : "startOnline");
}

function renderPending() {
  const target = document.querySelector("#donation-pending");
  if (!pendingDonation) { target.hidden = true; return; }
  target.hidden = false;
  const result = pendingDonation;
  const pending = result.payment_status === "PENDING";
  const statusKey = result.payment_method === "CASH"
    ? (pending ? "cashAwaitingConfirmation" : "cashConfirmedStatus")
    : (pending ? "onlineAwaitingResult" : result.payment_status === "SUCCESS" ? "onlineSimulationSuccess" : "onlineSimulationFailed");
  const action = pending ? `<button id="complete-donation" class="button" type="button">${result.payment_method === "CASH" ? t("confirmCash") : t("completeSimulation")}</button>` : "";
  target.innerHTML = `<article class="card"><h2>${t("paymentResult")}</h2><p><strong>${escapeHtml(result.patient_display_name)}</strong> · ${formatMoney(result.amount_paise)}</p><p>${t("receipt")}: <strong>${escapeHtml(result.receipt_code)}</strong></p><p>${t("status")}: <span class="badge ${result.payment_status === "SUCCESS" ? "badge-success" : result.payment_status === "FAILED" ? "badge-failed" : "badge-pending"}">${t(statusKey)}</span></p>${result.transaction_ref ? `<p>${t("transactionReference")}: ${escapeHtml(result.transaction_ref)}</p><p class="notice warning">${t("simulationNotice")}</p>` : ""}${action}</article>`;
  target.querySelector("#complete-donation")?.addEventListener("click", completePending);
}

async function completePending() {
  if (!pendingDonation) return;
  if (pendingDonation.payment_method === "CASH" && !window.confirm(t("confirmCashPrompt"))) return;
  const id = pendingDonation.id;
  const path = pendingDonation.payment_method === "CASH"
    ? `/api/committee/donations/${id}/confirm-cash`
    : `/api/committee/donations/online-demo/${id}/complete`;
  try {
    pendingDonation = await apiRequest(path, { method: "POST", authenticated: true });
    renderPending();
    notify(t(pendingDonation.payment_method === "CASH" ? "cashConfirmed" : "paymentResult"), pendingDonation.payment_status === "SUCCESS" ? "success" : "info");
    await loadHistory();
  } catch (error) { notify(errorMessage(error), "error"); }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (submitting) return;
  if (currentDonationKey()) {
    if (uncertainRequest) await sendDonation(uncertainRequest);
    return;
  }
  const errorTarget = document.querySelector("#donation-error");
  errorTarget.textContent = "";
  try {
    const amountPaise = rupeesToPaise(document.querySelector("#donation-amount").value);
    const patientId = Number(patientSelect.value);
    if (!patientId) throw new Error("invalidAmount");
    const donorName = document.querySelector("#donor-name").value.trim();
    const isCash = methodSelect.value === "CASH";
    if (isCash && !window.confirm(t("confirmCashRecord"))) return;
    const body = isCash
        ? { patient_id: patientId, donor_name: donorName, amount_paise: amountPaise, payment_method: "CASH" }
        : { patient_id: patientId, donor_name: donorName, amount_paise: amountPaise };
    const request = { key: beginDonation(), body, path: isCash ? "/api/committee/donations" : "/api/committee/donations/online-demo" };
    uncertainRequest = request;
    await sendDonation(request);
  } catch (error) { errorTarget.textContent = errorMessage(error); }
});

async function loadHistory() {
  showLoading(historyTarget);
  try {
    const page = await apiRequest(`/api/committee/donations${buildQuery({ limit: 20, offset: 0 })}`, { authenticated: true });
    if (!page.items.length) { showEmpty(historyTarget); return; }
    historyTarget.innerHTML = `<div class="table-wrap"><table class="data-table"><thead><tr><th>${t("patient")}</th><th>${t("donor")}</th><th>${t("amount")}</th><th>${t("method")}</th><th>${t("status")}</th><th>${t("receipt")}</th><th>${t("date")}</th></tr></thead><tbody>${page.items.map((donation) => { const label = donation.payment_method === "CASH" ? (donation.payment_status === "SUCCESS" ? "cashConfirmedStatus" : "cashAwaitingConfirmation") : (donation.payment_status === "PENDING" ? "onlineAwaitingResult" : donation.payment_status === "SUCCESS" ? "onlineSimulationSuccess" : "onlineSimulationFailed"); return `<tr><td>${escapeHtml(donation.patient_display_name)}</td><td>${escapeHtml(donation.donor_name)}</td><td>${formatMoney(donation.amount_paise)}</td><td>${donation.payment_method === "CASH" ? t("paymentCash") : t("paymentOnline")}</td><td>${t(label)}</td><td>${escapeHtml(donation.receipt_code)}</td><td>${formatDate(donation.created_at, undefined, true)}</td></tr>`; }).join("")}</tbody></table></div>`;
  } catch (error) { historyTarget.innerHTML = `<p class="notice error">${errorMessage(error)}</p>`; }
}

async function initialize() {
  try {
    const page = await apiRequest("/api/committee/patients?limit=100&offset=0", { authenticated: true });
    patients = page.items;
    renderPatients();
  } catch (error) { document.querySelector("#donation-error").textContent = errorMessage(error); }
  await loadHistory();
  setPaymentHelp();
  if (currentDonationKey()) {
    lockForm(true); submitButton.disabled = true;
    renderRecovery("requestResultUnknown");
  }
}

methodSelect.addEventListener("change", setPaymentHelp);
document.addEventListener("vmh:languagechange", () => { renderPatients(); renderPending(); setPaymentHelp(); loadHistory(); });
await initialize();
