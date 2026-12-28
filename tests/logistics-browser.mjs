import assert from 'node:assert/strict';
import { mkdir, stat } from 'node:fs/promises';
import { createRequire } from 'node:module';

const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE || 'playwright');
const base = new URL(process.env.BASE_URL || 'http://localhost:4173/');
if (!base.pathname.endsWith('/')) base.pathname += '/';
const gallery = new URL('logistics.html', base);
const browser = await chromium.launch({ headless: true, channel: process.env.BROWSER_CHANNEL });
const errors = [];

async function openPage(options) {
  const page = await browser.newPage({ acceptDownloads: true, ...options });
  page.on('pageerror', error => errors.push(error.message));
  page.on('response', response => {
    if (response.status() >= 400) errors.push(`${response.status()} ${response.url()}`);
  });
  return page;
}

async function checkPlayback(page, style) {
  const path = new URL(style.video, gallery).pathname;
  await page.waitForFunction(expected => {
    const video = document.querySelector('#main-video');
    return video.currentSrc && new URL(video.currentSrc).pathname === expected
      && video.readyState >= 2 && !video.paused && video.currentTime > 0.1;
  }, path);
  const dimensions = await page.locator('#main-video').evaluate(v => [v.videoWidth, v.videoHeight, v.duration]);
  assert.deepEqual(dimensions, [938, 188, 4.5]);
  assert.equal(await page.textContent('#style-name'), style.name);
  assert.equal(await page.getAttribute('.style-card[aria-pressed=true]', 'data-id'), style.id);
  assert.equal(new URL(page.url()).hash, `#${style.id}`);
}

async function checkDownload(page, selector, path, bytes) {
  const [download] = await Promise.all([page.waitForEvent('download'), page.click(selector)]);
  assert.equal(new URL(download.url()).pathname, new URL(path, gallery).pathname);
  assert.equal(await download.failure(), null);
  const { size } = await stat(await download.path());
  assert.ok(size > 1000, path);
  if (bytes !== undefined) assert.equal(size, bytes, path);
}

async function capture(page, device) {
  await page.locator('.style-card img').evaluateAll(images => Promise.all(images.map(img => img.decode())));
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), device);
  await page.screenshot({ path: `tests/artifacts/logistics-${device}.png`, fullPage: true });
}

try {
  await mkdir('tests/artifacts', { recursive: true });
  const desktop = await openPage({ viewport: { width: 1440, height: 1050 }, reducedMotion: 'no-preference' });
  await desktop.goto(base.href);
  await desktop.click('a[href*="logistics.html"]');
  await desktop.waitForURL(url => url.pathname === gallery.pathname);
  await desktop.waitForSelector('.style-card');
  const styles = await desktop.evaluate(() => window.MOTION_COLLECTION.styles);
  assert.equal(styles.length, 20);
  assert.equal(new Set(styles.map(style => style.id)).size, 20);
  assert.equal(await desktop.locator('.style-card').count(), 20);
  assert.equal(await desktop.locator('.series-heading').count(), 2);
  assert.equal(await desktop.locator('.style-card').first().getAttribute('data-id'), 'airlift');
  const recent = styles[10];
  assert.equal(recent.id, 'airlift');
  const [first, second] = styles;
  assert.equal(first.id, 'express');
  await checkPlayback(desktop, recent);
  await desktop.locator('#main-video').evaluate(v => { v.pause(); v.currentTime = 2.2; });
  await desktop.waitForFunction(() => !document.querySelector('#main-video').seeking);
  await capture(desktop, 'desktop');
  await desktop.click('[data-step="-1"]');
  await checkPlayback(desktop, styles[9]);
  await desktop.click('[data-step="1"]');
  await checkPlayback(desktop, recent);
  for (const style of styles) {
    await desktop.click(`.style-card[data-id="${style.id}"]`);
    await checkPlayback(desktop, style);
  }
  await desktop.click('[data-mode="gif"]');
  for (const style of [...styles].reverse()) {
    await desktop.click(`.style-card[data-id="${style.id}"]`);
    await desktop.waitForFunction(path => {
      const gif = document.querySelector('#gif-preview');
      return !gif.hidden && gif.naturalWidth === 938 && gif.naturalHeight === 188
        && new URL(gif.currentSrc).pathname === path;
    }, new URL(style.gif, gallery).pathname);
  }
  await desktop.selectOption('#export-format', 'gif');
  await checkDownload(desktop, '#download-current', first.gif, first.sizes.gif);
  await desktop.click('[data-mode="video"]');
  await checkPlayback(desktop, first);
  await desktop.selectOption('#export-format', 'video');
  await checkDownload(desktop, '#download-current', first.video, first.sizes.mp4);
  await checkDownload(desktop, '.archive-link', 'logistics/motion-collection.zip');
  await checkDownload(desktop, 'footer a[download]', 'logistics/still.png');

  const mobile = await openPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, reducedMotion: 'reduce' });
  await mobile.goto(`${gallery.href}#${second.id}`);
  await mobile.waitForFunction(() => {
    const v = document.querySelector('#main-video');
    return v.readyState >= 2 && !v.seeking && Math.abs(v.currentTime - 2.2) < 0.05;
  });
  assert.equal(await mobile.locator('#main-video').evaluate(v => v.paused), true);
  assert.equal(await mobile.textContent('#style-name'), second.name);
  await capture(mobile, 'mobile');
  await mobile.tap('#play-toggle');
  await checkPlayback(mobile, second);
  await mobile.tap(`.style-card[data-id="${first.id}"]`);
  await checkPlayback(mobile, first);
  for (const width of [320, 375, 600, 768, 860, 1024, 1120]) {
    await mobile.setViewportSize({ width, height: 900 });
    assert.ok(await mobile.evaluate(() => document.documentElement.scrollWidth <= innerWidth), width);
  }
  assert.deepEqual(errors, []);
  console.log('Passed logistics gallery playback, downloads, desktop, touch and reduced motion.');
} finally {
  await browser.close();
}
