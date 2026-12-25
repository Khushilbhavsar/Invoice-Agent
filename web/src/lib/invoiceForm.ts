import type { InvoiceFields, LineItem } from "../api/types";

/** Turns invoice fields into text for the form, and the typed text back into exact values. */

export type Kind =
  | "text"
  | "gstin"
  | "money"
  | "rate"
  | "quantity"
  | "date"
  | "state"
  | "document"
  | "yesno";

export interface FieldSpec {
  name: string;
  label: string;
  kind: Kind;
}

const field = (name: string, label: string, kind: Kind): FieldSpec => ({ name, label, kind });

export const SECTIONS: { title: string; fields: FieldSpec[] }[] = [
  {
    title: "Invoice",
    fields: [
      field("invoice_number", "Invoice number", "text"),
      field("invoice_date", "Invoice date", "date"),
      field("document_type", "Document type", "document"),
      field("place_of_supply", "Place of supply", "state"),
      field("reverse_charge", "Reverse charge", "yesno"),
    ],
  },
  {
    title: "Supplier",
    fields: [
      field("supplier.name", "Supplier name", "text"),
      field("supplier.gstin", "Supplier GSTIN", "gstin"),
      field("supplier.state_code", "Supplier state", "state"),
    ],
  },
  {
    title: "Buyer",
    fields: [
      field("buyer.name", "Buyer name", "text"),
      field("buyer.gstin", "Buyer GSTIN", "gstin"),
    ],
  },
];

export const ITEM_FIELDS: FieldSpec[] = [
  field("description", "Description", "text"),
  field("hsn", "HSN/SAC", "text"),
  field("quantity", "Quantity", "quantity"),
  field("unit_price", "Unit price", "money"),
  field("discount", "Discount", "money"),
  field("taxable_value", "Taxable value", "money"),
  field("rate", "GST rate %", "rate"),
  field("cgst", "CGST", "money"),
  field("sgst", "SGST/UTGST", "money"),
  field("igst", "IGST", "money"),
  field("cess", "Cess", "money"),
];

export const TOTAL_FIELDS: FieldSpec[] = [
  field("totals.taxable", "Taxable value", "money"),
  field("totals.cgst", "CGST", "money"),
  field("totals.sgst", "SGST/UTGST", "money"),
  field("totals.igst", "IGST", "money"),
  field("totals.cess", "Cess", "money"),
  field("totals.other_charges", "Other charges", "money"),
  field("totals.round_off", "Round-off", "money"),
  field("totals.grand_total", "Grand total", "money"),
];

const MAIN_FIELDS = [...SECTIONS.flatMap((section) => section.fields), ...TOTAL_FIELDS];

/** "items.0.cgst" -> "Item 1, CGST" */
export function fieldLabel(path: string): string {
  const [first, index, name] = path.split(".");
  if (first === "items") {
    const label = ITEM_FIELDS.find((spec) => spec.name === name)?.label ?? "";
    return `Item ${Number(index) + 1}${label ? `, ${label}` : ""}`;
  }
  if (path === "file") return "File";
  if (path === "status") return "Status";
  const label = MAIN_FIELDS.find((spec) => spec.name === path)?.label ?? path;
  return first === "totals" && path !== "totals.grand_total" ? `Total, ${label}` : label;
}

export function fieldKind(path: string): Kind {
  const [first, , name] = path.split(".");
  const spec =
    first === "items"
      ? ITEM_FIELDS.find((item) => item.name === name)
      : MAIN_FIELDS.find((item) => item.name === path);
  return spec?.kind ?? "text";
}

// --- Value -> text ---

const GROUPED = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2 });

export function toText(kind: Kind, value: unknown): string {
  if (value === null || value === undefined) return "";
  if (kind === "money") return GROUPED.format((value as number) / 100);
  if (kind === "rate") return String((value as number) / 100);
  if (kind === "date") return String(value).split("-").reverse().join("/");
  if (kind === "yesno") return value ? "yes" : "no";
  return String(value);
}

// --- Text -> value ---

type Parsed = { value: unknown } | { error: string };

