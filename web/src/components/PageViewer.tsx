import { ChevronLeft, ChevronRight, ZoomIn, ZoomOut, type LucideIcon } from "lucide-react";
import { useEffect, useState } from "react";
import type { Invoice } from "../api/types";
import { Button, Card, Skeleton } from "./ui";

const ZOOMS = [100, 125, 150, 200, 250, 300];

/** The invoice itself, as pictures of its pages. */
export function PageViewer({ invoice }: { invoice: Invoice }) {
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(0);
  const pages = invoice.file.pages;
  return (
    <Card className="flex h-[70dvh] flex-col overflow-hidden lg:h-[calc(100dvh-13rem)] lg:min-h-96">
      <div className="flex items-center justify-between gap-2 border-b border-line px-3 py-2">
        <div className="flex items-center gap-1">
          <IconButton
            label="Previous page"
            icon={ChevronLeft}
            disabled={page === 1}
            onClick={() => setPage(page - 1)}
          />
          <span className="amount text-muted">
            Page {page} of {pages}
          </span>
          <IconButton
            label="Next page"
            icon={ChevronRight}
            disabled={page === pages}
            onClick={() => setPage(page + 1)}
          />
        </div>
        <div className="flex items-center gap-1">
          <IconButton
            label="Zoom out"
            icon={ZoomOut}
            disabled={zoom === 0}
            onClick={() => setZoom(zoom - 1)}
          />
          <span className="amount w-11 text-center text-muted" aria-live="polite">
            {ZOOMS[zoom]}%
          </span>
          <IconButton
            label="Zoom in"
            icon={ZoomIn}
            disabled={zoom === ZOOMS.length - 1}
            onClick={() => setZoom(zoom + 1)}
          />
        </div>
      </div>
      {/* tabIndex lets the keyboard scroll the enlarged page. */}
      <div
        tabIndex={0}
        role="region"
        aria-label="Invoice page"
        className="flex-1 overflow-auto bg-canvas p-3 -outline-offset-2"
      >
        <PagePicture
          key={page}
          src={`/api/invoices/${invoice.id}/pages/${page}`}
          alt={`Page ${page} of ${invoice.file.original_name}`}
          width={ZOOMS[zoom]!}
        />
      </div>
    </Card>
  );
}

function PagePicture({ src, alt, width }: { src: string; alt: string; width: number }) {
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  const [attempt, setAttempt] = useState(0);

  // Never leave the person looking at a grey box. After a while, offer Retry.
  useEffect(() => {
    if (state !== "loading") return;
    const timer = setTimeout(() => setState("failed"), 15_000);
    return () => clearTimeout(timer);
  }, [state]);

  if (state === "failed") {
    return (
      <div role="alert" className="grid h-full place-content-center justify-items-center gap-4">
        <p className="text-muted">The page could not be shown.</p>
        <Button
          look="secondary"
          onClick={() => {
            setAttempt(attempt + 1);
            setState("loading");
          }}
        >
          Retry
        </Button>
      </div>
    );
  }
  return (
    <>
      {state === "loading" && <Skeleton className="aspect-[1/1.41] w-full" />}
      <img
        key={attempt}
        src={src}
        alt={alt}
        onLoad={() => setState("ready")}
        onError={() => setState("failed")}
        style={{ width: `${width}%` }}
        className={`max-w-none border border-line bg-surface ${state === "ready" ? "" : "hidden"}`}
      />
    </>
  );
}

function IconButton({
  label,
  icon: Icon,
  ...rest
}: {
  label: string;
  icon: LucideIcon;
  disabled: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      {...rest}
      className="grid size-9 place-items-center rounded-lg text-ink transition-colors hover:bg-canvas disabled:text-line-strong disabled:opacity-50"
    >
      <Icon className="size-5" aria-hidden />
    </button>
  );
}
