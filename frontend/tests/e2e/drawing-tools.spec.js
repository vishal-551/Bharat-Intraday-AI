import { test, expect } from '@playwright/test';

const candles = Array.from({ length: 90 }, (_, i) => {
  const base = 25000 + Math.sin(i / 5) * 110 + i * 0.8;
  const time = new Date(Date.UTC(2026, 11, 1, 3, 45 + i * 5)).toISOString();
  return {
    time,
    open: base,
    high: base + 18 + (i % 4),
    low: base - 16 - (i % 3),
    close: base + Math.sin(i) * 9,
    volume: 1000 + i * 10,
  };
});

async function openChart(page) {
  const browserErrors = [];
  const failedRequests = [];
  const moduleResponses = [];
  page.on('pageerror', error => browserErrors.push(error.message));
  page.on('console', message => { if (message.type() === 'error') browserErrors.push(message.text()); });
  page.on('requestfailed', request => failedRequests.push({url:request.url(),error:request.failure()?.errorText}));
  page.on('response', response => { if (/drawing-test|drawing-test\\.jsx|MarketChart|\\.jsx($|\\?)/.test(response.url())) moduleResponses.push({url:response.url(),status:response.status()}); });
  await page.route('**/candles/**', async route => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      headers: { 'access-control-allow-origin': '*', 'cache-control': 'no-store' },
      body: JSON.stringify({ symbol: 'NIFTY 50', interval: '5m', data_status: 'test-fixture', candles }),
    });
  });
  await page.goto('/drawing-test.html');
  await expect(page.locator('button').filter({hasText:'Test symbol BANKNIFTY'}), 'Harness controls missing. Browser errors: '+JSON.stringify(browserErrors)+'; failed requests: '+JSON.stringify(failedRequests)+'; module responses: '+JSON.stringify(moduleResponses)+'; root: '+JSON.stringify(await page.locator('#root').innerText().catch(()=>''))).toBeVisible({timeout:15000});
  await expect(page.locator('.chart-canvas'), 'MarketChart canvas missing after harness controls mounted. Browser errors: '+JSON.stringify(browserErrors)+'; failed requests: '+JSON.stringify(failedRequests)+'; module responses: '+JSON.stringify(moduleResponses)).toBeVisible({timeout:15000});
  await expect(page.locator('.chart-canvas'), `MarketChart failed to mount. Browser errors: ${browserErrors.join(' | ')}`).toBeVisible({ timeout: 15000 });
  await expect(page.getByTitle('Trend line · click two points')).toBeVisible();
  await page.waitForTimeout(700);
}

test('Playwright Vite server serves harness from root base path', async ({ page }) => {
  const response = await page.goto('/drawing-test.html');
  expect(response?.status()).toBe(200);
  expect(new URL(page.url()).pathname).toBe('/drawing-test.html');
  await expect(page.getByRole('button',{name:'Test symbol BANKNIFTY'})).toBeVisible();
});

async function selectToolAndDraw(page, title) {
  const canvas = page.locator('.chart-canvas');
  const box = await canvas.boundingBox();
  expect(box).not.toBeNull();
  await page.getByTitle(title).click();
  await page.mouse.click(box.x + box.width * 0.35, box.y + box.height * 0.35);
  await page.mouse.click(box.x + box.width * 0.68, box.y + box.height * 0.62);
  await expect.poll(async () => page.evaluate(() => {
    const drawings = JSON.parse(localStorage.getItem('bharat_manual_chart_drawings') || '[]');
    return drawings.length;
  })).toBeGreaterThan(0);
}

test('desktop mouse creates advanced drawings and persists them', async ({ page, isMobile }) => {
  test.skip(isMobile, 'Desktop pointer path');
  await openChart(page);
  await selectToolAndDraw(page, 'Ellipse · two opposite bounds');
  let saved = await page.evaluate(() => JSON.parse(localStorage.getItem('bharat_manual_chart_drawings') || '[]'));
  expect(saved.at(-1).type).toBe('ellipse');
  expect(saved.at(-1).points).toHaveLength(2);
  await page.reload();
  await expect.poll(async () => page.evaluate(() => JSON.parse(localStorage.getItem('bharat_manual_chart_drawings') || '[]').length)).toBe(1);
});

