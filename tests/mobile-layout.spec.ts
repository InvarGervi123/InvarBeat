import { expect, test } from "@playwright/test";

test.use({
  isMobile: true,
  hasTouch: true,
  viewport: { width: 390, height: 844 },
});

test("mobile navigation reserves safe area and keeps home and long pages reachable", async ({
  page,
  context,
}) => {
  const cdp = await context.newCDPSession(page);
  await cdp.send("Emulation.setSafeAreaInsetsOverride", {
    insets: { top: 47, bottom: 34 },
  });
  await page.goto("/");
  await expect(page.locator(".song-row")).toHaveCount(5);
  const nav = page.locator(".mobile-nav");
  const main = page.locator(".page-scroll");
  const footer = page.locator("footer");
  const about = footer.getByRole("button", { name: "About", exact: true });
  const bounds = () =>
    page.evaluate(() => ({
      footerBottom: document.querySelector("footer")!.getBoundingClientRect()
        .bottom,
      navTop: document.querySelector(".mobile-nav")!.getBoundingClientRect()
        .top,
      navBottom: document.querySelector(".mobile-nav")!.getBoundingClientRect()
        .bottom,
      viewport: window.innerHeight,
      navPad: parseFloat(
        getComputedStyle(document.querySelector(".mobile-nav")!).paddingBottom,
      ),
      horizontalOverflow:
        document.documentElement.scrollWidth > window.innerWidth,
      scrollHeight: document.querySelector(".page-scroll")!.scrollHeight,
      scrollViewport: document.querySelector(".page-scroll")!.clientHeight,
    }));
  let layout = await bounds();
  expect(layout.navPad).toBe(38);
  expect(layout.navBottom).toBeCloseTo(layout.viewport);
  expect(layout.footerBottom).toBeLessThanOrEqual(layout.navTop + 1);
  expect(layout.scrollHeight).toBeLessThanOrEqual(layout.scrollViewport + 1);
  await expect(about).toBeInViewport();
  await expect(
    footer.getByText("Created & Developed by Invar Gervi"),
  ).toBeInViewport();

  for (const size of [
    { width: 320, height: 568 },
    { width: 844, height: 390 },
  ]) {
    await page.setViewportSize(size);
    await nav
      .getByRole("button", { name: "Music Library", exact: true })
      .click();
    await expect(page.locator(".song-list .song-row")).toHaveCount(23);
    layout = await bounds();
    expect(layout.horizontalOverflow).toBe(false);
    expect(layout.scrollHeight).toBeGreaterThan(layout.scrollViewport);
    await main.evaluate(
      (element) => (element.scrollTop = element.scrollHeight),
    );
    await expect(about).toBeInViewport();
    layout = await bounds();
    expect(layout.footerBottom).toBeLessThanOrEqual(layout.navTop + 1);
    expect(layout.navBottom).toBeCloseTo(layout.viewport);
    await nav.getByRole("button", { name: "Home", exact: true }).click();
    expect(await main.evaluate((element) => element.scrollTop)).toBe(0);
  }
  await page.getByRole("button", { name: "Switch to Hebrew" }).click();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  expect((await bounds()).horizontalOverflow).toBe(false);
});

test("dark backgrounds are black throughout navigation, settings and song dialog", async ({
  page,
}) => {
  await page.goto("/");
  const root = page.locator("html");
  await expect(root).toHaveCSS("background-color", "rgb(245, 245, 239)");
  await page.getByRole("button", { name: "Toggle theme" }).click();
  await expect(root).toHaveCSS("background-color", "rgb(0, 0, 0)");
  await expect(page.locator(".mobile-nav")).toHaveCSS(
    "background-color",
    "rgb(0, 0, 0)",
  );
  await expect(page.locator(".mobile-nav button[aria-current]")).toHaveCSS(
    "background-color",
    "rgb(0, 0, 0)",
  );
  await expect(page.locator("header")).toHaveCSS(
    "background-color",
    "rgb(0, 0, 0)",
  );
  await expect(page.locator('meta[name="theme-color"]')).toHaveAttribute(
    "content",
    "#000000",
  );
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Settings", exact: true }),
  ).toBeVisible();
  await expect(root).toHaveCSS("background-color", "rgb(0, 0, 0)");
  await page
    .locator(".mobile-nav")
    .getByRole("button", { name: "Home", exact: true })
    .click();
  await page.locator(".song-row").first().click();
  await expect(page.locator("dialog")).toHaveCSS(
    "background-color",
    "rgb(0, 0, 0)",
  );
});
