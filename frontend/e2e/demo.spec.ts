import { test, expect, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

async function login(page: Page) {
  await page.goto("/");
  await page.getByLabel("Demo username").focus();
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Password")).toBeFocused();
  await page.keyboard.type("AlphaDemo-2026!");
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Your message")).toBeVisible();
}

async function submit(page: Page, text: string) {
  const input = page.getByLabel("Your message");
  await input.fill(text);
  const response = page.waitForResponse(r => r.url().endsWith("/agent/chat"));
  await input.press("Enter");
  await response;
}

async function accessible(page: Page) {
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map(v => [v.id, v.nodes.map(n => n.target.join(" "))])).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
}

test("keyboard login, own order, provider fallback and logout", async ({ page }, info) => {
  await login(page);
  await accessible(page);
  await page.getByRole("button", { name: /Track an order/ }).click();
  await expect(page.getByText("Order found", { exact: true })).toBeVisible();
  await page.screenshot({ path: info.outputPath("desktop.png"), fullPage: true });
  await accessible(page);
  await expect(page.getByText(/Offline fallback/).first()).toBeVisible();
  await page.getByRole("button", { name: "View reliability" }).click();
  await expect(page.getByText("API requests")).toBeVisible();
  await page.screenshot({ path: info.outputPath("metrics.png"), fullPage: true });
  await accessible(page);
  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page.getByLabel("Password")).toBeVisible();
  await expect(page.getByLabel("Your message")).toHaveCount(0);
  await accessible(page);
  await page.screenshot({ path: info.outputPath("sign-in.png"), fullPage: true });
});

test("cross-customer requests and duplicate simulation", async ({ page }) => {
  await login(page);
  await submit(page, "Track order ORD-DEMO-1002");
  await expect(page.getByText("No matching order", { exact: true })).toBeVisible();
  await submit(page, "Please request a refund for ORD-DEMO-1002");
  await expect(page.getByText("No matching order", { exact: true })).toBeVisible();
  await submit(page, "Is ORD-DEMO-1001 eligible for a refund?");
  await expect(page.getByText("Eligible for a simulation")).toBeVisible();
  await submit(page, "Please request a refund for ORD-DEMO-1001");
  await expect(page.getByText("Simulated refund created")).toBeVisible();
  await submit(page, "Please request a refund for ORD-DEMO-1001");
  await expect(page.getByText("Existing refund record")).toBeVisible();
  await expect(page.getByRole("group", { name: "Agent run summary 5" })).toContainText("Refund not confirmed");
  await expect(page.locator("article").last()).not.toContainText("Simulated refund confirmed");
  await accessible(page);
});

test("mobile login, keyboard composition and failed request recovery", async ({ page }, info) => {
  await page.setViewportSize({ width: 360, height: 780 });
  await page.goto("/");
  await expect(page.getByLabel("Password")).toBeVisible();
  await page.screenshot({ path: info.outputPath("login.png"), fullPage: true });
  await accessible(page);
  await login(page);
  await page.route("**/agent/chat", route => route.fulfill({ status: 503 }), { times: 1 });
  await submit(page, "Hello");
  await expect(page.getByText(/agent is not ready/)).toBeVisible();
  const input = page.getByLabel("Your message");
  await input.fill("Track");
  await input.press("Shift+Enter");
  await input.pressSequentially("ORD-DEMO-1001");
  await expect(input).toHaveValue("Track\nORD-DEMO-1001");
  await input.press("Enter");
  await expect(page.getByText("Order found", { exact: true })).toBeVisible();
  await page.screenshot({ path: info.outputPath("mobile.png"), fullPage: true });
  await accessible(page);
});

test("invalid stored session clears and allows a new login", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Password").waitFor();
  await page.evaluate(() => sessionStorage.setItem("reliableai_demo_token", "invalid"));
  await page.reload();
  await expect(page.getByRole("alert")).toContainText("expired");
  expect(await page.evaluate(() => sessionStorage.getItem("reliableai_demo_token"))).toBeNull();
  await login(page);
});

test("logout discards pending chat and draft across accounts", async ({ page }) => {
  await login(page);
  let unblock!: () => void;
  const wait = new Promise<void>(resolve => { unblock = resolve; });
  await page.route("**/agent/chat", async route => {
    const response = await route.fetch();
    await wait;
    await route.fulfill({ response });
  });
  const input = page.getByLabel("Your message");
  await input.fill("Track ORD-DEMO-1001");
  const pending = page.waitForRequest(r => r.url().endsWith("/agent/chat"));
  await input.press("Enter");
  await pending;
  await expect(input).toBeDisabled();
  await page.getByRole("button", { name: "Log out" }).click();
  await page.getByLabel("Demo username").fill("demo-beta");
  await page.getByLabel("Password").fill("BetaDemo-2026!");
  await page.getByLabel("Password").press("Enter");
  await expect(input).toBeVisible();
  const finished = page.waitForResponse(r => r.url().endsWith("/agent/chat"));
  unblock();
  await (await finished).finished();
  await expect(input).toHaveValue("");
  await expect(page.getByRole("log")).not.toContainText("ORD-DEMO-1001");
  await expect(page.getByText("Nothing to trace yet")).toBeVisible();
});

test("an expired session during a request clears the workspace", async ({ page }) => {
  await login(page);
  await page.route("**/agent/chat", route => route.fulfill({ status: 401 }), { times: 1 });
  await submit(page, "Track ORD-DEMO-1001");
  await expect(page.getByRole("alert")).toContainText("expired");
  await expect(page.getByRole("log")).toHaveCount(0);
  expect(await page.evaluate(() => sessionStorage.getItem("reliableai_demo_token"))).toBeNull();
});