test('undo and redo restore drawing history', async ({ page, isMobile }) => {
  test.skip(isMobile, 'Desktop history controls');
  await openChart(page);
  await selectToolAndDraw(page, 'Extended line · two anchors');
  await page.getByRole('button', { name: 'Undo last drawing' }).click();
  await expect.poll(async () => page.evaluate(() => JSON.parse(localStorage.getItem('bharat_manual_chart_drawings') || '[]').length)).toBe(0);
  await page.getByRole('button', { name: 'Redo drawing' }).click();
  await expect.poll(async () => page.evaluate(() => JSON.parse(localStorage.getItem('bharat_manual_chart_drawings') || '[]').length)).toBe(1);
});

test('drawings are isolated by symbol and timeframe', async ({ page, isMobile }) => {
  test.skip(isMobile, 'Desktop selector path');
  await openChart(page);
  await selectToolAndDraw(page, 'Long position · entry then risk anchor');
  let saved = await page.evaluate(() => JSON.parse(localStorage.getItem('bharat_manual_chart_drawings') || '[]'));
  expect(saved[0].symbol).toBe('NIFTY 50');
  expect(saved[0].timeframe).toBe('5m');
  await page.getByRole('button', { name: 'Test symbol BANKNIFTY' }).click();
  await expect(page.locator('.chart-canvas')).toBeVisible();
  await expect.poll(async () => page.locator('.chart-canvas').count()).toBe(1);
  await page.getByRole('button', { name: 'Test timeframe 15m' }).click();
  saved = await page.evaluate(() => JSON.parse(localStorage.getItem('bharat_manual_chart_drawings') || '[]'));
  expect(saved).toHaveLength(1);
  expect(saved[0].symbol).toBe('NIFTY 50');
});

test('touch pointer can select a drawing tool and place two anchors', async ({ page, isMobile }) => {
  test.skip(!isMobile, 'Mobile touch path');
  await openChart(page);
  const canvas = page.locator('.chart-canvas');
  const box = await canvas.boundingBox();
  await page.getByTitle('Price Range · two prices').click();
  await page.touchscreen.tap(box.x + box.width * 0.3, box.y + box.height * 0.3);
  await page.touchscreen.tap(box.x + box.width * 0.7, box.y + box.height * 0.65);
  await expect.poll(async () => page.evaluate(() => JSON.parse(localStorage.getItem('bharat_manual_chart_drawings') || '[]').length)).toBe(1);
  const saved = await page.evaluate(() => JSON.parse(localStorage.getItem('bharat_manual_chart_drawings') || '[]'));
  expect(saved[0].type).toBe('price-range');
});

test('brush drawing responds to touch pointer events', async ({ page, isMobile }) => {
  test.skip(!isMobile, 'Mobile touch path');
  await openChart(page);
  const canvas = page.locator('.chart-canvas');
  const box = await canvas.boundingBox();
  await page.getByTitle('Brush · draw a freehand path').click();
  await page.evaluate(({ x, y }) => {
    const node = document.querySelector('.chart-canvas');
    const rect = node.getBoundingClientRect();
    const opts = { bubbles: true, pointerId: 7, pointerType: 'touch', isPrimary: true, button: 0, clientX: rect.left + x, clientY: rect.top + y };
    node.dispatchEvent(new PointerEvent('pointerdown', opts));
    node.dispatchEvent(new PointerEvent('pointermove', { ...opts, clientX: rect.left + x + 45, clientY: rect.top + y + 35 }));
    node.dispatchEvent(new PointerEvent('pointerup', opts));
  }, { x: box.width * 0.3, y: box.height * 0.4 });
  await expect.poll(async () => page.evaluate(() => JSON.parse(localStorage.getItem('bharat_manual_chart_drawings') || '[]').length)).toBe(1);
  const saved = await page.evaluate(() => JSON.parse(localStorage.getItem('bharat_manual_chart_drawings') || '[]'));
  expect(saved[0].type).toBe('brush');
  expect(saved[0].points.length).toBeGreaterThan(1);
});
