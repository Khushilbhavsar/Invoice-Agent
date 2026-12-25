import { useState, type FormEvent } from "react";
import { savedReviewer, saveReviewer } from "../lib/reviewer";
import { Dialog } from "./Dialog";
import { Button, ErrorNotice } from "./ui";

export type Decision = "approve" | "reject" | "save";

const TEXT: Record<Decision, { title: string; about: string; button: string }> = {
  approve: {
    title: "Approve this invoice?",
    about: "Your name and the time are saved in the history. This cannot be undone.",
    button: "Approve",
  },
  reject: {
    title: "Reject this invoice?",
    about: "It stays in the history, and a corrected copy can be uploaded. This cannot be undone.",
    button: "Reject",
  },
  save: {
    title: "Who is making this change?",
    about: "Every change is saved in the history with a name.",
    button: "Save and check again",
  },
};

const INPUT =
  "mt-1.5 w-full rounded-lg border border-line-strong bg-surface px-3 py-2 focus:border-accent";

export function DecisionDialog({
  decision,
  openErrors,
  busy,
  problem,
  onSubmit,
  onClose,
}: {
  decision: Decision;
  openErrors: number;
  busy: boolean;
  problem?: string;
  onSubmit: (name: string, reason?: string) => void;
  onClose: () => void;
}) {
  const [name, setName] = useState(savedReviewer);
  const [reason, setReason] = useState("");
  const text = TEXT[decision];
  const askReason = decision === "reject" || (decision === "approve" && openErrors > 0);
  const ready = name.trim() !== "" && (!askReason || reason.trim().length >= 3);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!ready || busy) return;
    saveReviewer(name.trim());
    onSubmit(name.trim(), askReason ? reason.trim() : undefined);
  };

  return (
    <Dialog title={text.title} onClose={onClose}>
      <p className="mt-1 text-muted">{text.about}</p>
      <form onSubmit={submit} className="mt-5 grid gap-4">
        <label className="font-medium">
          Your name
          <input
            className={INPUT}
            value={name}
            onChange={(event) => setName(event.target.value)}
            maxLength={80}
            autoComplete="name"
            autoFocus={name === ""}
            required
          />
        </label>
        {askReason && (
          <label className="font-medium">
            {decision === "approve"
              ? `Reason for approving with ${openErrors} open ${openErrors === 1 ? "error" : "errors"}`
              : "Reason for rejecting"}
            <textarea
              className={INPUT}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              rows={3}
              maxLength={500}
              autoFocus={name !== ""}
              required
            />
          </label>
        )}
        {problem && <ErrorNotice>{problem}</ErrorNotice>}
        <div className="mt-1 flex justify-end gap-3">
          <Button look="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" busy={busy} disabled={!ready}>
            {text.button}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
