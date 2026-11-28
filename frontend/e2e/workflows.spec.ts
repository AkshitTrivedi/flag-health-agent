import { expect, test } from "@playwright/test";

test("executes full Flag Health Agent lifecycle flows against live FastAPI backend", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(err.message));
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });

  await page.goto("/");

  // 1. Header health & auto-loaded Scene 1 (Broken Signup Flow)
  await expect(page.getByText(/API Online \(Python 3\.13/i)).toBeVisible({ timeout: 15000 });
  await expect(page.getByText(/Flagsmith (Fixture Mode|Connected)/i)).toBeVisible();
  await expect(page.getByText(/READY TO LAUNCH: NO \(3 blockers\)/i)).toBeVisible({
    timeout: 15000,
  });

  // 2. Human-in-the-loop Dry-Run Approve flow & audit trail
  await page.getByRole("button", { name: /^Approve$/i }).first().click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await expect(dialog.getByText(/Dry-Run Preview/i)).toBeVisible();
  await dialog.getByRole("button", { name: /Confirm Approve/i }).click();
  await expect(dialog).not.toBeVisible({ timeout: 10000 });
  await expect(page.getByText("approved_dry_run").first()).toBeVisible();

  // 3. Switch Demo Scene to Scene 3 Clean Ready (still auto_started: false)
  await page.getByLabel(/Demo Scene/i).selectOption("clean-ready");
  await expect(
    page.getByText(/READY TO LAUNCH: YES.*auto_started: false/i)
  ).toBeVisible({ timeout: 15000 });

  // 4. Switch to Post-launch Results (Inconclusive + SRM)
  await page.getByRole("button", { name: /Post-launch Results/i }).click();
  await expect(page.getByText("DO_NOT_SHIP", { exact: true }).first()).toBeVisible({
    timeout: 20000,
  });

  await page.getByLabel(/Demo Scene/i).selectOption("results-srm");
  await expect(page.getByText("INVALID_SRM", { exact: true }).first()).toBeVisible({
    timeout: 20000,
  });
  await expect(page.getByText(/Sample Ratio Mismatch \(SRM\) detected/i).first()).toBeVisible();

  // 5. Switch to Stale Flags and confirm active experiment protection & zero horizontal clipping
  await page.getByRole("button", { name: /^Stale Flags$/i }).click();
  await expect(page.getByText("legacy_promo_banner", { exact: true }).first()).toBeVisible({
    timeout: 20000,
  });
  await expect(page.getByText("unused_dark_beta", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("STALE_100_PCT", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("DEAD_UNREFERENCED", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("ACTIVE_EXPERIMENT", { exact: true }).first()).toBeVisible();
  const hasTableOverflow = await page.locator("table").evaluate((el) => {
    const parent = el.parentElement;
    return parent ? parent.scrollWidth > parent.clientWidth + 2 : false;
  });
  expect(hasTableOverflow).toBe(false);

  // 6. Verify Chat panel routes back cleanly using live/fallback router + Verifier badge
  const chatInput = page.getByLabel(/Ask Flag Health Agent/i);
  await chatInput.fill("Check my signup-button-test experiment before launch");
  await page.getByRole("button", { name: /Ask Agent/i }).click();
  await expect(page.getByText(/prelaunch_checker/i).first()).toBeVisible({ timeout: 25000 });
  await expect(page.getByText(/^(Verified|Unverified)/i).first()).toBeVisible();

  // 7. Navigate to /presentation deck, step through slides, and return to live app
  await page.getByRole("link", { name: /^Presentation$/i }).click();
  await expect(page).toHaveURL(/\/presentation$/);
  await expect(page.getByText("1 / 7")).toBeVisible();
  await page.getByRole("button", { name: /Next slide/i }).click();
  await expect(page.getByText("2 / 7")).toBeVisible();
  await page.keyboard.press("End");
  await expect(page.getByText("7 / 7")).toBeVisible();
  await page.getByRole("link", { name: /Open Live Demo/i }).click();
  await expect(page).toHaveURL(/\/$/);

  expect(errors).toEqual([]);
});
