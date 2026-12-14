/* Run against an isolated local server with optional login and synthetic data only.
 * node webapp/tests/startup_perf.cjs http://127.0.0.1:8003 3
 */
'use strict';
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const origin = new URL(process.argv[2] || 'http://127.0.0.1:8003').origin;
const rounds = Number(process.argv[3] || 3);
const cases = {studio: '#st-prompt', 'sample-size': '#smp-back', figures: '#fig-main .figcard'};
async function run() {
  const browser = await chromium.launch(process.platform === 'win32' ? {channel: 'msedge'} : {});
  try {
    for (let i = 0; i < rounds; i++) {
      for (const [route, selector] of Object.entries(cases)) {
        const page = await browser.newPage();
        const errors = [];
        page.on('pageerror', e => errors.push(e.message));
        await page.goto(origin + '/#/' + route, {waitUntil:'commit'});
        await page.waitForSelector(selector, {timeout:30000});
        const metrics = await page.evaluate(() => {
          const items = performance.getEntriesByType('resource');
          const scripts = items.filter(r => r.initiatorType === 'script');
          return {ms: Math.round(performance.now()), scripts: scripts.length,
            jsKB: Math.round(scripts.reduce((n,r) => n + r.decodedBodySize,0)/1024),
            api: items.filter(r => r.name.includes('/api/')).map(r =>
              new URL(r.name).pathname.slice(5) + ':' + Math.round(r.duration))};
        });
        console.log(route, JSON.stringify(metrics));
        assert.deepEqual(errors, []);
        await page.close();
      }
    }
  } finally { await browser.close(); }
}
run().catch(e => { console.error(e.message); process.exitCode = 1; });
