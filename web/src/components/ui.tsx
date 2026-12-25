import { CircleAlert, LoaderCircle, type LucideIcon } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";

type Look = "primary" | "secondary" | "quiet";

const LOOKS: Record<Look, string> = {
  primary: "bg-accent text-white hover:bg-accent-dark",
  secondary: "border border-line bg-surface text-ink shadow-card hover:bg-canvas",
  quiet: "text-accent hover:bg-accent-soft",
};

/** The look of a button, also used for links that should look like buttons. */
export function buttonStyle(look: Look = "primary"): string {
  return (
    "inline-flex h-10 items-center justify-center gap-2 rounded-lg px-4 font-medium " +
    "whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-50 " +
    LOOKS[look]
  );
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  look?: Look;
  busy?: boolean;
}

export function Button({ look, busy, disabled, children, className = "", ...rest }: ButtonProps) {
  return (
    <button
      type="button"
      {...rest}
      disabled={disabled || busy}
      className={`${buttonStyle(look)} ${className}`}
    >
      {busy && <LoaderCircle className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-xl border border-line bg-surface shadow-card ${className}`}>
      {children}
    </section>
  );
}

export function PageHeader({
  title,
  about,
  children,
}: {
  title: string;
  about?: string;
  children?: ReactNode;
}) {
  return (
    <header className="mb-6 flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {about && <p className="mt-1 text-muted">{about}</p>}
      </div>
      {children}
    </header>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden className={`animate-pulse rounded-md bg-line ${className}`} />;
}

/** Wraps skeletons, so that screen readers hear one short sentence and not a list of boxes. */
export function Loading({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="status">
      <span className="sr-only">{label}</span>
      {children}
    </div>
  );
}

export function EmptyState({
  icon: Icon,
  title,
  children,
  action,
}: {
  icon: LucideIcon;
  title: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center px-6 py-14 text-center">
      <span className="mb-4 grid size-12 place-items-center rounded-full bg-accent-soft">
        <Icon className="size-6 text-accent" aria-hidden />
      </span>
      <h2 className="text-base font-semibold">{title}</h2>
      <p className="mt-1 max-w-sm text-muted">{children}</p>
      {action && <div className="mt-6">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: Error; onRetry: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-center px-6 py-14 text-center">
      <span className="mb-4 grid size-12 place-items-center rounded-full bg-error-soft">
        <CircleAlert className="size-6 text-error" aria-hidden />
      </span>
      <h2 className="text-base font-semibold">This could not be loaded</h2>
      <p className="mt-1 max-w-sm text-muted">{error.message}</p>
      <Button look="secondary" className="mt-6" onClick={onRetry}>
        Retry
      </Button>
    </div>
  );
}

export function ErrorNotice({ children }: { children: ReactNode }) {
  return (
    <div
      role="alert"
      className="flex items-start gap-3 rounded-lg border border-error-line bg-error-soft px-4 py-3"
    >
      <CircleAlert className="mt-0.5 size-4 shrink-0 text-error" aria-hidden />
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}
