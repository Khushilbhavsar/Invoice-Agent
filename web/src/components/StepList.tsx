import { CircleCheck, CircleDashed, CircleX, LoaderCircle, UserRound } from "lucide-react";
import type { Invoice, Step } from "../api/types";

const LABELS: Record<string, [title: string, waiting: string]> = {
  check_file: ["Check the file", "Type, size and pages"],
  read_invoice: ["Read the invoice", "The AI copies the printed fields"],
  self_check: ["Compare the numbers", "Reads once more if they do not agree"],
  check_gst: ["Check the GST", "GSTIN, rates, tax and totals"],
  check_duplicates: ["Look for duplicates", "Compared with your saved invoices"],
  human_review: ["Your review", "Nothing is approved without you"],
};

export function StepList({ invoice }: { invoice: Invoice }) {
  return (
    <ol aria-live="polite">
      {invoice.steps.map((step, index) => {
        const yourTurn = step.key === "human_review" && invoice.status === "needs_review";
        const [title, waiting] = LABELS[step.key] ?? [step.key, ""];
        const last = index === invoice.steps.length - 1;
        return (
          <li key={step.key} className="flex gap-4">
            <div className="flex flex-col items-center">
              <StepIcon step={step} yourTurn={yourTurn} />
              {!last && <span className="my-1 w-px flex-1 bg-line" aria-hidden />}
            </div>
            <div className={last ? "" : "pb-5"}>
              <p className={`font-medium ${step.status === "waiting" && !yourTurn ? "text-muted" : ""}`}>
                {title}
              </p>
              <p className={step.status === "failed" ? "text-error" : "text-muted"}>
                {yourTurn ? "Ready for you" : (step.message ?? waiting)}
              </p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

function StepIcon({ step, yourTurn }: { step: Step; yourTurn: boolean }) {
  if (yourTurn) return <UserRound className="size-6 text-accent" aria-label="Waiting for you" />;
  switch (step.status) {
    case "running":
      return <LoaderCircle className="size-6 animate-spin text-accent" aria-label="Running" />;
    case "done":
      return <CircleCheck className="size-6 text-accent" aria-label="Done" />;
    case "failed":
      return <CircleX className="size-6 text-error" aria-label="Failed" />;
    default:
      return <CircleDashed className="size-6 text-line-strong" aria-label="Waiting" />;
  }
}
