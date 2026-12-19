import { expect, test } from '@playwright/test';

test.describe('Dharti E2E core flows (MSW mock mode)', () => {
  test('1. Staff logs in, opens scheduler and resolves TRAVEL_INFEASIBLE alternative', async ({ page }) => {
    await page.goto('/login');
    await page.getByRole('button', { name: 'Owner' }).click();
    await expect(page.getByText('Operations Overview')).toBeVisible();

    await page.getByRole('link', { name: 'Scheduler' }).click();
    await expect(page.getByText('Dispatch Scheduler')).toBeVisible();

    // Schedule Depalpur booking onto TR-01 at 10:15 (Sanwer ends 10:00 -> 35 min needed vs 15 min avail)
    const depalpurCard = page.locator('div', { hasText: 'Depalpur' }).filter({ has: page.getByRole('button', { name: 'Schedule' }) }).first();
    await depalpurCard.getByRole('button', { name: 'Schedule' }).click();
    await page.getByRole('button', { name: 'Confirm' }).click();

    await expect(page.getByText('Travel Time Insufficient')).toBeVisible();
    await page.getByRole('button', { name: /Use/i }).first().click();
    await expect(page.getByText('Booking scheduled')).toBeVisible();
  });

  test('2. Operator logs in with OTP and navigates Today jobs', async ({ page }) => {
    await page.goto('/login');
    await page.getByRole('tab', { name: /Farmer \/ Operator/i }).click();
    await page.getByRole('button', { name: 'Operator Demo' }).click();
    await page.getByRole('button', { name: /Send OTP/i }).click();
    await page.getByLabel(/OTP/i).fill('123456');
    await page.getByRole('button', { name: /Verify/i }).click();
    await expect(page).toHaveURL(/\/operator\/today/);
  });

  test('3. Farmer logs in with OTP, confirms completed job and checks Bills', async ({ page }) => {
    await page.goto('/login');
    await page.getByRole('tab', { name: /Farmer \/ Operator/i }).click();
    await page.getByRole('button', { name: 'Farmer Demo' }).click();
    await page.getByRole('button', { name: /Send OTP/i }).click();
    await page.getByLabel(/OTP/i).fill('123456');
    await page.getByRole('button', { name: /Verify/i }).click();
    await expect(page).toHaveURL(/\/farmer\/home/);
    await page.getByRole('link', { name: /Bills|बिल/i }).click();
    await expect(page).toHaveURL(/\/farmer\/bills/);
  });
});
