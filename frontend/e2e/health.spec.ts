import { expect, test } from "@playwright/test";

test("renders Flag Health Agent dashboard shell and connects to FastAPI backend", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });

  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Flag Health Agent/i })).toBeVisible();
  await expect(page.getByText(/The model explains\. Code decides\. A human acts\./i)).toBeVisible();
  await expect(page.getByRole("button", { name: /Pre-launch Check/i })).toBeVisible();
  await expect(page.getByText(/API Online \(Python 3\.13/i)).toBeVisible({ timeout: 15000 });
  expect(errors).toEqual([]);
});
