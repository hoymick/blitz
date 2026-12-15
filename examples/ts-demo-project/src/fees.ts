export function shippingFee(weightKg: number, express = false): number {
  if (weightKg <= 0) throw new Error("weight must be positive");
  let fee = 5 + 2 * weightKg;
  if (weightKg > 20) fee += 15;
  if (express) fee = fee * 2;
  return Math.round(fee * 100) / 100;
}
