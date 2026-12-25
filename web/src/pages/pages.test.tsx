import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { expect, test, vi } from "vitest";
import type { Invoice } from "../api/types";
import { invoice } from "../test-data";
import { DashboardPage } from "./DashboardPage";
import { HistoryPage } from "./HistoryPage";
import { ReviewPage } from "./ReviewPage";
import { UploadPage } from "./UploadPage";

type Reply = { status?: number; body: unknown };

/** Opens a page with a pretend server. Returns every request the page sends. */
function open(path: string, server: (method: string, url: string) => Reply | undefined) {
  const requests: { method: string; url: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", (url: string, options?: RequestInit) => {
    const method = options?.method ?? "GET";
    const body = typeof options?.body === "string" ? JSON.parse(options.body) : options?.body;
    requests.push({ method, url, body });
    const reply = server(method, url) ?? { body: [] };
    return Promise.resolve(Response.json(reply.body, { status: reply.status ?? 200 }));
  });
  const router = createMemoryRouter(
    [
      { path: "/", element: <DashboardPage /> },
      { path: "/upload", element: <UploadPage /> },
      { path: "/history", element: <HistoryPage /> },
      { path: "/invoices/:id", element: <ReviewPage /> },
    ],
    { initialEntries: [path] },
  );
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return requests;
}

const type = (label: string | RegExp, value: string, inside: HTMLElement = document.body) =>
  fireEvent.change(within(inside).getByLabelText(label), { target: { value } });
const click = (name: string | RegExp, inside: HTMLElement = document.body) =>
  fireEvent.click(within(inside).getByRole("button", { name }));

function review(reply: (method: string, url: string) => Reply | undefined = () => undefined) {
  return open("/invoices/a1", (method, url) =>
    reply(method, url) ?? (url === "/api/invoices/a1" ? { body: invoice } : undefined),
  );
}

test("a problem is explained in the summary and beside its field", async () => {
  review();
  expect(await screen.findByRole("heading", { name: "1 error" })).toBeVisible();
  expect(screen.getAllByText(/18% of ₹10,000.00 is ₹1,800.00/)).toHaveLength(2);
  click("Go to Item 1, CGST");
  expect(document.activeElement).toHaveAttribute("id", "field-items.0.cgst");
});

test("approving with an open error needs a name and a reason", async () => {
  const approved: Invoice = { ...invoice, status: "approved", version: 2, decided_by: "Asha" };
  const requests = review((method) => (method === "POST" ? { body: approved } : undefined));
  await screen.findByRole("heading", { name: "1 error" });
  click("Approve");
  const dialog = screen.getByRole("dialog");
  const button = within(dialog).getByRole("button", { name: "Approve" });
  type("Your name", "Asha", dialog);
  expect(button).toBeDisabled();
  type(/Reason/, "Supplier will send a credit note", dialog);
  fireEvent.click(button);

  expect(await screen.findByText("Approved by Asha")).toBeVisible();
  expect(requests.find((request) => request.method === "POST")).toMatchObject({
    url: "/api/invoices/a1/approve",
    body: { version: 1, name: "Asha", reason: "Supplier will send a credit note" },
  });
  expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
});

test("unsaved changes must be saved before a decision, and the result says what was solved", async () => {
  localStorage.setItem("invoice-agent:reviewer", "Asha");
  const fixed: Invoice = { ...invoice, version: 2, problems: [] };
  const requests = review((method) => (method === "PATCH" ? { body: fixed } : undefined));
  await screen.findByRole("heading", { name: "1 error" });
  type("Grand total", "11,800");
  expect(screen.getByRole("button", { name: "Approve" })).toBeDisabled();
  click("Save and check again");

  expect(await screen.findByText(/Solved: GST amount is wrong/)).toBeVisible();
  expect(requests.find((request) => request.method === "PATCH")).toMatchObject({
    body: { version: 1, name: "Asha", fields: { totals: { grand_total: 1_180_000 } } },
  });
});

test("text that is not an amount is never sent", async () => {
  const requests = review();
  await screen.findByRole("heading", { name: "1 error" });
  type("Grand total", "eleven");
  fireEvent.blur(screen.getByLabelText("Grand total"));
  click("Save and check again");
  expect(screen.getByText("Enter an amount such as 1,234.50")).toBeVisible();
  expect(requests.every((request) => request.method === "GET")).toBe(true);
});

test("when someone else changed the invoice first, the message offers a refresh", async () => {
  localStorage.setItem("invoice-agent:reviewer", "Asha");
  const conflict = { error: { code: "VERSION_CONFLICT", message: "Someone changed it first." } };
  review((method) => (method === "PATCH" ? { status: 409, body: conflict } : undefined));
  await screen.findByRole("heading", { name: "1 error" });
  type("Grand total", "11800");
  click("Save and check again");
  expect(await screen.findByText("Someone changed it first.")).toBeVisible();
  expect(screen.getByRole("button", { name: "Refresh" })).toBeVisible();
});

test("a file of the wrong type or size is refused before it is sent", async () => {
  const requests = open("/upload", () => undefined);
  const input = screen.getByLabelText("Invoice file");
  fireEvent.change(input, { target: { files: [new File(["MZ"], "setup.exe")] } });
  expect(screen.getByRole("alert")).toHaveTextContent("Only PDF, JPG and PNG files are accepted.");
  const big = new File([new Uint8Array(6 * 1024 * 1024)], "big.pdf");
  fireEvent.change(input, { target: { files: [big] } });
  expect(screen.getByRole("alert")).toHaveTextContent("over 5 MB");
  expect(requests.every((request) => request.method === "GET")).toBe(true);
});

test("history sends its filters, and the CSV link uses the same ones", async () => {
  const empty = { rows: [], total: 0, page: 1, page_size: 20 };
  const requests = open("/history?status=approved&page=2", () => ({ body: empty }));
  expect(await screen.findByText("No invoices match")).toBeVisible();
  type("Search", "KF-04");
  await waitFor(() =>
    expect(requests.at(-1)!.url).toBe("/api/invoices?status=approved&search=KF-04"),
  );
  expect(screen.getByRole("link", { name: "Export CSV" })).toHaveAttribute(
    "href",
    "/api/invoices/export.csv?status=approved&search=KF-04",
  );
});

test("the dashboard has a useful first screen and a retry after an error", async () => {
  const none: Reply = {
    body: {
      total_invoices: 0,
      pending: 0,
      flagged: 0,
      approved_gst: 0,
      gst_by_month: [],
      common_problems: [],
      recent: [],
    },
  };
  const down = { error: { code: "DATABASE_UNAVAILABLE", message: "The database cannot be reached." } };
  let calls = 0;
  open("/", () => (calls++ === 0 ? { status: 503, body: down } : none));
  expect(await screen.findByText("The database cannot be reached.")).toBeVisible();
  click("Retry");
  expect(await screen.findByText("Check your first invoice")).toBeVisible();
});
