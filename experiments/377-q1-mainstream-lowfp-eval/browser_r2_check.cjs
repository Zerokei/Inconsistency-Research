const assert = require('node:assert/strict');
const {chromium} = require(process.env.Q1_PLAYWRIGHT || 'playwright');
async function main() {
  const browser = await chromium.launch({channel:'chrome',headless:true});
  const page = await browser.newPage();
  page.setDefaultTimeout(12000);
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', e => {if(e.type()==='error') errors.push(e.text());});
  page.on('response', r => {if(r.status()>=400) errors.push(r.status()+' '+r.url());});
  let checks = 0;
  try {
    for (const width of [1440,1100,390]) {
      await page.setViewportSize({width,height:900});
      await page.goto(process.env.Q1_URL);
      await page.waitForSelector('button.case',{state:'attached'});
      for (const [view,total,score] of [['377',12,'8/12'],['latest',59,'58/59'],['377r2',12,'11/12']]) {
        await page.selectOption('#reportView',view);
        assert.equal(await page.locator('button.case').count(),total);
        assert.ok((await page.locator('#overview').innerText()).includes(score));
        if (view === '377') continue;
        for (const pkg of ['m02','m05','m06','m10']) {
          await page.locator('button.case[title="'+pkg+'"]').evaluate(e=>e.click());
          const paths=await page.locator('.case-branches button').evaluateAll(bs=>bs.map(b=>b.title));
          for (const path of paths) {
            await page.locator('.case-branches button[title="'+path+'"]').evaluate(e=>e.click());
            await page.waitForFunction(id=>state.result?.case_id===id,path);
            const result=await page.evaluate(()=>{
              const p=currentPath();
              const rects=[...$('sourceBlocks').querySelectorAll('.line code,.line[data-line-no]')].map(e=>e.getBoundingClientRect());
              return {original:state.result.reviewed_original,verdict:state.result.report.verdict,
                expected:p.actual, line:rects.some(r=>r.width>0 && r.height>0 && r.top>=0 && r.top<900),
                overflow:document.documentElement.scrollWidth-document.documentElement.clientWidth,
                review:$('review377')?.textContent, proofs:p.use_review.map(r=>r.proof), mode:state.result.source_view.mode};
            });
            assert.ok(result.original && result.line && result.review && result.mode==='real_source',JSON.stringify({width,path,result}));
            assert.equal(result.overflow,0,path);
            assert.equal(result.verdict,result.expected,path);
            for(const proof of result.proofs) assert.ok(result.review.includes(proof));
            checks++;
          }
        }
      }
    }
    assert.equal(checks,114);
    assert.deepEqual(errors,[]);
    console.log('114 frozen path views verified (19 paths × 2 views × 3 widths), R1 independently selectable.');
  } finally {await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
