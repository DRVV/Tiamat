import { test, expect } from '@playwright/test';

const deployedBaseUrl = process.env.PLAYWRIGHT_BASE_URL;

test.describe('Deployed site smoke', () => {
  test.skip(
    !deployedBaseUrl,
    'Set PLAYWRIGHT_BASE_URL to the deployed site URL before running tests.'
  );

  test('homepage responds successfully', async ({ page }) => {
    const response = await page.goto('/');

    expect(response).not.toBeNull();
    expect(response?.ok()).toBeTruthy();
  });

  test('homepage renders a non-empty title', async ({ page }) => {
    await page.goto('/');

    await expect(page).toHaveTitle(/.+/);
  });
});
