import { test } from "node:test";
import assert from "node:assert/strict";
import { money, pct, cn } from "../lib/utils.ts";
import { sizeLongPosition } from "../lib/position-sizing.ts";

test("INR uses Indian grouping and preserves minor units", () => {
  assert.equal(money("100005.15"), "₹1,00,005.15");
  assert.equal(money(1002.5, "USD"), "$1,002.50");
});
test("change labels retain sign", () => {
  assert.equal(pct(2.531), "+2.53%");
  assert.equal(pct(-3.25), "-3.25%");
  assert.equal(pct(0), "0.00%");
});
test("Shadcn class composition respects overrides", () => {
  assert.equal(cn("px-2 py-4", { "font-bold": true }, "px-5"), "py-4 font-bold px-5");
});
test("position size respects the risk budget, capital and whole units", () => {
  assert.deepEqual(sizeLongPosition(100000, 1, 500, 480), { quantity: 50, exposure: 25000, riskAmount: 1000 });
  assert.deepEqual(sizeLongPosition(100000, 1, 30000, 29999), { quantity: 3, exposure: 90000, riskAmount: 3 });
});
test("position size rejects invalid inputs and inverted stops", () => {
  assert.equal(sizeLongPosition(5000, 1, 20, 25), null);
  assert.equal(sizeLongPosition(5000, 1, 20, 20), null);
  assert.equal(sizeLongPosition(5000, 101, 20, 19), null);
  assert.equal(sizeLongPosition(Infinity, 1, 20, 19), null);
});
