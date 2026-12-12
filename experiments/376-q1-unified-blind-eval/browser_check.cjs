const assert = require('node:assert/strict');
const { chromium } = require(process.env.Q1_PLAYWRIGHT || 'playwright');
const url = process.env.Q1_URL || 'http://127.0.0.1:8765';

async function main() {
  const browser = await chromium.launch({channel:'chrome', headless:true});
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
    page.on('response', r => { if(r.status() >= 400) errors.push(r.status()+' '+r.url()); });
    let visits = 0;
    for (const width of [1440,1100,390]) {
      await page.setViewportSize({width,height:900});
      await page.goto(url);
      await page.waitForSelector('button.case', {state:'attached'});
      for (const [key,size] of [['latest',47],['376',44]]) {
        await page.selectOption('#reportView',key);
        assert.equal(await page.locator('button.case').count(),size);
        const overview = await page.locator('#overview').textContent();
        assert.ok(overview.includes(key==='latest'?'47/47':'42/42'),overview);
        for(const id of ['C09','C23','C24']) {
          const text=await page.locator('button.case[title="'+id+'"]').innerText();
          assert.ok(text.includes('R2') && text.includes('R1 SAFE'),text);
          if(id==='C09') assert.ok(text.includes('astra 拒答（0 路径）'),text);
        }
        const ids = await page.locator('button.case').evaluateAll(list=>list.map(el=>el.title));
        for (const id of ids) {
          await page.locator('button.case[title="'+id+'"]').evaluate(el=>el.click());
          await page.waitForFunction(id=>{
            const entry=state.entries.find(e=>e.id===id);
            if(entry.paths[0]?.receipt_only) return state.selected===entry.paths[0].id && !state.result && $('emptyReport').textContent.includes('gpt-5.6-sol');
            return entry.paths.length ? state.result?.case_id===entry.paths[0].id : state.selected===id && !state.result;
          },id,{timeout:15000});
          const result = await page.evaluate(()=>{
            const overflow=document.documentElement.scrollWidth-document.documentElement.clientWidth;
            if(!state.result) return {overflow,visible:$('emptyReport').querySelector('pre')?.getBoundingClientRect().top};
            const lines = [...$('sourceBlocks').querySelectorAll('.line code,.line[data-line-no]')];
            const visible = lines.map(e=>e.getBoundingClientRect()).find(r=>r.width && r.height && r.bottom>0)?.top;
            return {overflow,visible};
          });
          assert.ok(result.overflow===0,JSON.stringify({width,key,id,...result}));
          assert.ok(result.visible >= 0 && result.visible < 900,JSON.stringify({width,key,id,...result}));
          visits++;
        }
      }
      // The original and both source modes remain accessible for scored and unscored models.
      for(const sample of ['C48','C38']) {
        await page.locator('button.case[title="'+sample+'"]').evaluate(el=>el.click());
        await page.waitForFunction(sample=>state.result?.case_id===state.entries.find(e=>e.id===sample).paths[0].id,sample);
        await page.locator('[data-mode="functions"]').evaluate(el=>el.click());
        assert.ok(await page.locator('#sourceBlocks .line').count());
        await page.locator('#scriptTab').evaluate(el=>el.click());
        const ok=await page.evaluate(()=>JSON.stringify(JSON.parse([...$('scriptLines').querySelectorAll('code')].map(el=>el.textContent).join('\n')))===JSON.stringify(state.rawCases[state.selected]));
        assert.equal(ok,true);
      }
    }
    assert.deepEqual(errors,[]);
    console.log(visits+' case cards checked: first-screen source, no viewport overflow or page errors.');
  }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
