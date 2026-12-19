import { expect, test, type Page } from '@playwright/test';

async function loginAsOwner(page: Page) {
  await page.goto('/login');
  await page.getByRole('button', { name: 'Owner' }).click();
  await expect(page.getByText('Operations Overview')).toBeVisible();
}

async function loginAsFarmer(page: Page) {
  await page.goto('/login');
  await page.getByRole('tab', { name: /Farmer \/ Operator|किसान \/ ऑपरेटर/i }).click();
  await page.getByRole('button', { name: 'Farmer Demo' }).click();
  await page.getByRole('button', { name: /Send OTP|OTP भेजें/i }).click();
  await page.getByLabel(/OTP/i).fill('123456');
  await page.getByRole('button', { name: /Verify|सत्यापित करें/i }).click();
  await expect(page).toHaveURL(/\/farmer/);
}

test.describe('AgriPulse E2E flows (MSW mock mode)', () => {
  test('1-6. Staff Monsoon simulation -> Plan -> What-If -> Apply Move -> Allocations -> Outreach', async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') {
        const url = msg.location()?.url ?? '';
        if (!url.endsWith('/favicon.ico')) {
          consoleErrors.push(`${msg.text()} (${url})`);
        }
      }
    });

    await loginAsOwner(page);

    // 1. Navigate to /agripulse, start Monsoon onset and advance to crossing
    await page.goto('/agripulse');
    await expect(page.getByText(/SIMULATED DATA ACTIVE/i)).toBeVisible();
    for (const v of ['Sanwer', 'Hatod', 'Gautampura', 'Depalpur', 'Betma', 'Rau', 'Mhow']) {
      await expect(page.getByText(v, { exact: false }).first()).toBeVisible();
    }

    await page.getByRole('button', { name: /Start scenario/i }).click();
    await page.getByRole('button', { name: /Advance 3 days/i }).click();
    await page.getByRole('button', { name: /Advance 1 day/i }).click();

    // Advance until Depalpur crosses 100mm (around day 5)
    await page.getByRole('button', { name: /Advance 1 day/i }).click();
    await expect(page.getByText(/Crossed 100(\.0)? mm/i).first()).toBeVisible({ timeout: 10000 });

    // 2. Create plan from trigger
    await page.getByRole('button', { name: /Create Plan/i }).first().click();
    await expect(page).toHaveURL(/\/agripulse\/plans\/\d+/);
    await expect(page.getByText(/Demand vs Capacity \(Estimate\)/i)).toBeVisible();
    await expect(page.getByText(/Capacity Bottleneck Analysis/i)).toBeVisible();
    await expect(page.getByText(/Operators limit Seed Drill capacity/i).first()).toBeVisible();

    // 3. Adjust What-If adoption rate slider -> preview ribbon + reset
    const adoption = page.getByLabel(/Adoption rate/i);
    await adoption.fill('0.9');
    await adoption.dispatchEvent('change');
    await expect(page.getByText(/Preview \(not saved\)/i)).toBeVisible();
    await page.getByRole('button', { name: /Reset to defaults/i }).click();
    await expect(page.getByText(/Preview \(not saved\)/i)).toHaveCount(0);

    // 4. Apply MOVE_MACHINE recommendation with consequence confirmation
    const moveRecApplyBtn = page
      .locator('div.rounded-2xl', { hasText: /Pre-position/i })
      .getByRole('button', { name: /^Apply$/i })
      .first();
    await moveRecApplyBtn.click();
    await expect(page.getByText(/Moves .* from .* to/i)).toBeVisible();
    await page.getByRole('button', { name: /Confirm Apply/i }).click();
    await expect(page.getByText(/Applied by/i).first()).toBeVisible();

    // 5. Approve plan -> apply proposed allocations
    await page.getByRole('button', { name: /Approve Plan/i }).click();
    await expect(page.getByText('approved', { exact: true }).first()).toBeVisible();
    await page.getByRole('button', { name: /Apply allocations/i }).click();
    await page.getByRole('button', { name: /Confirm Schedule/i }).click();
    await expect(page.getByText(/Allocation run result:/i)).toBeVisible();

    // 6. Farmer Outreach preview -> send -> verify 24h cooldown
    await page.getByRole('button', { name: /Preview messages/i }).click();
    await expect(page.getByText(/eligible farmer\(s\)/i)).toBeVisible();
    await page.getByRole('button', { name: /Send to \d+ farmers/i }).click();
    await page.getByRole('button', { name: /Confirm Send/i }).click();
    await expect(page.getByText(/Sent alerts to/i)).toBeVisible();

    // Re-preview hits cooldown
    await page.getByRole('button', { name: /Preview messages/i }).click();
    await expect(page.getByText(/24h notify cooldown active/i)).toBeVisible();

    expect(consoleErrors).toEqual([]);
  });

  test('7. Maintenance outlook honesty banner + Insufficient data + Rules/Settings/Rainfall pages', async ({
    page,
  }) => {
    await loginAsOwner(page);

    await page.goto('/agripulse/maintenance');
    await expect(
      page.getByText(/Rule-based indicators from your own records, not a validated failure prediction/i),
    ).toBeVisible();
    await expect(page.getByText(/Insufficient data/i).first()).toBeVisible();

    // Open machine detail drawer
    await page.locator('tbody tr').first().click();
    await expect(page.getByText(/Engine Hours Projection vs Service Threshold/i)).toBeVisible();
    await page.keyboard.press('Escape');

    // Settings & Open-Meteo attribution
    await page.goto('/agripulse/settings');
    await expect(page.getByText(/Weather data by Open-Meteo\.com \(CC BY 4\.0\)/i)).toBeVisible();
    await expect(page.getByText('Assumption', { exact: true }).first()).toBeVisible();

    // Rules page
    await page.goto('/agripulse/rules');
    await expect(page.getByText(/AgriPulse Trigger Rules/i)).toBeVisible();

    // Rainfall page
    await page.goto('/agripulse/rainfall');
    await expect(page.getByText(/Village Rainfall Observations & Forecasts/i)).toBeVisible();
  });

  test('8. Farmer receives AgriPulse weather alert and Book Now prefills BookingWizard', async ({
    page,
  }) => {
    await loginAsFarmer(page);
    await expect(page.getByRole('button', { name: /Book now|अभी बुक करें/i }).first()).toBeVisible();
    await page.getByRole('button', { name: /Book now|अभी बुक करें/i }).first().click();
    await expect(page).toHaveURL(/\/farmer\/book\?service_id=.*&requested_date=/);
    await expect(page.getByText(/North Plot|Canal Field/i).first()).toBeVisible();
  });
});
