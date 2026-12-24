import { expect, test } from '@playwright/test';

test('the shell renders in Arabic, right to left, and is honest about having no network', async ({
  page,
}) => {
  await page.goto('/');

  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
  await expect(page.locator('html')).toHaveAttribute('lang', 'ar');
  await expect(page.getByRole('heading', { level: 1 })).toContainText('أين نحفر');
  await expect(page.getByRole('status')).toContainText('لا يوجد اتصال');

  // The map area is a declared placeholder in phase 0, not a broken map.
  await expect(page.getByText('لم تُشحن بلاطات الخريطة')).toBeVisible();

  // And no score is shown, because no layer is shipped.
  await expect(page.getByText('الخريطة الجيولوجية الرقمية غير متاحة')).toBeVisible();
});

test('the sources screen lists gaps as well as sources', async ({ page }) => {
  await page.goto('/#/sources');

  await expect(page.getByRole('heading', { level: 1 })).toContainText('المصادر والفجوات');
  await expect(page.getByRole('rowheader', { name: 'التراخيص' })).toBeVisible();
});
