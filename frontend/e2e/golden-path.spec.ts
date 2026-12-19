import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

async function expectNoSeriousA11yIssues(page: import('@playwright/test').Page, label: string) {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa'])
    .disableRules(['color-contrast'])
    .analyze();
  const severe = results.violations.filter(
    (v) => v.impact === 'critical' || v.impact === 'serious',
  );
  expect(severe, `Serious/critical a11y violations on ${label}`).toEqual([]);
}

test.describe('Golden Path Demo & Accessibility Audit (MSW)', () => {
  test('walks through the golden path across Staff, Farmer, Demo Split Screen, and Operator + axe checks', async ({
    page,
  }) => {
    const captureScreens = process.env.RECORD_SCREENS === 'true';
    const snap = async (name: string) => {
      if (captureScreens) {
        await page.screenshot({ path: `../docs/screens/${name}.png` });
      }
    };

    // 1. Login + Brand tagline + Accessibility
    await page.goto('/login');
    await expect(
      page.getByText(/Smarter Resources\. Fairer Access\. Better Farming\./i),
    ).toBeVisible();
    await expectNoSeriousA11yIssues(page, '/login');
    await snap('golden-01-login');

    // 2. Staff Dashboard + Live Activity Feed + Map
    await page.getByRole('button', { name: 'Owner' }).click();
    await expect(page.getByText(/Operations Overview/i)).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText(/Live Activity Feed/i)).toBeVisible();
    await expectNoSeriousA11yIssues(page, '/dashboard');
    await snap('golden-02-dashboard');

    // 3. FairQueue FLIP table & Impact Drawer
    await page.goto('/bookings/queue');
    await expect(page.getByRole('button', { name: /Allocate next/i })).toBeVisible();
    await expectNoSeriousA11yIssues(page, '/bookings/queue');
    const impactBtn = page.getByRole('button', { name: /Impact/i }).first();
    if (await impactBtn.isVisible()) {
      await impactBtn.click();
      await expect(page.getByText(/Booking Ripple Impact/i)).toBeVisible();
      await snap('golden-03-impact-drawer');
      await page.keyboard.press('Escape');
    }

    // 4. GeoRoute Map & AgriPulse Command Center & Evidence Review
    await page.goto('/map');
    await expect(page.locator('[data-tiles-mode]')).toBeVisible({ timeout: 15_000 });
    await expectNoSeriousA11yIssues(page, '/map');
    await snap('golden-04-map');

    await page.goto('/agripulse');
    await expect(page.getByText(/AgriPulse Command Center/i)).toBeVisible();
    await expectNoSeriousA11yIssues(page, '/agripulse');
    await snap('golden-05-agripulse');

    await page.goto('/evidence/review');
    await expectNoSeriousA11yIssues(page, '/evidence/review');

    // 5. Demo Split Screen (/demo): Persona Switch + Phone Frame + Golden Path + AgriPulse + Reset
    await page.goto('/demo');
    await expect(page.getByText(/Dharti Judge Demo Split Screen/i)).toBeVisible();
    await page.getByRole('button', { name: /Ramesh Patel/i }).click();
    await expect(page.locator('iframe[title="Dharti Mobile Persona Preview"]')).toBeVisible();
    await snap('golden-06-demo-split');
    await page.getByRole('tab', { name: /AgriPulse/i }).click();
    await expect(page.getByText(/AgriPulse Mini Panel/i)).toBeVisible();

    // 6. Farmer Shell (OTP login -> Home + Hindi/EN Book button + axe)
    await page.goto('/login');
    await page.getByRole('tab', { name: /Farmer \/ Operator/i }).click();
    await page.getByRole('button', { name: 'Farmer Demo' }).click();
    await page.getByRole('button', { name: /Send OTP/i }).click();
    await page.getByLabel(/OTP/i).fill('123456');
    await page.getByRole('button', { name: /Verify/i }).click();
    await expect(page).toHaveURL(/\/farmer\/home/);
    await expect(page.getByRole('button', { name: /Book|बुक करें/i }).first()).toBeVisible();
    await expectNoSeriousA11yIssues(page, '/farmer/home');
    await snap('golden-07-farmer-home');

    // 7. Operator Shell login & job screen axe check
    await page.goto('/login');
    await page.getByRole('tab', { name: /Farmer \/ Operator/i }).click();
    await page.getByRole('button', { name: 'Operator Demo' }).click();
    await page.getByRole('button', { name: /Send OTP/i }).click();
    await page.getByLabel(/OTP/i).fill('123456');
    await page.getByRole('button', { name: /Verify/i }).click();
    await expect(page).toHaveURL(/\/operator\/today/);
    await expectNoSeriousA11yIssues(page, '/operator/today');
    await snap('golden-08-operator-today');
  });
});
