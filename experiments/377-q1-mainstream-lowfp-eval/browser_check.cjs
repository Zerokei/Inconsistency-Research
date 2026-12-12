const assert = require('node:assert/strict');
const { chromium } = require(process.env.Q1_PLAYWRIGHT || 'playwright');

async function main() {
  const browser = await chromium.launch({channel: 'chrome', headless: true});
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
    page.on('response', r => { if (r.status() >= 400) errors.push(r.status() + ' ' + r.url()); });
    let cards = 0, branches = 0;
    async function inspect(id, path) {
      await page.waitForFunction(({id, path}) => {
        const entry = state.entries.find(e => e.id === id);
        const p = path ? entry.paths.find(p => p.id === path) : entry.paths[0];
        return p.receipt_only ? state.selected === p.id && !state.result && !$('emptyReport').hidden
                              : state.result?.case_id === p.id;
      },{id,path});
      const bounds = await page.evaluate(() => {
        const lines = state.result ? $('sourceBlocks').querySelectorAll('.line code,.line[data-line-no]') :
                                     $('emptyReport').querySelectorAll('pre');
        const rect = [...lines].map(e => e.getBoundingClientRect()).find(r => r.width && r.height && r.bottom > 0);
        return [document.documentElement.scrollWidth - document.documentElement.clientWidth, rect?.top];
      });
      assert.ok(bounds[0] === 0 && bounds[1] >= 0 && bounds[1] < 900, JSON.stringify({id,path,bounds}));
    }
    for (const width of [1440,1100,390]) {
      await page.setViewportSize({width,height:900});
      await page.goto(process.env.Q1_URL);
      await page.waitForSelector('button.case',{state:'attached'});
      assert.deepEqual(await page.locator('#reportView option').evaluateAll(es => es.map(e => e.value)), ['latest','373','374','375','376','377']);
      for (const [view, size, score] of [['latest',59,'55/59'],['377',12,'8/12']]) {
        await page.selectOption('#reportView',view);
        assert.equal(await page.locator('button.case').count(), size);
        assert.ok((await page.locator('#overview').textContent()).includes(score));
        const ids = await page.locator('button.case').evaluateAll(es => es.map(e => e.title));
        for (const id of ids) {
          await page.locator('button.case[title="'+id+'"]').evaluate(e => e.click());
          await inspect(id);
          cards++;
          if (view !== '377' || width !== 1440) continue;
          const paths = await page.locator('.case-branches button').evaluateAll(es => es.map(e => e.title));
          for (const path of paths) {
            await page.locator('.case-branches button[title="'+path+'"]').evaluate(e => e.click());
            await inspect(id,path);
            branches++;
          }
          await page.locator('[data-mode="functions"]').evaluate(e => e.click());
          assert.ok(await page.locator('#sourceBlocks .line').count());
          await page.locator('#scriptTab').evaluate(e => e.click());
          const original = await page.evaluate(() => JSON.stringify(JSON.parse([...$('scriptLines').querySelectorAll('code')].map(e => e.textContent).join('\n'))) === JSON.stringify(state.rawCases[state.selected]));
          assert.equal(original,true);
          await page.locator('[data-mode="formal"]').evaluate(e => e.click());
        }
      }
    }
    assert.equal(branches,57);
    assert.deepEqual(errors,[]);
    console.log(cards+' case cards over 3 widths; '+branches+' paths inspected, no console errors or viewport overflow.');
  } finally { await browser.close(); }
}
main().catch(e => { console.error(e); process.exitCode = 1; });
