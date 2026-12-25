import {
  Ban,
  CircleAlert,
  CircleCheck,
  CircleX,
  Clock,
  LoaderCircle,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";
import type { Status } from "../api/types";
import { countProblems } from "../lib/format";

const BADGE =
  "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap";

export const STATUS_LABELS: Record<Status, string> = {
  processing: "Reading",
  needs_review: "Needs review",
  approved: "Approved",
  rejected: "Rejected",
  failed: "Failed",
};

const STATUS_LOOKS: Record<Status, [LucideIcon, string]> = {
  processing: [LoaderCircle, "bg-canvas text-muted"],
  needs_review: [Clock, "bg-accent-soft text-accent-dark"],
  approved: [CircleCheck, "bg-approved-soft text-approved"],
  rejected: [Ban, "bg-canvas text-muted"],
  failed: [CircleX, "bg-error-soft text-error"],
};

export function StatusBadge({ status }: { status: Status }) {
  const [Icon, look] = STATUS_LOOKS[status];
  return (
    <span className={`${BADGE} ${look}`}>
      <Icon className={`size-3.5 ${status === "processing" ? "animate-spin" : ""}`} aria-hidden />
      {STATUS_LABELS[status]}
    </span>
  );
}

export function SampleBadge() {
  return <span className={`${BADGE} border border-line bg-surface text-muted`}>Sample data</span>;
}

export function ProblemCount({ errors, warnings }: { errors: number; warnings: number }) {
  if (!errors && !warnings) return <span className="text-muted">None</span>;
  const Icon = errors ? CircleAlert : TriangleAlert;
  return (
    <span
      className={`inline-flex items-center gap-1.5 font-medium whitespace-nowrap ${
        errors ? "text-error" : "text-warning"
      }`}
    >
      <Icon className="size-4 shrink-0" aria-hidden />
      {countProblems(errors, warnings)}
    </span>
  );
}
