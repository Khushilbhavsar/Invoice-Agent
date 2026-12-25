import { ChartColumn, FileText, Upload } from "lucide-react";
import { lazy, Suspense, type ReactNode } from "react";
import { Link } from "react-router";
import { useDashboard } from "../api/hooks";
import type { Dashboard } from "../api/types";
import { InvoiceTable } from "../components/InvoiceTable";
import {
  buttonStyle,
  Card,
  EmptyState,
  ErrorState,
  Loading,
  PageHeader,
  Skeleton,
} from "../components/ui";
import { inr, wholeNumber } from "../lib/format";
import { problemTitle } from "../lib/problems";

// The chart library is large, so it is only loaded when there is something to draw.
const GstChart = lazy(() =>
  import("../components/GstChart").then((file) => ({ default: file.GstChart })),
);

export function DashboardPage() {
  const dashboard = useDashboard();
  return (
    <>
      <PageHeader title="Dashboard" about="What needs your attention today.">
        <Link to="/upload" className={buttonStyle()}>
          <Upload className="size-4" aria-hidden />
          Upload invoice
        </Link>
      </PageHeader>
      {dashboard.isPending && <DashboardSkeleton />}
      {dashboard.isError && !dashboard.data && (
        <Card>
          <ErrorState error={dashboard.error} onRetry={() => void dashboard.refetch()} />
        </Card>
      )}
      {dashboard.data?.total_invoices === 0 && (
        <Card>
          <EmptyState
            icon={FileText}
            title="Check your first invoice"
            action={
              <Link to="/upload" className={buttonStyle()}>
                Go to Upload
              </Link>
            }
          >
            Upload a supplier bill, or try one of the samples. Your totals will appear here.
          </EmptyState>
        </Card>
      )}
      {dashboard.data && dashboard.data.total_invoices > 0 && <Numbers data={dashboard.data} />}
    </>
  );
}

function Numbers({ data }: { data: Dashboard }) {
  return (
    <div className="grid gap-6">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4 lg:gap-6">
        <Stat label="Total invoices" value={wholeNumber(data.total_invoices)} to="/history" />
        <Stat
          label="Pending approval"
          value={wholeNumber(data.pending)}
          to="/history?status=needs_review"
        />
        <Stat
          label="Flagged"
          note="Pending, with at least one error"
          value={wholeNumber(data.flagged)}
          to="/history?flagged=true"
          alert={data.flagged > 0}
        />
        <Stat
          label="Total GST"
          note="Approved invoices only"
          value={inr(data.approved_gst)}
          to="/history?status=approved"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
        <Panel title="GST by invoice month" about="Approved invoices only">
          {data.gst_by_month.length > 0 ? (
            <div className="px-5 pb-5">
              <Suspense fallback={<Skeleton className="h-64" />}>
                <GstChart months={data.gst_by_month} />
              </Suspense>
            </div>
          ) : (
            <EmptyState icon={ChartColumn} title="No approved invoices yet">
              The chart starts when you approve your first invoice.
            </EmptyState>
          )}
        </Panel>
        <Panel title="Most common problems" about="Number of invoices with each problem">
          {data.common_problems.length > 0 ? (
            <ProblemBars problems={data.common_problems} />
          ) : (
            <p className="px-5 pb-5 text-muted">No problems have been found so far.</p>
          )}
        </Panel>
      </div>

      <Panel
        title="Recent invoices"
        action={
          <Link to="/history" className="rounded font-medium text-accent hover:underline">
            View all
          </Link>
        }
      >
        <div className="border-t border-line">
          <InvoiceTable rows={data.recent} />
        </div>
      </Panel>
    </div>
  );
}

function Stat({
  label,
  value,
  note,
  to,
  alert = false,
}: {
  label: string;
  value: string;
  note?: string;
  to: string;
  alert?: boolean;
}) {
  return (
    <Link
      to={to}
      className="rounded-xl border border-line bg-surface p-4 shadow-card transition-colors hover:border-line-strong sm:p-5"
    >
      <p className="text-muted">{label}</p>
      <p
        className={`amount mt-1 text-xl font-semibold tracking-tight sm:text-2xl ${
          alert ? "text-error" : ""
        }`}
      >
        {value}
      </p>
      {note && <p className="mt-1 text-xs text-muted">{note}</p>}
    </Link>
  );
}

function Panel({
  title,
  about,
  action,
  children,
}: {
  title: string;
  about?: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <Card className="min-w-0">
      <div className="flex items-start justify-between gap-4 p-5">
        <div>
          <h2 className="text-base font-semibold">{title}</h2>
          {about && <p className="text-muted">{about}</p>}
        </div>
        {action}
      </div>
      {children}
    </Card>
  );
}

function ProblemBars({ problems }: { problems: Dashboard["common_problems"] }) {
  const most = Math.max(...problems.map((problem) => problem.count));
  return (
    <ul className="grid gap-4 px-5 pb-5">
      {problems.map(({ code, count }) => (
        <li key={code}>
          <div className="flex justify-between gap-4">
            <span>{problemTitle(code)}</span>
            <span className="amount font-medium">{wholeNumber(count)}</span>
          </div>
          <div className="mt-1.5 h-2 rounded-full bg-canvas" aria-hidden>
            <div
              className="h-2 rounded-full bg-accent"
              style={{ width: `${(count / most) * 100}%` }}
            />
          </div>
        </li>
      ))}
    </ul>
  );
}

function DashboardSkeleton() {
  return (
    <Loading label="Loading dashboard">
      <div className="grid gap-6">
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4 lg:gap-6">
          {[1, 2, 3, 4].map((card) => (
            <Skeleton key={card} className="h-28 rounded-xl" />
          ))}
        </div>
        <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
          <Skeleton className="h-80 rounded-xl" />
          <Skeleton className="h-80 rounded-xl" />
        </div>
      </div>
    </Loading>
  );
}
