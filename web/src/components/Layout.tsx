import { FileCheck2, History, LayoutDashboard, Upload } from "lucide-react";
import { NavLink, Outlet, ScrollRestoration } from "react-router";

const LINKS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/upload", label: "Upload", icon: Upload },
  { to: "/history", label: "History", icon: History },
];

/** A sidebar on large screens, and a bar at the bottom on phones. */
export function Layout() {
  return (
    <div className="min-h-dvh lg:pl-60">
      <a
        href="#main"
        className="sr-only z-50 rounded-lg bg-surface px-4 py-2 focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        Skip to content
      </a>

      <aside className="fixed inset-y-0 left-0 hidden w-60 flex-col border-r border-line bg-surface p-4 lg:flex">
        <Brand />
        <nav aria-label="Main" className="mt-8 grid gap-1">
          {LINKS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex h-10 items-center gap-3 rounded-lg px-3 font-medium transition-colors ${
                  isActive ? "bg-accent-soft text-accent-dark" : "text-muted hover:bg-canvas"
                }`
              }
            >
              <Icon className="size-5" aria-hidden />
              {label}
            </NavLink>
          ))}
        </nav>
        <p className="mt-auto px-3 text-xs leading-relaxed text-muted">
          The AI reads. Plain code checks. You decide.
        </p>
      </aside>

      <header className="border-b border-line bg-surface px-4 py-3 lg:hidden">
        <Brand />
      </header>

      <main id="main" className="mx-auto max-w-7xl px-4 pt-6 pb-28 sm:px-6 lg:px-8 lg:py-8">
        <Outlet />
      </main>

      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-20 grid h-16 grid-cols-3 border-t border-line bg-surface lg:hidden"
      >
        {LINKS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              `flex flex-col items-center justify-center gap-1 text-xs font-medium -outline-offset-2 ${
                isActive ? "text-accent" : "text-muted"
              }`
            }
          >
            <Icon className="size-5" aria-hidden />
            {label}
          </NavLink>
        ))}
      </nav>
      <ScrollRestoration />
    </div>
  );
}

function Brand() {
  return (
    <div className="flex items-center gap-2.5 lg:px-2 lg:pt-1">
      <span className="grid size-8 place-items-center rounded-lg bg-accent">
        <FileCheck2 className="size-5 text-white" aria-hidden />
      </span>
      <span className="text-base font-semibold tracking-tight">Invoice Agent</span>
    </div>
  );
}
