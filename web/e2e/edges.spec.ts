import { expect, test } from "@playwright/test";

// What the app does when things go wrong.

const API = /:5173\/api\//; // not the source folder src/api

/** A small real PDF with this many empty pages. */
function pdf(pages: number): Buffer {
  const kids = Array.from({ length: pages }, (_, index) => `${index + 3} 0 R`).join(" ");
  const parts = [
    "1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj",
    `2 0 obj<</Type/Pages/Count ${pages}/Kids[${kids}]>>endobj`,
    ...Array.from(
      { length: pages },
      (_, index) => `${index + 3} 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj`,
    ),
    "trailer<</Root 1 0 R>>",
  ];
  return Buffer.from(`%PDF-1.4\n${parts.join("\n")}\n%%EOF`);
}

const refused = [
  {
    title: "a program renamed to .pdf",
    file: { name: "invoice.pdf", buffer: Buffer.from("MZ\x90\x00 this is a program") },
    message: "This file is something else",
  },
  {
    title: "a 6 MB file",
    file: { name: "big.pdf", buffer: Buffer.alloc(6 * 1024 * 1024) },
    message: "over 5 MB",
  },
  {
    title: "an 11-page PDF",
    file: { name: "long.pdf", buffer: pdf(11) },
    message: "This PDF has 11 pages. The limit is 10.",
  },
];

for (const { title, file, message } of refused) {
  test(`${title} is refused with a clear message`, async ({ page }) => {
    await page.goto("/upload");
    await page
      .getByLabel("Invoice file")
      .setInputFiles({ ...file, mimeType: "application/pdf" });
    await expect(page.getByRole("alert")).toContainText(message);
    await expect(page).toHaveURL(/\/upload$/);
  });
}

test("when the server is stopped, every screen says so and Retry works", async ({ page }) => {
  await page.route(API, (route) => route.abort());
  for (const path of ["/", "/history", "/invoices/0123456789abcdef0123456789abcdef"]) {
    await page.goto(path);
    await expect(page.getByRole("alert")).toContainText("The server cannot be reached");
  }
  await page.goto("/history");
  await expect(page.getByRole("alert")).toBeVisible();
  await page.unroute(API);
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByRole("alert")).toBeHidden();
});

test("a slow answer shows a loading state first", async ({ page }) => {
  await page.route("**/api/dashboard", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 2_000));
    await route.continue();
  });
  await page.goto("/");
  await expect(page.getByRole("status").filter({ hasText: "Loading dashboard" })).toBeVisible();
  await expect(page.getByText("Total invoices").or(page.getByText("Check your first"))).toBeVisible();
});

test("an invoice that does not exist has a clear message", async ({ page }) => {
  await page.goto("/invoices/0123456789abcdef0123456789abcdef");
  await expect(page.getByRole("alert")).toContainText(/not (be )?found|does not exist/i);
});
