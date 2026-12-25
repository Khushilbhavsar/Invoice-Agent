import { expect, test } from "@playwright/test";

// One invoice from upload to approval, the way a person does it.
test("find a wrong tax amount, correct it and approve the invoice", async ({ page }) => {
  await page.goto("/upload");
  await page.getByRole("button", { name: "Try a sample invoice" }).click();
  await page.getByRole("link", { name: "Review invoice" }).click();
  await expect(page).toHaveURL(/\/invoices\//);
  const address = page.url();
  const number = await page.getByLabel("Invoice number", { exact: true }).inputValue();

  // The problem is explained, and a click on it leads to the field.
  const problem = page.getByRole("listitem").filter({ hasText: "GST amount is wrong" });
  await expect(problem.first()).toBeVisible();
  await problem.first().getByRole("button", { name: /^Go to/ }).click();
  await expect(page.locator("input:focus")).toHaveAttribute("aria-invalid", "true");

  // 18% of 10,000 is 1,800, so CGST and SGST are 900 each. The bill says 950 each.
  for (const field of ["items.0.cgst", "items.0.sgst", "totals.cgst", "totals.sgst"]) {
    await page.locator(`[id="field-${field}"]`).fill("900");
  }
  await page.getByLabel("Grand total").fill("11800");
  await expect(page.getByRole("button", { name: "Approve" })).toBeDisabled();
  await page.getByRole("button", { name: "Save and check again" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Your name").fill("Test Reviewer");
  await dialog.getByRole("button", { name: "Save and check again" }).click();
  await expect(page.getByText(/Solved: GST amount is wrong/)).toBeVisible();

  // Decide. The name is remembered. A reason is needed only if an error is still open.
  await page.getByRole("button", { name: "Approve" }).click();
  const reason = dialog.getByLabel(/Reason/);
  if (await reason.isVisible()) await reason.fill("Checked with the supplier");
  await dialog.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText(/^Approved by Test Reviewer on/)).toBeVisible();

  // Both actions are in the history of the invoice.
  await expect(page.getByText("Edited by Test Reviewer")).toBeVisible();
  await expect(page.getByText("Approved by Test Reviewer", { exact: true })).toBeVisible();

  // And the invoice can be found in History.
  await page.getByRole("link", { name: "History" }).first().click();
  await page.getByLabel("Search").fill(number);
  await page.getByLabel("Status").selectOption("approved");
  await expect(page.locator(`a[href="${new URL(address).pathname}"]`).first()).toBeVisible();
});
