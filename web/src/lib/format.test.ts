import { expect, test } from "vitest";
import { axisSteps, countProblems, inr, monthName, shortDate, shortInr } from "./format";

test("amounts use the Indian grouping", () => {
  expect(inr(12_345_600)).toBe("₹1,23,456.00");
  expect(inr(0)).toBe("₹0.00");
  expect(inr(null)).toBe("Not stated");
});

test("chart amounts are short", () => {
  expect([0, 95_000, 380_000, 12_500_000, 1_000_000_000].map(shortInr)).toEqual([
    "₹0",
    "₹950",
    "₹3.8K",
    "₹1.25L",
    "₹1Cr",
  ]);
});

test.each([
  [362_000, 400_000],
  [100, 100],
  [0, 25],
  [12_500_000, 15_000_000],
])("the axis for %i ends on a round step at %i", (highest, end) => {
  const steps = axisSteps(highest);
  expect(steps[0]).toBe(0);
  expect(steps.at(-1)).toBe(end);
});

test("dates are day first", () => {
  expect(shortDate("2026-12-24")).toBe("24/12/2026");
  expect(shortDate(null)).toBe("Not stated");
  expect(monthName("2026-08")).toBe("Aug 2026");
});

test("problem counts read naturally", () => {
  expect(countProblems(2, 1)).toBe("2 errors, 1 warning");
  expect(countProblems(0, 0)).toBe("No problems");
});
