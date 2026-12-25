// The shapes the API sends and receives. They match backend/app/schemas.py and models.py.
// Amounts are whole paise, rates are hundredths of a percent, dates are "2026-08-12".

export type Status = "processing" | "needs_review" | "approved" | "rejected" | "failed";

export interface LineItem {
  description: string | null;
  hsn: string | null;
  quantity: string | null;
  unit_price: number | null;
  discount: number | null;
  taxable_value: number | null;
  rate: number | null;
  cgst: number | null;
  sgst: number | null;
  igst: number | null;
  cess: number | null;
}

export interface InvoiceFields {
  supplier: { name: string | null; gstin: string | null; state_code: string | null };
  buyer: { name: string | null; gstin: string | null };
  document_type: "tax_invoice" | "bill_of_supply" | "other" | null;
  invoice_number: string | null;
  invoice_date: string | null;
  place_of_supply: string | null;
  reverse_charge: boolean | null;
  items: LineItem[];
  totals: {
    taxable: number | null;
    cgst: number | null;
    sgst: number | null;
    igst: number | null;
    cess: number | null;
    other_charges: number | null;
    round_off: number | null;
    grand_total: number | null;
  };
}

export interface Problem {
  code: string;
  field: string;
  severity: "error" | "warning";
  reason: string;
  related_invoice_id: string | null;
}

export interface Step {
  key: string;
  status: "waiting" | "running" | "done" | "failed";
  message: string | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface Invoice {
  id: string;
  status: Status;
  version: number;
  source: "live" | "sample";
  file: { original_name: string; mime_type: string; size: number; pages: number };
  fields: InvoiceFields | null;
  unclear_fields: string[];
  problems: Problem[];
  steps: Step[];
  error: string | null;
  read_twice: boolean;
  decided_by: string | null;
  decided_at: string | null;
  reason: string | null;
  created_at: string;
}

export interface InvoiceRow {
  id: string;
  status: Status;
  source: "live" | "sample";
  file_name: string;
  supplier_name: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  grand_total: number | null;
  gst_total: number;
  errors: number;
  warnings: number;
  created_at: string;
}

export interface InvoicePage {
  rows: InvoiceRow[];
  total: number;
  page: number;
  page_size: number;
}

export interface AuditEntry {
  action: "uploaded" | "retried" | "edited" | "approved" | "rejected";
  name: string | null;
  reason: string | null;
  changes: { field: string; before: unknown; after: unknown }[];
  time: string;
}

export interface Dashboard {
  total_invoices: number;
  pending: number;
  flagged: number;
  approved_gst: number;
  gst_by_month: { month: string; gst: number }[];
  common_problems: { code: string; count: number }[];
  recent: InvoiceRow[];
}

export interface Sample {
  name: string;
  title: string;
  expected_problems: string[];
}

export interface Health {
  server: "ok";
  database: "ok" | "unreachable";
  ai: "configured" | "sample_mode";
  model: string;
}
