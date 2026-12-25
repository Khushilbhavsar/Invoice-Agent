import { Download, FileSearch, Search, Upload } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { useInvoiceList } from "../api/hooks";
import type { Status } from "../api/types";
import { STATUS_LABELS } from "../components/badges";
import { InvoiceTable, TableSkeleton } from "../components/InvoiceTable";
import {
  Button,
  buttonStyle,
  Card,
  EmptyState,
  ErrorNotice,
  ErrorState,
  PageHeader,
} from "../components/ui";
import { plural } from "../lib/format";

const FILTERS = ["search", "status", "date_from", "date_to", "flagged"];
const CONTROL = "h-10 rounded-lg border border-line-strong bg-surface px-3 focus:border-accent";

export function HistoryPage() {
  // The filters live in the address, so Back and refresh keep them, and the CSV link reuses them.
  const [params, setParams] = useSearchParams();
  const list = useInvoiceList(params.toString());
  const filtered = FILTERS.some((name) => params.has(name));

  const change = (values: Record<string, string>) =>
    setParams(
      (before) => {
        const next = new URLSearchParams(before);
        next.delete("page"); // a new filter starts again at page 1
        for (const [name, value] of Object.entries(values)) {
          if (value) next.set(name, value);
          else next.delete(name);
        }
        return next;
      },
      { replace: true },
    );

  const by = params.get("sort") ?? "created_at";
  const order = params.get("order") === "asc" ? "asc" : "desc";
  const exportParams = new URLSearchParams(params);
  exportParams.delete("page");

  return (
    <>
      <PageHeader title="History" about="Every invoice, with search and export.">
        <a href={`/api/invoices/export.csv?${exportParams}`} download className={buttonStyle("secondary")}>
          <Download className="size-4" aria-hidden />
          Export CSV
        </a>
      </PageHeader>

      <Card>
        <div className="grid grid-cols-2 items-end gap-3 border-b border-line p-4 md:flex md:flex-wrap">
          <SearchBox
            // Starts again when the filters are cleared.
            key={params.has("search") ? "searching" : "empty"}
            value={params.get("search") ?? ""}
            onChange={(search) => change({ search })}
          />
          <label className="grid min-w-0 gap-1.5 text-muted">
            Status
            <select
              className={`${CONTROL} text-ink`}
              value={params.get("status") ?? ""}
              onChange={(event) => change({ status: event.target.value })}
            >
              <option value="">All</option>
              {(Object.keys(STATUS_LABELS) as Status[]).map((status) => (
                <option key={status} value={status}>
                  {STATUS_LABELS[status]}
                </option>
              ))}
            </select>
          </label>
          <label className="flex h-10 items-center gap-2 md:order-1">
            <input
              type="checkbox"
              className="size-4 accent-accent"
              checked={params.get("flagged") === "true"}
              onChange={(event) => change({ flagged: event.target.checked ? "true" : "" })}
            />
            Flagged only
          </label>
          {(["date_from", "date_to"] as const).map((name) => (
            <label key={name} className="grid min-w-0 gap-1.5 text-muted">
              {name === "date_from" ? "Invoice date from" : "Invoice date to"}
              <input
                type="date"
                className={`${CONTROL} w-full min-w-0 text-ink`}
                value={params.get(name) ?? ""}
                onChange={(event) => change({ [name]: event.target.value })}
              />
            </label>
          ))}
          {filtered && (
            <Button look="quiet" className="col-span-full md:order-2" onClick={() => setParams({}, { replace: true })}>
              Clear filters
            </Button>
          )}
        </div>

        {list.isPending && <TableSkeleton />}
        {list.isError && !list.data && (
          <ErrorState error={list.error} onRetry={() => void list.refetch()} />
        )}
        {list.isError && list.data && (
          <div className="p-4">
            <ErrorNotice>{list.error.message}</ErrorNotice>
          </div>
        )}
        {list.data && list.data.total === 0 && <NothingHere filtered={filtered} />}
        {list.data && list.data.total > 0 && (
          <div className={list.isPlaceholderData ? "opacity-60" : ""}>
            <InvoiceTable
              rows={list.data.rows}
              sorting={{
                by,
                order,
                onSort: (next) =>
                  change({ sort: next, order: next === by && order === "asc" ? "desc" : "asc" }),
              }}
            />
            <Pages
              page={list.data.page}
              size={list.data.page_size}
              total={list.data.total}
              onPage={(page) =>
                setParams((before) => {
                  const next = new URLSearchParams(before);
                  next.set("page", String(page));
                  return next;
                })
              }
            />
          </div>
        )}
      </Card>
    </>
  );
}

/** Waits until the person stops typing, so not every letter asks the server. */
function SearchBox({ value, onChange }: { value: string; onChange: (text: string) => void }) {
  const [text, setText] = useState(value);
  useEffect(() => {
    if (text === value) return;
    const timer = setTimeout(() => onChange(text), 300);
    return () => clearTimeout(timer);
  }, [text, value, onChange]);

  return (
    <label className="col-span-full grid min-w-0 gap-1.5 text-muted md:flex-1 md:basis-56">
      Search
      <span className="relative block">
        <Search className="absolute top-3 left-3 size-4 text-muted" aria-hidden />
        <input
          type="search"
          maxLength={100}
          placeholder="Supplier or invoice number"
          className={`${CONTROL} w-full pl-9 text-ink`}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      </span>
    </label>
  );
}

function NothingHere({ filtered }: { filtered: boolean }) {
  if (filtered) {
    return (
      <EmptyState icon={FileSearch} title="No invoices match">
        Try a shorter search, or clear the filters.
      </EmptyState>
    );
  }
  return (
    <EmptyState
      icon={Upload}
      title="No invoices yet"
      action={
        <Link to="/upload" className={buttonStyle()}>
          Upload an invoice
        </Link>
      }
    >
      Every invoice you upload is kept here, with its decision and its reason.
    </EmptyState>
  );
}

function Pages({
  page,
  size,
  total,
  onPage,
}: {
  page: number;
  size: number;
  total: number;
  onPage: (page: number) => void;
}) {
  const last = Math.max(1, Math.ceil(total / size));
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-3">
      <span className="text-muted">{plural(total, "invoice")}</span>
      {(last > 1 || page > 1) && (
        <nav aria-label="Pages" className="flex items-center gap-3">
          <Button look="secondary" disabled={page <= 1} onClick={() => onPage(page - 1)}>
            Previous
          </Button>
          <span className="amount text-muted">
            Page {page} of {last}
          </span>
          <Button look="secondary" disabled={page >= last} onClick={() => onPage(page + 1)}>
            Next
          </Button>
        </nav>
      )}
    </div>
  );
}
