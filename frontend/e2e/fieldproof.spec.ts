import { expect, test, type Page } from '@playwright/test';

const TINY_PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII=',
  'base64',
);

async function loginAsOwner(page: Page) {
  await page.goto('/login');
  await page.getByRole('button', { name: 'Owner' }).click();
  await expect(page.getByText('Operations Overview')).toBeVisible();
}

async function loginAsOtp(page: Page, demoLabel: 'Operator Demo' | 'Farmer Demo', targetUrl: RegExp) {
  await page.goto('/login');
  await page.getByRole('tab', { name: /Farmer \/ Operator/i }).click();
  await page.getByRole('button', { name: demoLabel }).click();
  await page.getByRole('button', { name: /Send OTP/i }).click();
  await page.getByLabel(/OTP/i).fill('123456');
  await page.getByRole('button', { name: /Verify/i }).click();
  await expect(page).toHaveURL(targetUrl);
}

test.describe('FieldProof E2E flows (MSW mock mode)', () => {
  test('1. Operator completes a job with simulated boundary trace and sees flags', async ({ page }) => {
    await loginAsOtp(page, 'Operator Demo', /\/operator\/today/);

    // Open the assigned job
    await page.getByRole('button', { name: /Start Job|काम शुरू/i }).first().click();
    await expect(page).toHaveURL(/\/operator\/jobs\//);

    // Step: Start job
    await page.getByRole('button', { name: /Start Job|काम शुरू/i }).click();

    // Complete stepper Step 1: End Meter -> Next
    await expect(page.getByLabel(/End Meter|अंतिम मीटर/i)).toBeVisible();
    await page.getByRole('button', { name: /^Next$/i }).click();

    // Step 2: Trace field boundary (dev simulated trace) -> Next
    await page.getByRole('button', { name: /Trace field boundary|खेत की सीमा/i }).click();
    await page.getByRole('button', { name: /Simulate trace|सीमा ट्रेस/i }).click();
    await page.getByRole('button', { name: /Use GPS boundary/i }).click();
    await page.getByRole('button', { name: /^Next$/i }).click();

    // Step 3: Upload field photo (computed SHA-256) -> Review
    await page.locator('input[aria-label="Upload field after photo"]').setInputFiles({
      name: 'field_after.png',
      mimeType: 'image/png',
      buffer: TINY_PNG,
    });
    await expect(page.getByRole('button', { name: /Field after photo \(1\)/i })).toBeVisible();
    await page.getByRole('button', { name: /^Review$/i }).click();

    // Step 4: Verify indicative bill & immutable warning -> Submit
    await expect(page.getByText(/You cannot edit this later|बिना कारण दर्ज/i)).toBeVisible();
    await page.getByRole('button', { name: /Complete job|काम पूरा करें/i }).click();

    // Post-submit card shows record version, hash & amend window
    await expect(page.getByText(/v1/i).first()).toBeVisible();
    await expect(page.getByRole('button', { name: /Correct this record|इस रिकॉर्ड में सुधार/i })).toBeVisible();
  });

  test('2. Farmer confirms bound to hash, operator amends, farmer sees stale banner and re-confirms', async ({
    page,
  }) => {
    await loginAsOtp(page, 'Farmer Demo', /\/farmer\/home/);

    // fp-job-08 ("Amended Stale Confirm") is seeded amended (v2 with stale confirmation)
    await expect(
      page.getByText(/The operator updated this record|ऑपरेटर ने यह रिकॉर्ड संशोधित किया है/i).first(),
    ).toBeVisible();

    // Re-confirm fp-job-08 bound to current v2 hash
    const staleCard = page
      .locator('div', { hasText: /Amended Stale Confirm/i })
      .filter({ has: page.getByRole('button', { name: /Confirm Work|काम पुष्ट/i }) })
      .first();
    await expect(staleCard.getByText(/v2/i)).toBeVisible();
    await staleCard.getByRole('button', { name: /Confirm Work|काम पुष्ट/i }).click();
    await expect(page.getByText(/काम पुष्ट हुआ/i)).toBeVisible();

    // Also test Confirm -> Operator Amend -> Farmer sees stale banner on fp-job-03
    const seedDrillCard = page
      .locator('div', { hasText: /Seed Drill Acres/i })
      .filter({ has: page.getByRole('button', { name: /Confirm Work|काम पुष्ट/i }) })
      .first();
    await expect(seedDrillCard.getByText(/You are confirming record v1|आप रिकॉर्ड v1/i)).toBeVisible();
    await seedDrillCard.getByRole('button', { name: /Confirm Work|काम पुष्ट/i }).click();
    await expect(page.getByText(/काम पुष्ट हुआ/i)).toBeVisible();

    // Now operator amends fp-job-03
    await loginAsOtp(page, 'Operator Demo', /\/operator\/today/);
    await page.goto('/operator/jobs/fp-job-03');
    await page.getByRole('button', { name: /Correct this record|इस रिकॉर्ड में सुधार/i }).click();
    await page.getByPlaceholder(/Explain why this record|सुधार का कारण/i).fill(
      'Recounted corner bund area with farmer',
    );
    await page.getByRole('button', { name: /Submit Amendment|संशोधन सेव/i }).click();
    await expect(page.getByText(/v2/i).first()).toBeVisible();

    // Farmer returns and sees stale banner on fp-job-03, then re-confirms
    await loginAsOtp(page, 'Farmer Demo', /\/farmer\/home/);
    const updatedCard = page
      .locator('div', { hasText: /Seed Drill Acres/i })
      .filter({ has: page.getByRole('button', { name: /Confirm Work|काम पुष्ट/i }) })
      .first();
    await expect(
      updatedCard.getByText(/The operator updated this record|ऑपरेटर ने यह रिकॉर्ड संशोधित किया है/i),
    ).toBeVisible();
    await updatedCard.getByRole('button', { name: /Confirm Work|काम पुष्ट/i }).click();
    await expect(page.getByText(/काम पुष्ट हुआ/i)).toBeVisible();

    // Farmer checks bill calculation accordion
    await page.goto('/farmer/bills');
    await page.getByRole('button', { name: /How was this calculated|बिल की गणना कैसे हुई/i }).first().click();
    await expect(page.getByText(/No GST|कोई जीएसटी नहीं/i).first()).toBeVisible();
  });

  test('3. Staff resolves critical-flag job in review queue and invoice shows breakdown', async ({ page }) => {
    await loginAsOwner(page);
    await page.getByRole('link', { name: 'Evidence Review' }).click();
    await expect(page).toHaveURL(/\/evidence\/review/);
    await expect(page.getByText('PHOTO_DUPLICATE').first()).toBeVisible();

    await page.getByRole('button', { name: /^Review$/i }).first().click();
    await page
      .getByPlaceholder(/Explain your review decision/i)
      .fill('Verified with supervisor that field work is distinct and valid.');
    await page.getByRole('button', { name: /Review & Confirm/i }).click();
    await expect(page.getByText('Confirm Billing Consequence')).toBeVisible();
    await page.getByRole('button', { name: /Confirm Decision/i }).click();

    await expect(page.getByText(/Review decision/i)).toBeVisible();

    // Check newly generated invoice breakdown in Billing
    await page.getByRole('link', { name: /Billing/i }).first().click();
    await expect(page).toHaveURL(/\/billing/);
    await page.locator('tbody tr').first().click();
    await expect(page.getByText(/How was this calculated\?/i)).toBeVisible();
  });

  test('4. Demo tamper tool triggers red broken hash chain state', async ({ page }) => {
    await loginAsOwner(page);
    await page.getByRole('button', { name: /Demo Controls/i }).click();
    await page.getByRole('button', { name: /Tamper with evidence \(demo\)/i }).click();

    await expect(page).toHaveURL(/\/jobs\/fp-job-10\?tab=evidence/);
    await expect(page.getByText(/Tampered at event 2/i)).toBeVisible();
  });

  test('5. Merkle proof modal verifies inclusion locally in browser', async ({ page }) => {
    await loginAsOwner(page);
    await page.goto('/jobs/fp-job-01?tab=evidence');
    await expect(page.getByText(/Chain intact/i)).toBeVisible();

    await page.getByRole('button', { name: /Merkle Proof/i }).click();
    await expect(page.getByText(/Verified locally in browser \(Merkle root matches\)/i)).toBeVisible();
  });
});
