import { expect, test } from "vitest";
import { invoice } from "../test-data";
import { EMPTY_ITEM, fieldLabel, parse, readForm, toForm, toText } from "./invoiceForm";

const fields = invoice.fields!;

test("the form gives back exactly what it was given", () => {
  expect(readForm(toForm(fields))).toEqual({ fields, errors: {} });
});

test.each([
  ["1.15", 115],
  ["1,23,456.7", 12_345_670],
  ["₹ 1800", 180_000],
  ["-0.40", -40],
  [".5", 50],
  ["0", 0],
])("the amount %s is exactly %i paise", (text, paise) => {
  expect(parse("money", text)).toEqual({ value: paise });
});

test.each([
  ["money", "abc"],
  ["money", "1.234"],
  ["money", "-"],
  ["money", "."],
  ["rate", "101"],
  ["quantity", "-2"],
  ["date", "31/02/2026"],
  ["date", "2026-12-24"],
] as const)("%s does not accept %s", (kind, text) => {
  expect(parse(kind, text)).toHaveProperty("error");
});

test("an empty box means not stated, and is not zero", () => {
  expect(parse("money", "  ")).toEqual({ value: null });
  expect(toText("money", null)).toBe("");
  expect(toText("money", 0)).toBe("0.00");
});

test("dates and GSTINs are tidied", () => {
  expect(parse("date", "3/10/2026")).toEqual({ value: "2026-10-03" });
  expect(parse("gstin", " 24aadck0000c1zn ")).toEqual({ value: "24AADCK0000C1ZN" });
});

test("a mistake is reported with its field", () => {
  const form = toForm(fields);
  form.items.push({ ...EMPTY_ITEM, cgst: "nine" });
  expect(Object.keys(readForm(form).errors)).toEqual(["items.1.cgst"]);
});

test("field paths have readable names", () => {
  expect(fieldLabel("items.0.cgst")).toBe("Item 1, CGST");
  expect(fieldLabel("totals.cgst")).toBe("Total, CGST");
  expect(fieldLabel("supplier.gstin")).toBe("Supplier GSTIN");
});
