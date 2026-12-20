const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');

async function verify() {
  const browser = await chromium.launch({channel:'msedge',headless:true});
  try {
    const files = ['experiments/preview/TradeScope-Disclosure','private/share-lab/detail-7',
                   'private/share-lab/detail-6','private/share-lab/broad-7'];
    const totals = [];
    for (const [index,file] of files.entries()) {
      const url = pathToFileURL(path.resolve(__dirname,'../..',file+'.html')).href;
      const page = await browser.newPage({offline:true});
      const errors = [];
      page.on('request',req=>{ if (req.url() !== url) errors.push(req.url()); });
      page.on('pageerror',err=>errors.push(err.message));
      await page.goto(url);
      for (const width of [360,1280]) {
        await page.setViewportSize({width,height:820});
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        const markup = await page.content();
        assert(!/PRIVATE_|USDJPY|<script|<!--|https?:/i.test(markup));
        if (index===3) assert(!/XAUUSD|2026-|731\.29|250\.29|EURUSD/.test(markup));
      }
      if (index===1 || index===2) {
        const cents = await page.locator('td:last-child').allTextContents();
        const sum = cents.reduce((acc,v)=>acc+Math.round(Number(v.replaceAll(' ',''))*100),0);
        const first = await page.locator('strong').first().innerText();
        assert.equal(sum,Math.round(parseFloat(first)*100));
        totals.push(sum);
      }
      assert.deepEqual(errors,[]);
      await page.close();
    }
    assert.equal(totals[0]-totals[1],-73129);
    console.log(browser.version(), '4 files, 8 layouts, zero external requests');
  } finally { await browser.close(); }
}
verify().catch(e=>{ console.error(e); process.exitCode=1; });
