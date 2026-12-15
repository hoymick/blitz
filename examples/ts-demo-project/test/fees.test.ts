import { test, expect } from "vitest";
import { shippingFee } from "../src/fees";

test("basic", () => {
  expect(shippingFee(3)).toBe(11);
});
