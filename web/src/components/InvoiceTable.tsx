import { ArrowDown, ArrowUp } from "lucide-react";
import { Link } from "react-router";
import type { InvoiceRow } from "../api/types";
import { inr, shortDate } from "../lib/format";
import { ProblemCount, StatusBadge } from "./badges";
import { Loading, Skeleton } from "./ui";

export interface Sorting {
  by: string;
  order: "asc" | "desc";
  onSort: (by: string) => void;
}

const linkTo = (row: InvoiceRow) =>
  row.status === "processing" ? `/upload?invoice=${row.id}` : `/invoices/${row.id}`;
const nameOf = (row: InvoiceRow) => row.supplier_name ?? row.file_name;

/** A table on large screens, and a list of cards on phones. */
export function InvoiceTable({ rows, sorting }: { rows: InvoiceRow[]; sorting?: Sorting }) {
  return (
    <>
      <table className="hidden w-full text-left md:table">
        <thead className="border-b border-line text-muted">
          <tr>
            <Heading label="Supplier" by="supplier" sorting={sorting} />
            <Heading label="Number" />
            <Heading label="Date" by="invoice_date" sorting={sorting} />
            <Heading label="Total" by="grand_total" sorting={sorting} right />
            <Heading label="Problems" />
            <Heading label="Status" />
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((row) => (
            // The link covers the whole row, so there is only one thing to tab to.
            <tr key={row.id} className="relative transition-colors hover:bg-canvas">
              <td className="max-w-64 px-5 py-3">
                <Link
                  to={linkTo(row)}
                  className="block truncate font-medium after:absolute after:inset-0"
                >
                  {nameOf(row)}
                </Link>
              </td>
              <td className="px-5 py-3 whitespace-nowrap">{row.invoice_number ?? "None"}</td>
              <td className="amount px-5 py-3">{shortDate(row.invoice_date)}</td>
              <td className="amount px-5 py-3 text-right">{inr(row.grand_total)}</td>
              <td className="px-5 py-3">
                <ProblemCount errors={row.errors} warnings={row.warnings} />
              </td>
              <td className="px-5 py-3">
                <StatusBadge status={row.status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <ul className="divide-y divide-line md:hidden">
        {rows.map((row) => (
          <li key={row.id}>
            <Link to={linkTo(row)} className="block px-4 py-4 -outline-offset-2">
              <span className="flex items-start justify-between gap-3">
                <span className="min-w-0 font-medium break-words">{nameOf(row)}</span>
                <span className="amount font-medium">{inr(row.grand_total)}</span>
              </span>
              <span className="mt-0.5 block text-muted">
                {row.invoice_number ?? "No number"}, {shortDate(row.invoice_date)}
              </span>
              <span className="mt-2.5 flex flex-wrap items-center gap-3">
                <StatusBadge status={row.status} />
                {row.errors + row.warnings > 0 && (
                  <ProblemCount errors={row.errors} warnings={row.warnings} />
                )}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </>
  );
}

function Heading({
  label,
  by,
  sorting,
  right = false,
}: {
  label: string;
  by?: string;
  sorting?: Sorting;
  right?: boolean;
}) {
  const style = `px-5 py-3 font-medium whitespace-nowrap ${right ? "text-right" : ""}`;
  if (!by || !sorting) return <th className={style}>{label}</th>;
  const active = sorting.by === by;
  const Icon = sorting.order === "asc" ? ArrowUp : ArrowDown;
  return (
    <th
      className={style}
      aria-sort={active ? (sorting.order === "asc" ? "ascending" : "descending") : "none"}
    >
      <button
        type="button"
        onClick={() => sorting.onSort(by)}
        // On the right side the arrow goes first, so the label lines up with the amounts.
        className={`inline-flex items-center gap-1 rounded hover:text-ink ${
          right ? "flex-row-reverse" : ""
        } ${active ? "text-ink" : ""}`}
      >
        {label}
        <Icon className={`size-3.5 ${active ? "" : "invisible"}`} aria-hidden />
      </button>
    </th>
  );
}

export function TableSkeleton({ rows = 6 }: { rows?: number }) {
  return (
    <Loading label="Loading invoices">
      <div className="grid gap-6 p-5">
        {Array.from({ length: rows }, (_, row) => (
          <Skeleton key={row} className="h-5" />
        ))}
      </div>
    </Loading>
  );
}
