/* Run against a disposable local instance with a test account and > 36 skills.
   KUNAI_TEST_LOGIN / KUNAI_TEST_PASSWORD are only used for the local login. */
'use strict';
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const base = 'http://127.0.0.1:' + Number(process.argv[2] || 8006);
async function check() {
  const browser = await chromium.launch(process.platform === 'win32' ? { channel: 'msedge' } : {});
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.setDefaultTimeout(8000);
    const login = await page.request.post(base + '/api/account/login', { data: {
      phone: process.env.KUNAI_TEST_LOGIN, password: process.env.KUNAI_TEST_PASSWORD,
    } });
    assert.equal(login.status(), 200);
    const endpoint = '/api/market/skills?status=all&cards=all';
    const full = await (await page.request.get(base + endpoint)).json();
    assert(full.total > 36);
    const last = full.rows.at(-1);
    const cards = page.locator('.mk-card');
    const input = page.locator('#mk-q');
    const ready = '.mk-grid[aria-busy="false"]';
    let release;
    const gate = new Promise(resolve => { release = resolve; });
    await page.route('**' + endpoint, async route => {
      await gate;
      await route.fulfill({ status: 503, json: { detail: 'retry-test' } });
    }, { times: 1 });
    await page.goto(base + '/#/market');
    await page.waitForSelector('.mk-grid[aria-busy="true"] .mk-card');
    assert.equal(await cards.count(), 12);
    assert.equal(await page.locator('head script[src*="pages_work.js"],head script[src*="pkg_detail.js"]').count(), 0);
    await cards.first().locator('.mk-c-t').click();
    await page.click('.pd-x');
    await input.fill(last.name);
    await page.waitForFunction(() => !document.querySelector('.mk-card'));
    assert.equal(await page.locator('#mk-reset').count(), 0);
    release();
    await page.click('#mk-retry');
    await page.waitForSelector(ready + ' .mk-card');
    assert.equal(await input.inputValue(), last.name);
    assert.equal(await cards.first().getAttribute('data-detail'), last.name);
    await input.fill('');
    await page.waitForFunction(() => document.querySelectorAll('.mk-card').length >= 12);
    const n = await cards.count();
    assert(n < full.total);
    await page.locator('#mk-more').scrollIntoViewIfNeeded();
    await page.waitForFunction(count => document.querySelectorAll('.mk-card').length > count, n);
    const names = await cards.evaluateAll(els => els.map(el => el.dataset.detail));
    assert.deepEqual(names, full.rows.slice(0, names.length).map(r => r.name));
    await page.locator('.mk-cat').nth(1).click();
    const cat = await page.locator('.mk-cat.on').getAttribute('data-cat');
    const count = full.rows.filter(r => r.cat_cn === cat).length;
    assert.equal(parseInt(await page.locator('.mk-search span').innerText()), count);
    await page.locator('.mk-cat').first().click();
    for (const [sec, selector] of Object.entries({
      analysis: '.tool-card.an', batch: '#tool-tabs .tab', online: '.tool-card.sw',
      tool: '.lab-card', model: '.lab-card', skill: ready + ' .mk-card',
    })) {
      const url = '#/market' + (sec === 'skill' ? '' : '?sec=' + sec);
      await page.click('#mk-secs a[href="' + url + '"]');
      await page.waitForSelector('#mk-secs .on[href="' + url + '"]');
      await page.waitForSelector(selector);
    }
    assert.deepEqual(errors, []);
    console.log('Preview, delayed failure, retry, search, details, scrolling, categories, sections OK');
  } finally {
    await browser.close();
  }
}
check().catch(e => { console.error(e.stack.slice(0, 750)); process.exitCode = 1; });
