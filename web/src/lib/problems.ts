/** Short names for the rule codes. The full reason with real numbers comes from the API. */
const TITLES: Record<string, string> = {
  GSTIN_FORMAT: "GSTIN format is wrong",
  GSTIN_CHECKSUM: "GSTIN check digit is wrong",
  GSTIN_MISSING: "Supplier GSTIN is missing",
  INVOICE_NUMBER_MISSING: "Invoice number is missing",
  INVOICE_DATE_INVALID: "Invoice date is not valid",
  LINE_TOTAL_MISMATCH: "Item value is wrong",
  TAX_MISMATCH: "GST amount is wrong",
  TOTAL_MISMATCH: "Total does not add up",
  CGST_SGST_UNEQUAL: "CGST and SGST differ",
  TAX_TYPES_MIXED: "IGST mixed with CGST/SGST",
  WRONG_TAX_TYPE: "Wrong type of GST",
  IGST_SAME_STATE: "IGST inside one state",
  RATE_NOT_STANDARD: "Unusual GST rate",
  REVERSE_CHARGE_TAX: "GST on a reverse-charge bill",
  HSN_FORMAT: "HSN/SAC code needs a look",
  INVOICE_NUMBER_FORMAT: "Unusual invoice number",
  PLACE_OF_SUPPLY_MISSING: "Place of supply is missing",
  FIELD_UNCLEAR: "Hard to read",
  DUP_FILE: "Same file uploaded before",
  DUP_NUMBER: "Invoice already saved",
  DUP_SIMILAR_NUMBER: "Very similar invoice number",
  DUP_LOOKALIKE: "Looks like another invoice",
};

export const problemTitle = (code: string) => TITLES[code] ?? "Needs a look";
