import { expect, test } from '@playwright/test';

// مركز بقعة الهبوط الشديد في الحزمة التجريبية: يجب أن يُرفض.
const SEVERE_POINT = { lat: '15.31625', lon: '44.24375' };
// نقطة داخل النطاق وبعيدة عن البقعة.
const SAFE_POINT = { lat: '15.36000', lon: '44.19000' };

test('the home screen renders in Arabic, right to left, and labels the sample data', async ({
  page,
}) => {
  await page.goto('/');

  await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');
  await expect(page.locator('html')).toHaveAttribute('lang', 'ar');
  await expect(page.getByRole('heading', { level: 1 })).toContainText('أين نحفر');

  // الحزمة التجريبية يجب أن تُعلن نفسها.
  await expect(page.getByRole('status')).toContainText('بيانات تجريبية');
  await expect(page.getByText('حزمة المنطقة')).toBeVisible();
  await expect(page.getByText('الطبقات ومصادرها')).toBeVisible();
});

test('the map screen draws the package grid and accepts manual coordinates', async ({ page }) => {
  await page.goto('/#/map');

  await expect(page.getByRole('heading', { level: 1 })).toContainText('الخريطة');
  await expect(page.locator('svg.grid')).toBeVisible();
  await expect(page.getByText('لا تحفر')).toBeVisible();

  await page.getByLabel('خط العرض').fill(SAFE_POINT.lat);
  await page.getByLabel('خط الطول').fill(SAFE_POINT.lon);
  await page.getByRole('button', { name: 'طبّق الإحداثيات' }).click();

  await expect(page.getByText(`${SAFE_POINT.lat}, ${SAFE_POINT.lon}`)).toBeVisible();
});

test('the assessment screen ranks candidates with reasons and gaps', async ({ page }) => {
  await page.goto(`/#/assessment?lat=${SAFE_POINT.lat}&lon=${SAFE_POINT.lon}`);

  await expect(page.getByRole('heading', { level: 1 })).toContainText('التوصية');
  await expect(page.getByRole('listitem').first()).toBeVisible();
  await expect(page.getByText('منخفضة').first()).toBeVisible();
  await expect(page.getByText('الأسباب').first()).toBeVisible();
  await expect(page.getByText('ما ينقصها').first()).toBeVisible();
});

test('the assessment refuses a point inside the severe subsidence mask', async ({ page }) => {
  await page.goto(`/#/assessment?lat=${SEVERE_POINT.lat}&lon=${SEVERE_POINT.lon}`);

  await expect(page.getByRole('alert')).toContainText('لا تحفر هنا');
});
