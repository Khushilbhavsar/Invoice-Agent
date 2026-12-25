import { ArrowLeft, Ban, CircleCheck, ListChecks } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { Link, useBlocker, useParams } from "react-router";
import { ApiError } from "../api/client";
import { useDecide, useInvoice, useRetry, useSaveEdit } from "../api/hooks";
import type { Invoice, InvoiceFields, Problem } from "../api/types";
import { AuditHistory } from "../components/AuditHistory";
import { SampleBadge, StatusBadge } from "../components/badges";
import { DecisionDialog, type Decision } from "../components/DecisionDialog";
import { Dialog } from "../components/Dialog";
import { fieldId, InvoiceForm, ProblemReason } from "../components/InvoiceForm";
import { PageViewer } from "../components/PageViewer";
import { StepList } from "../components/StepList";
import { Button, Card, ErrorNotice, ErrorState, Loading, Skeleton } from "../components/ui";
import { countProblems, dateTime } from "../lib/format";
import { fieldLabel, readForm, sameForm, toForm } from "../lib/invoiceForm";
import { problemTitle } from "../lib/problems";
import { savedReviewer } from "../lib/reviewer";

export function ReviewPage() {
  const { id = "" } = useParams();
  // The key starts everything fresh when the person opens another invoice.
  return <Review key={id} id={id} />;
}

function Review({ id }: { id: string }) {
  const invoice = useInvoice(id);
  const [checked, setChecked] = useState<string | null>(null);

  if (invoice.isPending) return <ReviewSkeleton />;
  if (!invoice.data) {
    return (
      <Card>
        <ErrorState error={invoice.error} onRetry={() => void invoice.refetch()} />
      </Card>
    );
  }
  if (!invoice.data.fields || ["processing", "failed"].includes(invoice.data.status)) {
    return <NotReady invoice={invoice.data} />;
  }
  return (
    <ReviewScreen
      // A new version means new values from the server, so the form starts again with them.
      key={invoice.data.version}
      invoice={invoice.data}
      fields={invoice.data.fields}
      checked={checked}
      onChecked={setChecked}
      onRefresh={() => void invoice.refetch()}
    />
  );
}

/** What the last edit solved: problems that were there before and are gone now. */
function describeResult(before: Problem[], after: Problem[]): string {
  const still = new Set(after.map((problem) => problem.code + problem.field));
  const solved = before.filter((problem) => !still.has(problem.code + problem.field));
  const names = [...new Set(solved.map((problem) => problemTitle(problem.code)))];
  if (names.length === 0) return "Saved and checked again.";
  return `Saved and checked again. Solved: ${names.join(", ")}.`;
}

