import test from "node:test";
import assert from "node:assert/strict";
import { beginDonation, currentDonationKey, finishDonation } from "../js/donation-idempotency.js";

function memoryStorage() {
  const values = new Map();
  return {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, String(value)),
    removeItem: (key) => values.delete(key),
  };
}

test("failed network attempt retains its idempotency key for retry", async () => {
  const storage = memoryStorage();
  const recordsByKey = new Map();
  let loseFirstResponse = true;
  const submitToServer = async (key) => {
    if (!recordsByKey.has(key)) recordsByKey.set(key, { id: recordsByKey.size + 1 });
    if (loseFirstResponse) { loseFirstResponse = false; throw new TypeError("offline after server commit"); }
    return recordsByKey.get(key);
  };
  const firstKey = beginDonation(storage);
  await assert.rejects(submitToServer(firstKey), TypeError);
  const retryKey = beginDonation(storage);
  assert.equal(retryKey, firstKey);
  const result = await submitToServer(retryKey);
  assert.equal(result.id, 1);
  assert.equal(recordsByKey.size, 1);
  assert.equal(currentDonationKey(storage), firstKey);
});

test("a completed donation clears its key so a deliberate new donation gets a fresh one", () => {
  const storage = memoryStorage();
  const firstKey = beginDonation(storage);
  finishDonation(storage);
  const nextKey = beginDonation(storage);
  assert.notEqual(nextKey, firstKey);
});
