import { test as base, chromium, expect, type Page } from '@playwright/test';

const expectedWeekday = new Intl.DateTimeFormat('en-US', {
  weekday: 'long',
}).format(new Date());

// Custom test fixture that connects to an already-running Chrome via CDP
const test = base.extend<{ cdpPage: Page }>({
  // eslint-disable-next-line no-empty-pattern
  async cdpPage({}, use) {
    const browser = await chromium.connectOverCDP('http://localhost:9222');
    const context = browser.contexts()[0] ?? await browser.newContext();
    const page = context.pages()[0] ?? await context.newPage();
    await use(page);
    // Don't close — we want the browser to stay open
  },
});

test.describe('Google via existing browser (CDP)', () => {
  test('searching for today date shows the current weekday', async ({ cdpPage: page }) => {
    await page.goto('https://www.google.com/?hl=en');

    // Handle consent dialog if it appears
    const consentButton = page
      .locator('button, [role="button"]')
      .filter({ hasText: /accept all|i agree/i })
      .first();

    if (await consentButton.isVisible({ timeout: 3000 }).catch(() => false)) {
      await consentButton.click();
    }

    const searchBox = page.locator('textarea[name="q"], input[name="q"]').first();
    await expect(searchBox).toBeVisible();
    await searchBox.fill("today's date");
    await searchBox.press('Enter');

    await expect(page).toHaveURL(/\/search/);
    await expect(page.locator('body')).toContainText(expectedWeekday, { timeout: 10000 });
  });
});
