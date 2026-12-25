const RUPEES = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });
const NUMBER = new Intl.NumberFormat("en-IN");

/** 12345600 paise -> "₹1,23,456.00" */
export function inr(paise: number | null | undefined): string {
  return paise == null ? "Not stated" : RUPEES.format(paise / 100);
}

/** A short amount for chart axes: 12500000 paise -> "₹1.25L" */
export function shortInr(paise: number): string {
  const rupees = paise / 100;
  const short = (value: number) => Number(value.toFixed(2)).toString();
  if (rupees >= 1e7) return `₹${short(rupees / 1e7)}Cr`;
  if (rupees >= 1e5) return `₹${short(rupees / 1e5)}L`;
  if (rupees >= 1e3) return `₹${short(rupees / 1e3)}K`;
  return `₹${short(rupees)}`;
}

/** Round steps for a chart axis: up to 3,62,000 paise gives ₹0, ₹1K, ₹2K, ₹3K and ₹4K. */
export function axisSteps(highestPaise: number): number[] {
  const rough = Math.max(highestPaise, 100) / 4;
  const size = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((part) => part * size).find((value) => value >= rough)!;
  const count = Math.max(1, Math.ceil(highestPaise / step));
  return Array.from({ length: count + 1 }, (_, index) => index * step);
}

export const wholeNumber = (value: number) => NUMBER.format(value);

/** "2026-12-24" -> "24/12/2026" */
export function shortDate(iso: string | null): string {
  if (!iso) return "Not stated";
  const [year, month, day] = iso.slice(0, 10).split("-");
  return `${day}/${month}/${year}`;
}

/** A moment in the reader's own time zone: "24/12/2026, 6:05 pm" */
export function dateTime(iso: string): string {
  const time = new Date(iso);
  const day = [time.getDate(), time.getMonth() + 1].map((part) => String(part).padStart(2, "0"));
  const clock = time.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
  return `${day.join("/")}/${time.getFullYear()}, ${clock}`;
}

/** "2026-08" -> "Aug 2026" */
export function monthName(month: string): string {
  return new Date(`${month}-01T00:00:00`).toLocaleDateString("en-IN", {
    month: "short",
    year: "numeric",
  });
}

export function plural(count: number, word: string): string {
  return `${wholeNumber(count)} ${word}${count === 1 ? "" : "s"}`;
}

/** "2 errors, 1 warning" */
export function countProblems(errors: number, warnings: number): string {
  const parts = [];
  if (errors) parts.push(plural(errors, "error"));
  if (warnings) parts.push(plural(warnings, "warning"));
  return parts.join(", ") || "No problems";
}