function ReviewScreen({
  invoice,
  fields,
  checked,
  onChecked,
  onRefresh,
}: {
  invoice: Invoice;
  fields: InvoiceFields;
  checked: string | null;
  onChecked: (message: string | null) => void;
  onRefresh: () => void;
}) {
  const original = useMemo(() => toForm(fields), [fields]);
  const [values, setValues] = useState(original);
  const [tab, setTab] = useState<"invoice" | "details">("details");
  const [dialog, setDialog] = useState<Decision | null>(null);

  const save = useSaveEdit(invoice.id);
  const approve = useDecide(invoice.id, "approve");
  const reject = useDecide(invoice.id, "reject");
  const action = dialog === "approve" ? approve : dialog === "reject" ? reject : save;

  const open = invoice.status === "needs_review";
  const changed = open && !sameForm(values, original);
  const form = readForm(values);
  const unreadable = Object.keys(form.errors);
  const errors = invoice.problems.filter((problem) => problem.severity === "error").length;

  const jumpTo = (path: string) => {
    flushSync(() => setTab("details")); // on phones, the field must be visible first
    const input = document.getElementById(fieldId(path));
    input?.scrollIntoView({ block: "center", behavior: "smooth" });
    input?.focus({ preventScroll: true });
  };

  const submit = (decision: Decision, name: string, reason?: string) => {
    const body = { version: invoice.version, name };
    if (decision === "save") {
      save.mutate(
        { ...body, fields: form.fields },
        {
          onSuccess: (updated) => {
            onChecked(describeResult(invoice.problems, updated.problems));
            window.scrollTo({ top: 0, behavior: "smooth" });
          },
        },
      );
    } else {
      onChecked(null);
      (decision === "approve" ? approve : reject).mutate({ ...body, reason });
    }
  };
  const startSaving = () => {
    if (unreadable[0]) jumpTo(unreadable[0]);
    else if (savedReviewer()) submit("save", savedReviewer());
    else setDialog("save");
  };

  return (
    <>
      <Heading invoice={invoice} fields={fields} />
      <div className="mb-6 grid gap-4">
        {!open && <DecisionNotice invoice={invoice} />}
        {checked && (
          <div
            role="status"
            className="flex items-start gap-3 rounded-lg border border-line bg-surface px-4 py-3"
          >
            <ListChecks className="mt-0.5 size-4 shrink-0 text-accent" aria-hidden />
            {checked}
          </div>
        )}
        {save.isError && !dialog && (
          <ErrorNotice>
            <Refusal error={save.error} onRefresh={onRefresh} />
          </ErrorNotice>
        )}
        <ProblemSummary problems={invoice.problems} onJump={jumpTo} />
      </div>

      <div role="group" aria-label="Show" className="mb-4 grid grid-cols-2 rounded-lg bg-line p-1 lg:hidden">
        {(["details", "invoice"] as const).map((name) => (
          <button
            key={name}
            type="button"
            aria-pressed={tab === name}
            onClick={() => setTab(name)}
            className={`h-9 rounded-md font-medium ${
              tab === name ? "bg-surface shadow-card" : "text-muted"
            }`}
          >
            {name === "details" ? "Details" : "Invoice page"}
          </button>
        ))}
      </div>

      <div className="grid items-start gap-6 lg:grid-cols-2">
        <div className={`${tab === "invoice" ? "" : "hidden"} lg:sticky lg:top-6 lg:block`}>
          <PageViewer invoice={invoice} />
        </div>
        <div className={`${tab === "details" ? "" : "hidden"} min-w-0 lg:block`}>
          <InvoiceForm
            values={values}
            onChange={setValues}
            problems={invoice.problems}
            errors={form.errors}
            readOnly={!open || save.isPending}
          />
        </div>
      </div>

      {open && (
        <ActionBar
          summary={
            errors
              ? `${countProblems(errors, 0)} open. Approving needs a reason.`
              : invoice.problems.length
                ? `${countProblems(0, invoice.problems.length)} to look at.`
                : "All checks passed."
          }
          changed={changed}
          saving={save.isPending}
          onDiscard={() => setValues(original)}
          onSave={startSaving}
          onDecide={setDialog}
        />
      )}
      <div className="mt-6">
        <AuditHistory id={invoice.id} />
      </div>

      {dialog && (
        <DecisionDialog
          decision={dialog}
          openErrors={errors}
          busy={action.isPending}
          problem={action.error?.message}
          onSubmit={(name, reason) => submit(dialog, name, reason)}
          onClose={() => {
            // After a refusal, show what the server knows now.
            if (action.isError) onRefresh();
            action.reset();
            setDialog(null);
          }}
        />
      )}
      <LeaveGuard active={changed && !save.isPending} />
    </>
  );
}

function Heading({ invoice, fields }: { invoice: Invoice; fields: InvoiceFields }) {
  return (
    <header className="mb-6">
      <BackLink />
      <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2">
        <h1 className="min-w-0 text-2xl font-semibold tracking-tight break-words">
          {fields.supplier.name ?? "Unknown supplier"}
        </h1>
        <StatusBadge status={invoice.status} />
        {invoice.source === "sample" && <SampleBadge />}
      </div>
      <p className="mt-1 break-words text-muted">
        {fields.invoice_number ? `Invoice ${fields.invoice_number}` : "No invoice number"},{" "}
        {invoice.file.original_name}
        {invoice.read_twice && ". The AI read this invoice twice"}
      </p>
    </header>
  );
}

function BackLink() {
  return (
    <Link
      to="/history"
      className="inline-flex items-center gap-1.5 rounded font-medium text-muted hover:text-ink"
    >
      <ArrowLeft className="size-4" aria-hidden />
      All invoices
    </Link>
  );
}

