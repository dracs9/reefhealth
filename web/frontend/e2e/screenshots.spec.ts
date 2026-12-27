/**
 * Definition-of-done flow + layout screenshots at 1440 and 390 px.
 *
 *   landing → sign up → upload a WAV → stepper → full report
 *
 * Needs the stack running and a WAV to upload (E2E_WAV, default: the first
 * seed-pool file). Screenshots land in e2e/__screenshots__/<project>/.
 */
import fs from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

const REPO = path.resolve(__dirname, "../../..");
const WAV =
  process.env.E2E_WAV ??
  (() => {
    const dir = path.join(REPO, "datasets", "seed_pool");
    const f = fs.existsSync(dir) ? fs.readdirSync(dir).find((n) => n.endsWith(".wav")) : undefined;
    return f ? path.join(dir, f) : "";
  })();

async function shot(page: Page, name: string) {
  const project = test.info().project.name;
  // No horizontal page scroll at any width.
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow, `${name} overflows horizontally by ${overflow}px`).toBeLessThanOrEqual(0);
  await page.screenshot({ path: `e2e/__screenshots__/${project}/${name}.png`, fullPage: true });
}

test("landing, auth pages and methodology render", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Listen to the reef." })).toBeVisible();
  await expect(page.getByText("Real output for a")).toBeVisible();
  await shot(page, "01-landing");
  await page.goto("/login");
  await shot(page, "02-login");
  await page.goto("/signup");
  await shot(page, "03-signup");
  await page.goto("/methodology");
  await shot(page, "04-methodology");
  await page.goto("/dev/ui");
  await shot(page, "05-dev-ui");
});

async function loginDemo(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill("demo@example.org");
  await page.getByLabel("Password").fill("reefdemo2026");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL("**/app");
}

test("sites list, compare and site trends (seeded demo account)", async ({ page }) => {
  await loginDemo(page);
  await page.goto("/app/sites");
  await expect(page.getByRole("heading", { name: "Compare sites" })).toBeVisible();
  await expect(page.getByRole("img", { name: /Last \d+ Health Scores/ }).first()).toBeVisible();
  await page.waitForTimeout(300);
  await shot(page, "11-sites");

  await page.getByRole("link", { name: /Spermonde/ }).first().click();
  await expect(page.getByRole("heading", { name: "Health Score over time" })).toBeVisible();
  await expect(page.locator(".recharts-line-curve").first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Condition by month" })).toBeVisible();
  await page.getByRole("radio", { name: "LF noise" }).click();
  await expect(page.getByText("Low-frequency noise (<500 Hz)")).toBeVisible();
  await expect(page.locator(".leaflet-container")).toBeVisible();
  await page.waitForTimeout(800); // map tiles
  await shot(page, "12-site-detail");
});

test("full-model report (seeded demo account)", async ({ page }) => {
  await loginDemo(page);
  await expect(page.getByText("Recent analyses")).toBeVisible();
  const fullRow = page.locator("tr", { hasText: "Full ·" }).first();
  test.skip((await fullRow.count()) === 0, "no Full-model analysis in the demo account");
  await fullRow.getByRole("link").click();
  await expect(page.getByText("Validated detector · 0.85 balanced accuracy")).toBeVisible();
  await expect(page.getByText("Outside the health model's training range")).toBeVisible();
  await page.waitForTimeout(400);
  await shot(page, "10-report-full");
});

test("sign up → upload → report", async ({ page }) => {
  test.skip(!WAV, "no WAV available for upload (set E2E_WAV)");
  const started = Date.now();
  const email = `e2e-${test.info().project.name}-${Date.now()}@example.org`;

  await page.goto("/");
  await page.getByRole("link", { name: "Analyze a recording" }).click();
  await page.getByLabel("Name").fill("E2E Tester");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("correct horse battery staple");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create account" }).click();
  await page.waitForURL("**/app");
  await expect(page.getByText("Analyze your first recording")).toBeVisible();
  await shot(page, "06-overview-empty");

  await page.goto("/app/upload");
  await page.getByLabel("Recording file").setInputFiles(WAV);
  await page.getByRole("combobox", { name: /^Site/ }).selectOption("__new__");
  await page.getByLabel("Site name").fill("E2E house reef");
  await page.getByLabel("Depth (m)").fill("6");
  await shot(page, "07-upload");
  await page.getByRole("button", { name: "Upload and analyze" }).click();

  await page.waitForURL("**/app/analyses/**");
  await expect(page.getByRole("heading", { name: "Reef condition estimate" })).toBeVisible({ timeout: 120_000 });
  await expect(page.getByText("Experimental estimate — not a validated health measurement.")).toBeVisible();
  await expect(page.getByRole("img", { name: /Mel spectrogram/ })).toBeVisible();
  await page.locator('[role="option"]').nth(2).click();
  await expect(page.getByRole("button", { name: "Play this segment" })).toBeVisible();
  await page.waitForTimeout(400); // spectrogram blob fade-in
  await shot(page, "08-report");
  console.log(`signup → report in ${((Date.now() - started) / 1000).toFixed(1)} s`);

  // --- exports ---
  const csv = page.waitForEvent("download");
  await page.getByRole("button", { name: "CSV" }).click();
  expect((await csv).suggestedFilename()).toMatch(/\.csv$/);

  const pdfDownload = page.waitForEvent("download", { timeout: 20_000 }).catch(() => null);
  await page.getByRole("button", { name: "PDF" }).click();
  const pdf = await Promise.race([
    pdfDownload,
    page.getByText(/PDF export isn.t available/).waitFor({ timeout: 20_000 }).then(() => "unavailable" as const),
  ]);
  // Docker/Linux: a real PDF. Native Windows without GTK: the explanatory 503.
  if (pdf && pdf !== "unavailable") expect(pdf.suggestedFilename()).toMatch(/\.pdf$/);

  // --- share link, opened logged out ---
  const reportUrl = page.url();
  await page.getByRole("button", { name: "Share" }).click();
  await page.getByRole("button", { name: "Create link" }).click();
  const link = await page.getByLabel("Share link").inputValue();
  expect(link).toMatch(/\/r\/[\w-]{20,}$/);
  await page.getByRole("button", { name: "Done" }).click();

  const stranger = await page.context().browser()!.newContext({ viewport: page.viewportSize()! });
  const pub = await stranger.newPage();
  await pub.goto(new URL(link).pathname);
  await expect(pub.getByText("Shared, read-only report.")).toBeVisible();
  await expect(pub.getByRole("heading", { name: "Reef condition estimate" })).toBeVisible();
  await expect(pub.getByRole("button", { name: "Delete" })).toHaveCount(0);
  await pub.waitForTimeout(400);
  await shot(pub, "13-public-report");

  await page.goto(reportUrl);
  await page.getByRole("button", { name: "Share" }).click();
  await page.getByRole("button", { name: "Revoke link" }).click();
  await expect(page.getByRole("button", { name: "Create link" })).toBeVisible();
  await pub.reload();
  await expect(pub.getByText("This shared report isn't available")).toBeVisible();
  await stranger.close();

  // --- settings ---
  await page.goto("/app/settings");
  await page.getByLabel("Organization").fill("Reef Lab");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByRole("status")).toHaveText("Saved.");
  await shot(page, "14-settings");

  await page.goto("/app");
  await expect(page.getByText("Recent analyses")).toBeVisible();
  await shot(page, "09-overview");
});
