const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require(process.env.Q1_PLAYWRIGHT || 'playwright');

const suite = JSON.parse(fs.readFileSync(path.join(__dirname, 'results/combined_suite.json')));
const raw = suite.case_groups[2].original_cases;
const widths = [1440, 1100, 390];

async function main() {
  const browser = await chromium.launch({headless: true, channel: 'chrome'});
  try {
    const page = await browser.newPage({viewport: {width: widths[0], height: 900}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('response', response => {
      if (response.status() >= 400) errors.push(response.status() + ' ' + response.url());
    });
    await page.goto(process.env.Q1_URL || 'http://127.0.0.1:8765');
    await page.waitForSelector('button.case');
    assert.equal(await page.locator('button.case').count(), 67);
    const overview = await page.locator('#overview').innerText();
    for (const metric of ['44/48', '5/5', '12/14']) assert.ok(overview.includes(metric), overview);
    for (const item of suite.cases) {
      const id = item.case_id;
      await page.locator('button.case[title="' + id + '"]').evaluate(button => button.click());
      await page.waitForFunction(id => state.result?.case_id === id && $('runStatus').textContent === '求解完成', id)
        .catch(async error => { throw Error(id + ': ' + await page.locator('#runStatus').textContent() + ' ' + await page.locator('#inputError').textContent(), {cause: error}); });
      for (const width of widths) {
        await page.setViewportSize({width, height: 900});
        const check = await page.evaluate(() => {
          const overflow = () => [document.documentElement, ...document.querySelectorAll('.pane,aside,#sourceView,#executionContext,#scriptView')]
            .filter(node => node.clientWidth && node.scrollWidth > node.clientWidth + 1)
            .map(node => [node.id || node.tagName, node.clientWidth, node.scrollWidth]);
          const modes = {};
          const source = document.querySelector('[data-view="sourceView"]');
          source.click();
          for (const mode of ['formal', 'functions']) {
            document.querySelector('[data-mode="' + mode + '"]').click();
            const blocks = $('sourceBlocks');
            modes[mode] = {text: !!blocks.textContent.trim(), overflow: overflow(),
              locatedRows: blocks.querySelectorAll('.line[data-line-no][data-facts]').length};
          }
          const view = state.sourceView?.views_v2;
          const panel = $('executionContext');
          const frames = state.result.graph.execution_context?.frames || [];
          const deployment = state.result.graph.execution_context?.deployment || {};
          const frameEvidence = frames.every(frame => panel.textContent.includes(frame.id));
          const deploymentEvidence = Object.values(deployment).every(group =>
            Object.keys(group).every(key => panel.textContent.includes(key)));
          const files = new Set((view?.functions.nodes || []).map(node => node.file)).size;
          const script = $('scriptTab');
          script.click();
          const rawText = Array.from($('scriptLines').querySelectorAll('code'), line => line.textContent).join('\n');
          const rawOverflow = overflow();
          source.click();
          return {modes, files, frameEvidence, deploymentEvidence, hasContext: !panel.hidden,
            located: view?.formal.located_facts_count, realEntry: view?.functions.has_real_entry,
            scriptTitle: script.textContent, rawText, rawOverflow};
        });
        const where = id + ' at ' + width + ' px';
        for (const mode of Object.values(check.modes)) {
          assert.ok(mode.text, where);
          assert.deepEqual(mode.overflow, [], where);
        }
        assert.deepEqual(check.rawOverflow, [], where);
        assert.equal(check.hasContext, !!item.execution_context, where);
        assert.ok(check.frameEvidence && check.deploymentEvidence, where);
        if (item.execution_context) {
          assert.equal(check.scriptTitle, '盲抽原件 (.json)', where);
          assert.deepEqual(JSON.parse(check.rawText), raw[id] || item, where);
        } else if (item.extracted_script) {
          assert.equal(check.rawText.trimEnd(), fs.readFileSync(path.resolve(__dirname, '../..', item.extracted_script), 'utf8').trimEnd(), where);
        }
        if (raw[id]) {
          assert.ok(check.realEntry && check.located > 0 && check.files >= 2, where);
          assert.ok(Object.values(check.modes).every(mode => mode.locatedRows > 0), where);
        }
      }
    }
    assert.deepEqual(errors, []);
    console.log('67/67 cards and both source views at 1440, 1100 and 390 px; 19 original JSON views; zero page errors or overflow.');
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
