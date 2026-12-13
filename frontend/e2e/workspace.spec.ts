import { expect, test } from "@playwright/test";

test("responsive dashboard, theme and market search", async ({ page }, info) => {
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "Market overview" })).toBeVisible();
  await expect(page.getByText("Available cash", { exact: true })).toBeVisible();
  await expect(page.getByRole("img", { name: /interactive historical financial chart/i })).toBeVisible();
  await expect(page.getByRole("link", { name: "Place a paper trade" })).toBeVisible();
  const width = await page.evaluate(() => ({ inner: window.innerWidth, content: document.documentElement.scrollWidth }));
  expect(width.content).toBeLessThanOrEqual(width.inner + 1);
  if (info.project.name === "mobile") {
    await expect(page.getByRole("navigation", { name: "Mobile" })).toBeVisible();
    await page.getByRole("button", { name: "More", exact: true }).click();
    await expect(page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "Stock screener" })).toBeVisible();
    await page.getByRole("button", { name: "Close navigation" }).click();
  }
  await page.getByRole("button", { name: "Switch to light theme" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme","light");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme","light");
  await page.getByRole("button", { name: "Search markets", exact: true }).click();
  await page.getByRole("textbox", { name: "Query", exact: true }).fill("bitcoin");
  await page.getByRole("dialog").getByRole("link", { name: /BTC Bitcoin/ }).click();
  await expect(page.getByRole("heading", { name: "Bitcoin", level: 1 })).toBeVisible();
});

test("paper order updates the ledger and a backtest returns a result", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "The end-to-end ledger sequence runs once.");
  await page.goto("/terminal");
  await expect(page.getByRole("heading", { name: "Paper trading terminal" })).toBeVisible();
  await page.getByLabel("Quantity", { exact: true }).fill("1");
  await page.getByRole("button", { name: "Submit simulated buy" }).click();
  await expect(page.getByText("Simulated order filled.")).toBeVisible();
  await page.getByRole("link", { name: "Execution history" }).click();
  await expect(page.getByRole("heading", { name: "Transaction history" })).toBeVisible();
  await expect(page.getByRole("table").getByRole("row").nth(1)).toContainText("RELIANCE");
  await page.goto("/backtesting");
  await page.getByRole("button", { name: "Run backtest" }).click();
  await expect(page.getByRole("heading", { name: "Strategy equity curve" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Saved backtests" })).toBeVisible();
});

test("anonymous administration redirects to login and unknown routes show 404", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "Route access checks run once.");
  await page.goto("/admin");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  const missing = await page.goto("/missing-route");
  expect(missing?.status()).toBe(404);
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
});
