import { useAudit } from "../api/hooks";
import type { AuditEntry } from "../api/types";
import { dateTime } from "../lib/format";
import { fieldKind, fieldLabel, toText } from "../lib/invoiceForm";
import { Card, ErrorState, Loading, Skeleton } from "./ui";

const ACTIONS: Record<AuditEntry["action"], string> = {
  uploaded: "Invoice uploaded",
  retried: "Reading tried again",
  edited: "Edited",
  approved: "Approved",
  rejected: "Rejected",
};

export function AuditHistory({ id }: { id: string }) {
  const audit = useAudit(id);
  return (
    <Card className="p-5">
      <h2 className="mb-4 text-base font-semibold">History of this invoice</h2>
      {audit.isPending && (
        <Loading label="Loading history">
          <div className="grid gap-4">
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
          </div>
        </Loading>
      )}
      {audit.isError && <ErrorState error={audit.error} onRetry={() => void audit.refetch()} />}
      {audit.data && (
        <ol className="grid gap-5">
          {audit.data.toReversed().map((entry) => (
            <li key={entry.time + entry.action} className="border-l-2 border-line pl-4">
              <p>
                <span className="font-medium">{ACTIONS[entry.action]}</span>
                {entry.name && ` by ${entry.name}`}
              </p>
              <p className="text-muted">{dateTime(entry.time)}</p>
              {entry.reason && <p className="mt-1 break-words">Reason: {entry.reason}</p>}
              {entry.action === "edited" && (
                <ul className="mt-2 grid gap-1">
                  {entry.changes.map((change) => (
                    <li key={change.field} className="break-words">
                      <span className="text-muted">{fieldLabel(change.field)}:</span>{" "}
                      {show(change.field, change.before)} <span aria-label="changed to">→</span>{" "}
                      {show(change.field, change.after)}
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}

function show(field: string, value: unknown): string {
  const kind = fieldKind(field);
  const text = toText(kind, value);
  if (!text) return "empty";
  if (kind === "money") return `₹${text}`;
  return kind === "rate" ? `${text}%` : text;
}
