/* Browser integration check for a disposable instance; no provider calls. */
'use strict';
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const base = process.argv[2] || 'http://127.0.0.1:8004';
const routes = ['stats', 'projects', 'market?sec=analysis', 'market?sec=tool', 'datasets',
  'figures/omics', 'figlab', 'table', 'microbiome', 'tumor', 'sc', 'tr', 'om',
  'tcm', 'syndrome', 'sample-size', 'mr', 'ml', 'overview', 'jobs', 'figure/volcano'];
async function check() {
  const browser = await chromium.launch(process.platform === 'win32' ? {channel:'msedge'} : {});
  const issues = [];
  try {
    for (const route of routes) {
      const page = await browser.newPage();
      page.on('pageerror', e => issues.push([route, e.message]));
      page.on('response', r => {
        if (r.request().resourceType() === 'script' && !r.ok()) issues.push([route, r.status()]);
      });
      try {
        await page.goto(base + '/#/' + route);
        await page.evaluate(() => App.ready);
        await page.waitForFunction(() => {
          const view = document.querySelector('#view');
          return view && view.childElementCount && !/^(载入|正在载入|加载中)/.test(view.innerText.trim());
        }, null, {timeout:5000});
        if (await page.locator('#route-retry').count()) issues.push([route, (await page.locator('#view .sub').first().innerText()).slice(0,120)]);
        if (route === 'market?sec=analysis') {
          const n = await page.evaluate(() => performance.getEntriesByType('resource').filter(x => x.name.endsWith('/api/tools/catalog')).length);
          if (n > 1) issues.push([route,'duplicate tools catalog']);
        }
      } catch (e) { issues.push([route, e.message.slice(0,120)]); }
      await page.close();
    }
    console.log('Direct opens:', routes.length, JSON.stringify(issues));
    const page = await browser.newPage();
    let release;
    const gate = new Promise(resolve => { release = resolve; });
    await page.route('**/api/agent/env', async route => { await gate; await route.continue(); });
    await page.goto(base + '/#/studio');
    await page.fill('#st-prompt', 'preserve this draft', {timeout:3000});
    const arrived = page.waitForResponse(r => r.url().endsWith('/api/agent/env'));
    release();
    await arrived;
    await page.waitForFunction(() => !!Studio.env);
    assert.equal(await page.inputValue('#st-prompt'), 'preserve this draft');
    let allow;
    const wait = new Promise(resolve => { allow = resolve; });
    await page.route('**/pages_samplesize.js*', async route => { await wait; await route.continue(); });
    const started = page.waitForRequest(r => r.url().includes('pages_samplesize.js'));
    await page.evaluate(() => {location.hash = '#/sample-size';});
    await started;
    await page.evaluate(() => {location.hash = '#/studio';});
    await page.waitForFunction(() => document.querySelector('#st-prompt')?.value === '');
    allow();
    await page.evaluate(() => EnsureRoute('sample-size'));
    assert.equal(await page.locator('#st-prompt').count(), 1);
    await page.evaluate(() => {location.hash = '#/sample-size';});
    await page.waitForSelector('#smp-back');
    assert.equal(await page.evaluate(() => performance.getEntriesByType('resource')
      .filter(x => x.name.includes('pages_samplesize.js')).length), 1);
    console.log('Slow responses, draft preservation, stale navigation, shared loading: OK');
    assert.deepEqual(issues, []);
  } finally { await browser.close(); }
}
check().catch(e => { console.error(e.message); process.exitCode = 1; });
