import { test, expect } from '@playwright/test';

const expectedWeekday = new Intl.DateTimeFormat('en-US', {
  weekday: 'long',
}).format(new Date());
const allowGoogleExperiment = process.env.ALLOW_GOOGLE_EXPERIMENT === '1';

test.describe('Google practice example', () => {
  test.skip(
    !process.env.PLAYWRIGHT_BASE_URL?.includes('google.'),
    'Set PLAYWRIGHT_BASE_URL to https://www.google.com to run this example.'
  );

  test.fixme(
    !allowGoogleExperiment,
    'Set ALLOW_GOOGLE_EXPERIMENT=1 to run this learning-only Google example.'
  );

  test.use({ locale: 'en-US' });

  test('searching for today date shows the current weekday', async ({ page }) => {
    await page.goto('/?hl=en');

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
    await expect(page.locator('body')).toContainText(expectedWeekday);
  });
});