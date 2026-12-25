import { CloudUpload, FlaskConical } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { useHealth, useInvoice, useRetry, useRunSample, useSamples, useUpload } from "../api/hooks";
import type { Invoice } from "../api/types";
import { SampleBadge } from "../components/badges";
import { StepList } from "../components/StepList";
import {
  Button,
  buttonStyle,
  Card,
  ErrorNotice,
  ErrorState,
  Loading,
  PageHeader,
  Skeleton,
} from "../components/ui";
import { countProblems } from "../lib/format";
import { problemTitle } from "../lib/problems";

const MAX_BYTES = 5 * 1024 * 1024;
const DEMO_SAMPLE = "06-wrong-tax";

/** A quick first look, so an obvious mistake is caught at once. The server checks everything. */
function quickCheck(file: File): string | null {
  if (!/\.(pdf|jpe?g|png)$/i.test(file.name)) return "Only PDF, JPG and PNG files are accepted.";
  if (file.size > MAX_BYTES) return "This file is over 5 MB. Upload a smaller one.";
  return null;
}

export function UploadPage() {
  // The invoice ID is in the address, so refreshing the page keeps the progress on screen.
  const [params, setParams] = useSearchParams();
  const current = params.get("invoice") ?? "";
  const show = (id: string) => {
    setParams({ invoice: id });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const upload = useUpload();
  const sample = useRunSample();
  const [problem, setProblem] = useState<string | null>(null);
  const busy = upload.isPending || sample.isPending;
  const message = problem ?? upload.error?.message ?? sample.error?.message;

  const start = () => {
    setProblem(null);
    upload.reset();
    sample.reset();
  };
  const sendFile = (file: File) => {
    start();
    const wrong = quickCheck(file);
    if (wrong) setProblem(wrong);
    else upload.mutate(file, { onSuccess: ({ id }) => show(id) });
  };
  const runSample = (name: string) => {
    start();
    sample.mutate(name, { onSuccess: ({ id }) => show(id) });
  };

  return (
    <>
      <PageHeader title="Upload" about="Add a supplier bill and watch the agent check it." />
      <div className="grid items-start gap-6 lg:grid-cols-[3fr_2fr]">
        <div className="grid gap-6">
          <Card className="p-6">
            <DropZone busy={busy} onFile={sendFile} onSeveral={() => {
              start();
              setProblem("Please upload one invoice at a time.");
            }} />
            {message && (
              <div className="mt-4">
                <ErrorNotice>{message}</ErrorNotice>
              </div>
            )}
          </Card>
          <Samples busy={busy} onRun={runSample} />
        </div>
        {/* On phones the live steps come first, so they are on screen while the agent works. */}
        <Card className={`p-6 ${current ? "order-first lg:order-none" : ""}`}>
          {current ? <Progress id={current} /> : <HowItWorks />}
        </Card>
      </div>
    </>
  );
}

function DropZone({
  busy,
  onFile,
  onSeveral,
}: {
  busy: boolean;
  onFile: (file: File) => void;
  onSeveral: () => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const health = useHealth();

  const drop = (event: DragEvent) => {
    event.preventDefault();
    setOver(false);
    if (busy) return;
    const files = event.dataTransfer.files;
    if (files.length > 1) onSeveral();
    else if (files[0]) onFile(files[0]);
  };

  return (
    <div
      onDragOver={(event) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
      className={`flex flex-col items-center rounded-xl border-2 border-dashed px-6 py-12 text-center transition-colors ${
        over ? "border-accent bg-accent-soft" : "border-line"
      }`}
    >
      <CloudUpload className="size-10 text-accent" strokeWidth={1.5} aria-hidden />
      <p className="mt-4 text-base font-semibold">Drop an invoice here</p>
      <p className="mt-1 text-muted">PDF, JPG or PNG, up to 5 MB and 10 pages</p>
      <input
        ref={input}
        type="file"
        accept=".pdf,.jpg,.jpeg,.png"
        className="hidden"
        aria-label="Invoice file"
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) onFile(file);
          event.target.value = ""; // so the same file can be chosen again
        }}
      />
      <Button className="mt-6" busy={busy} onClick={() => input.current?.click()}>
        {busy ? "Sending" : "Choose a file"}
      </Button>
      {health.data?.ai === "sample_mode" && (
        <p className="mt-4 max-w-sm text-muted">
          Sample mode is on because there is no AI key. Only the sample invoices can be read.
        </p>
      )}
    </div>
  );
}

