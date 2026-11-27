import { expect, test } from "@playwright/test";

test("renders Flag Health Agent dashboard shell cleanly", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Flag Health Agent/i })).toBeVisible();
  await expect(page.getByText(/The model explains\. Code decides\. A human acts\./i)).toBeVisible();
  await expect(page.getByRole("button", { name: /Pre-launch Check/i })).toBeVisible();
});
