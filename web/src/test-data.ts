import type { Invoice, LineItem } from "./api/types";

/** Sample 06: 18% of Rs 10,000 is printed as Rs 1,900. Used only by the tests. */
const item: LineItem = {
  description: "Stainless steel serving tray",
  hsn: "7323",
  quantity: "20",
  unit_price: 50_000,
  discount: null,
  taxable_value: 1_000_000,
  rate: 1_800,
  cgst: 95_000,
  sgst: 95_000,
  igst: null,
  cess: null,
};

export const invoice: Invoice = {
  id: "a1",
  status: "needs_review",
  version: 1,
  source: "sample",
  file: { original_name: "06-wrong-tax.pdf", mime_type: "application/pdf", size: 9_000, pages: 1 },
  fields: {
    supplier: { name: "Kinnari Foods Pvt Ltd", gstin: "24AADCK0000C1ZN", state_code: "24" },
    buyer: { name: "Vrundavan Stores Pvt Ltd", gstin: "24AAFCV0000E1Z6" },
    document_type: "tax_invoice",
    invoice_number: "KF-0419",
    invoice_date: "2026-10-03",
    place_of_supply: "24",
    reverse_charge: false,
    items: [item],
    totals: {
      taxable: 1_000_000,
      cgst: 95_000,
      sgst: 95_000,
      igst: null,
      cess: null,
      other_charges: null,
      round_off: null,
      grand_total: 1_190_000,
    },
  },
  unclear_fields: [],
  problems: [
    {
      code: "TAX_MISMATCH",
      field: "items.0.cgst",
      severity: "error",
      reason: "18% of ₹10,000.00 is ₹1,800.00, but the invoice says ₹1,900.00.",
      related_invoice_id: null,
    },
  ],
  steps: [],
  error: null,
  read_twice: false,
  decided_by: null,
  decided_at: null,
  reason: null,
  created_at: "2026-12-25T09:43:10Z",
};