/** Splits the text at the point instead of multiplying, so 1.15 becomes exactly 115. */
function hundredths(text: string): number | null {
  const match = /^(-?)(\d{1,12})?(?:\.(\d{1,2}))?$/.exec(text);
  if (!match || (match[2] === undefined && match[3] === undefined)) return null;
  const value = Number(match[2] ?? 0) * 100 + Number((match[3] ?? "").padEnd(2, "0"));
  return match[1] && value ? -value : value;
}

function parseDate(text: string): Parsed {
  const error = { error: "Enter a date such as 24/12/2026" };
  const match = /^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$/.exec(text);
  if (!match) return error;
  const [day, month, year] = [Number(match[1]), Number(match[2]), Number(match[3])];
  const date = new Date(Date.UTC(year, month - 1, day));
  // JavaScript turns 31/02 into 3 March, so check that nothing moved.
  if (year < 1900 || date.getUTCDate() !== day || date.getUTCMonth() !== month - 1) return error;
  return { value: date.toISOString().slice(0, 10) };
}

export function parse(kind: Kind, text: string): Parsed {
  const trimmed = text.trim();
  if (trimmed === "") return { value: null };
  const plain = trimmed.replace(/[₹,\s]/g, "");
  switch (kind) {
    case "money": {
      const paise = hundredths(plain);
      return paise === null ? { error: "Enter an amount such as 1,234.50" } : { value: paise };
    }
    case "rate": {
      const rate = hundredths(plain.replace("%", ""));
      if (rate === null || rate < 0 || rate > 10_000) return { error: "Enter a rate such as 18" };
      return { value: rate };
    }
    case "quantity":
      return /^\d{1,9}(\.\d{1,6})?$/.test(plain)
        ? { value: plain }
        : { error: "Enter a number such as 12 or 2.5" };
    case "date":
      return parseDate(trimmed);
    case "yesno":
      return { value: trimmed === "yes" };
    case "gstin":
      return { value: trimmed.replace(/\s/g, "").toUpperCase() };
    default:
      return { value: trimmed };
  }
}

// --- The whole form ---

export interface FormValues {
  main: Record<string, string>;
  items: Record<string, string>[];
}

function valueAt(fields: InvoiceFields, path: string): unknown {
  return path
    .split(".")
    .reduce<unknown>((value, key) => (value as Record<string, unknown>)[key], fields);
}

export const EMPTY_ITEM = Object.fromEntries(ITEM_FIELDS.map((spec) => [spec.name, ""]));

export function toForm(fields: InvoiceFields): FormValues {
  return {
    main: Object.fromEntries(
      MAIN_FIELDS.map((spec) => [spec.name, toText(spec.kind, valueAt(fields, spec.name))]),
    ),
    items: fields.items.map((item) =>
      Object.fromEntries(
        ITEM_FIELDS.map((spec) => [spec.name, toText(spec.kind, item[spec.name as keyof LineItem])]),
      ),
    ),
  };
}

/** Reads the form. If anything cannot be understood, `errors` says which field and why. */
export function readForm(values: FormValues): {
  fields: InvoiceFields;
  errors: Record<string, string>;
} {
  const errors: Record<string, string> = {};
  const read = (spec: FieldSpec, text: string, path: string) => {
    const result = parse(spec.kind, text);
    if ("value" in result) return result.value;
    errors[path] = result.error;
    return null;
  };

  const fields: Record<string, unknown> = {};
  for (const spec of MAIN_FIELDS) {
    const value = read(spec, values.main[spec.name] ?? "", spec.name);
    const [group, name] = spec.name.split(".") as [string, string?];
    if (name) fields[group] = { ...(fields[group] as object), [name]: value };
    else fields[group] = value;
  }
  fields.items = values.items.map((item, index) =>
    Object.fromEntries(
      ITEM_FIELDS.map((spec) => [
        spec.name,
        read(spec, item[spec.name] ?? "", `items.${index}.${spec.name}`),
      ]),
    ),
  );
  return { fields: fields as unknown as InvoiceFields, errors };
}

export const sameForm = (a: FormValues, b: FormValues) => JSON.stringify(a) === JSON.stringify(b);