function Samples({ busy, onRun }: { busy: boolean; onRun: (name: string) => void }) {
  const samples = useSamples();
  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-line p-6">
        <div>
          <h2 className="text-base font-semibold">No invoice at hand?</h2>
          <p className="mt-1 text-muted">These are invented bills, some with mistakes on purpose.</p>
        </div>
        <Button look="secondary" disabled={busy} onClick={() => onRun(DEMO_SAMPLE)}>
          <FlaskConical className="size-4 text-accent" aria-hidden />
          Try a sample invoice
        </Button>
      </div>
      {samples.isPending && (
        <Loading label="Loading samples">
          <div className="grid gap-4 p-6">
            {[1, 2, 3, 4].map((row) => (
              <Skeleton key={row} className="h-5" />
            ))}
          </div>
        </Loading>
      )}
      {samples.isError && (
        <ErrorState error={samples.error} onRetry={() => void samples.refetch()} />
      )}
      {samples.data && (
        <ul className="divide-y divide-line">
          {samples.data.map((sample) => (
            <li key={sample.name}>
              <button
                type="button"
                disabled={busy}
                onClick={() => onRun(sample.name)}
                className="flex w-full items-center justify-between gap-4 px-6 py-3 text-left -outline-offset-2 transition-colors hover:bg-canvas disabled:opacity-50"
              >
                <span className="min-w-0">
                  <span className="block font-medium">{sample.title}</span>
                  <span className="block text-muted">
                    {sample.expected_problems.map(problemTitle).join(", ") || "No problems expected"}
                  </span>
                </span>
                <span className="font-medium text-accent">Run</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function HowItWorks() {
  const steps = [
    ["The AI reads", "It copies the printed fields and never does any maths."],
    ["Plain code checks", "GST rules and duplicate search give the same result every time."],
    ["You decide", "Nothing is approved until you approve it."],
  ];
  return (
    <>
      <h2 className="text-base font-semibold">What happens next</h2>
      <ol className="mt-5 grid gap-5">
        {steps.map(([title, text], index) => (
          <li key={title} className="flex gap-4">
            <span className="grid size-7 shrink-0 place-items-center rounded-full bg-accent-soft text-xs font-semibold text-accent-dark">
              {index + 1}
            </span>
            <div>
              <p className="font-medium">{title}</p>
              <p className="text-muted">{text}</p>
            </div>
          </li>
        ))}
      </ol>
    </>
  );
}

function Progress({ id }: { id: string }) {
  const invoice = useInvoice(id);
  if (invoice.isPending) {
    return (
      <Loading label="Loading progress">
        <div className="grid gap-6">
          {[1, 2, 3, 4, 5, 6].map((row) => (
            <Skeleton key={row} className="h-9" />
          ))}
        </div>
      </Loading>
    );
  }
  if (!invoice.data) {
    return <ErrorState error={invoice.error!} onRetry={() => void invoice.refetch()} />;
  }
  return (
    <>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
        <h2 className="min-w-0 text-base font-semibold break-words">
          {invoice.data.file.original_name}
        </h2>
        {invoice.data.source === "sample" && <SampleBadge />}
      </div>
      <StepList invoice={invoice.data} />
      {invoice.isError && (
        <div className="mt-5">
          <ErrorNotice>{invoice.error.message}</ErrorNotice>
        </div>
      )}
      <Outcome invoice={invoice.data} />
    </>
  );
}

function Outcome({ invoice }: { invoice: Invoice }) {
  const retry = useRetry(invoice.id);
  if (invoice.status === "processing") return null;
  if (invoice.status === "failed") {
    return (
      <div className="mt-6 grid gap-4 border-t border-line pt-5">
        <ErrorNotice>{retry.error?.message ?? invoice.error}</ErrorNotice>
        <Button busy={retry.isPending} onClick={() => retry.mutate()}>
          Retry
        </Button>
      </div>
    );
  }
  const errors = invoice.problems.filter((problem) => problem.severity === "error").length;
  return (
    <div className="mt-6 border-t border-line pt-5">
      <p className="mb-4 font-medium">
        {invoice.problems.length
          ? `${countProblems(errors, invoice.problems.length - errors)} to look at.`
          : "No problems found."}
      </p>
      <Link to={`/invoices/${invoice.id}`} className={`${buttonStyle()} w-full`}>
        Review invoice
      </Link>
    </div>
  );
}
