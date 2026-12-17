const STORAGE_KEY = "vmh_pending_donation_key";

export function currentDonationKey(storage = sessionStorage) {
  return storage.getItem(STORAGE_KEY);
}

export function beginDonation(storage = sessionStorage) {
  const existing = currentDonationKey(storage);
  if (existing) return existing;
  const key = globalThis.crypto?.randomUUID?.() || [...globalThis.crypto.getRandomValues(new Uint8Array(16))]
    .map((value) => value.toString(16).padStart(2, "0")).join("");
  storage.setItem(STORAGE_KEY, key);
  return key;
}

export function finishDonation(storage = sessionStorage) {
  storage.removeItem(STORAGE_KEY);
}