function ProblemSummary({
  problems,
  onJump,
}: {
  problems: Problem[];
  onJump: (path: string) => void;
}) {
  if (problems.length === 0) {
    return (
      <Card className="flex items-center gap-3 px-5 py-4">
        <ListChecks className="size-5 text-accent" aria-hidden />
        <p className="font-medium">All checks passed</p>
      </Card>
    );
  }
  const errors = problems.filter((problem) => problem.severity === "error").length;
  return (
    <Card>
      <h2 className="border-b border-line px-5 py-3 text-base font-semibold">
        {countProblems(errors, problems.length - errors)}
      </h2>
      <ul className="divide-y divide-line">
        {problems.map((problem) => (
          <li
            key={problem.code + problem.field + problem.related_invoice_id}
            className="flex flex-wrap items-start justify-between gap-x-6 gap-y-1 px-5 py-3"
          >
            <div className="min-w-0 flex-1 basis-72">
              <p className="font-medium">{problemTitle(problem.code)}</p>
              <ProblemReason problem={problem} />
            </div>
            {problem.field !== "file" && (
              <button
                type="button"
                onClick={() => onJump(problem.field)}
                className="rounded font-medium text-accent hover:underline"
              >
                Go to {fieldLabel(problem.field)}
              </button>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function DecisionNotice({ invoice }: { invoice: Invoice }) {
  const approved = invoice.status === "approved";
  const Icon = approved ? CircleCheck : Ban;
  return (
    <div
      role="status"
      className={`flex items-start gap-3 rounded-lg px-4 py-3 ${
        approved ? "bg-approved-soft" : "border border-line bg-surface"
      }`}
    >
      <Icon
        className={`mt-0.5 size-4 shrink-0 ${approved ? "text-approved" : "text-muted"}`}
        aria-hidden
      />
      <div className="min-w-0">
        <p className="font-medium">
          {approved ? "Approved" : "Rejected"} by {invoice.decided_by}
          {invoice.decided_at && ` on ${dateTime(invoice.decided_at)}`}
        </p>
        {invoice.reason && <p className="break-words">Reason: {invoice.reason}</p>}
      </div>
    </div>
  );
}

function ActionBar({
  summary,
  changed,
  saving,
  onDiscard,
  onSave,
  onDecide,
}: {
  summary: string;
  changed: boolean;
  saving: boolean;
  onDiscard: () => void;
  onSave: () => void;
  onDecide: (decision: Decision) => void;
}) {
  return (
    // On phones this sits just above the bottom navigation.
    <div className="sticky bottom-16 z-10 mt-6 lg:bottom-4">
      <div className="flex flex-wrap items-center justify-end gap-3 rounded-xl border border-line bg-surface p-3 shadow-raised">
        {!changed && <p className="hidden flex-1 pl-2 text-muted sm:block">{summary}</p>}
        {changed && (
          <div className="flex flex-1 basis-full items-center gap-3 sm:basis-auto">
            <span className="sr-only flex-1 pl-2 font-medium sm:not-sr-only">Unsaved changes</span>
            <Button look="quiet" disabled={saving} onClick={onDiscard}>
              Discard
            </Button>
            <Button className="flex-1 sm:flex-none" busy={saving} onClick={onSave}>
              Save and check again
            </Button>
          </div>
        )}
        <div className="flex flex-1 gap-3 sm:flex-none">
          <Button
            look="secondary"
            className="flex-1 sm:flex-none"
            disabled={changed}
            onClick={() => onDecide("reject")}
          >
            Reject
          </Button>
          <Button
            className="flex-1 sm:flex-none"
            disabled={changed}
            title={changed ? "Save or discard your changes first" : undefined}
            onClick={() => onDecide("approve")}
          >
            Approve
          </Button>
        </div>
      </div>
    </div>
  );
}

function Refusal({ error, onRefresh }: { error: Error; onRefresh: () => void }) {
  const stale = error instanceof ApiError && error.code === "VERSION_CONFLICT";
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      {error.message}
      {stale && (
        <Button look="secondary" onClick={onRefresh}>
          Refresh
        </Button>
      )}
    </div>
  );
}

/** Asks before unsaved changes are lost. */
function LeaveGuard({ active }: { active: boolean }) {
  const blocker = useBlocker(active);
  useEffect(() => {
    if (!active) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [active]);

  if (blocker.state !== "blocked") return null;
  return (
    <Dialog title="Leave without saving?" onClose={() => blocker.reset()}>
      <p className="mt-1 text-muted">Your changes to this invoice will be lost.</p>
      <div className="mt-6 flex justify-end gap-3">
        <Button look="secondary" onClick={() => blocker.proceed()}>
          Leave
        </Button>
        <Button onClick={() => blocker.reset()}>Stay here</Button>
      </div>
    </Dialog>
  );
}

function NotReady({ invoice }: { invoice: Invoice }) {
  const retry = useRetry(invoice.id);
  const failed = invoice.status === "failed";
  return (
    <div className="mx-auto max-w-xl">
      <BackLink />
      <Card className="mt-3 p-6">
        <div className="mb-5 flex flex-wrap items-center gap-3">
          <h1 className="text-lg font-semibold break-words">{invoice.file.original_name}</h1>
          <StatusBadge status={invoice.status} />
        </div>
        <StepList invoice={invoice} />
        {failed && (
          <div className="mt-6 grid gap-4">
            <ErrorNotice>{retry.error?.message ?? invoice.error}</ErrorNotice>
            <Button busy={retry.isPending} onClick={() => retry.mutate()}>
              Retry
            </Button>
          </div>
        )}
      </Card>
    </div>
  );
}

function ReviewSkeleton(): ReactNode {
  return (
    <Loading label="Loading invoice">
      <Skeleton className="h-5 w-28" />
      <Skeleton className="mt-4 h-8 w-72 max-w-full" />
      <Skeleton className="mt-8 h-24" />
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Skeleton className="hidden h-[60dvh] lg:block" />
        <div className="grid gap-4">
          <Skeleton className="h-56" />
          <Skeleton className="h-40" />
        </div>
      </div>
    </Loading>
  );
}
