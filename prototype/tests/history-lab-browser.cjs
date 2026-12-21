/* Open the actual generated directory, allowing only local navigation within its seven files. */
const assert=require('node:assert/strict');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');

async function run(){
  const index=pathToFileURL(path.resolve(__dirname,'../dist/history-lab/index.html')).href;
  const pages=['day','risk','response','execution','stops'];
  const allowed=new Set([index,...[...pages,'day-corrected'].map(p=>new URL(p+'.html',index).href)]);
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try{
    const page=await browser.newPage({offline:true});
    const errors=[];
    page.on('request',req=>{if(!allowed.has(req.url().split('#')[0]))errors.push('Outside lab');});
    page.on('pageerror',e=>errors.push(e.message));
    page.setDefaultTimeout(6000);
    const text=sel=>page.locator(sel).first().innerText();
    const fit=async()=>assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),page.url());
    const check=async (lang,theme)=>{
      assert.equal(await page.locator('html').getAttribute('lang'),lang);
      assert.equal(await page.locator('html').getAttribute('data-theme'),theme);
      assert.match(await text('body'),/DEMO \/ SYNTHETIC DATA/);
      await fit();
    };
    await page.goto(index);
    for(const width of [1360,768,360]){
      await page.setViewportSize({width,height:950});
      const ru=width!==768;
      if(width!==1360){
        await page.locator('#language').click();
        await page.locator('#theme').click();
      }
      const verify=()=>check(ru?'ru':'en',ru?'dark':'light');
      await verify();
      assert.equal(await page.locator('h1 span:visible').count(),1);
      assert.equal(await page.locator('a').count(),5);
      if(process.env.TRADESCOPE_REVIEW)await page.screenshot({path:path.join(process.env.TRADESCOPE_REVIEW,'lab-'+width+'.png'),fullPage:true});
      for(const name of pages){
        await page.locator('a[href^="'+name+'.html"]').click();
        await page.locator('.lab-link').waitFor();
        await verify();
        if(name==='day'){
          const archivePeriod=async(count,booked,closing)=>{
            await page.locator('.posted-details > summary').click();
            const norm=s=>s.replaceAll(',','.');
            const account=async field=>norm(await page.locator('[data-value="'+field+'"] b').last().innerText());
            assert.equal(await account('booked'),booked);
            assert.equal(await account('after'),closing);
            for(const key of ['before','change','value'])assert.equal(await account(key),'N/A');
            assert.equal(await page.locator('.archive-version').count(),count);
            assert.equal(await page.locator('.day-revisions').count(),0);
            const archive=norm(await text('.archive-day'));
            assert.ok(archive.includes('· '+count+' ·')&&archive.includes(booked+' USD'));
            assert.match(archive,/Нет начального снимка|Missing opening snapshot/);
            assert.match(norm(await text('.archive-funding')),/\+100\.00 USD[\s\S]*2024-01-01 09:59:59\.000 LAB-UTC/);
            await page.locator('.period-check > summary').click();
            assert.equal(norm(await text('.external-flow')),'+100.00 USD');
            assert.deepEqual(await page.locator('[data-check=residual] b').allTextContents(),['N/A','N/A']);
            await fit();
          };
          assert.match(await text('[data-value=value]'),/\+7[,.]50/);
          const currentRisk=async booked=>{
            assert.match(await text('.risk-snapshot .swap-notice'),/Проверьте своп|Check swap/);
            await page.locator('.risk-snapshot details summary').click();
            await page.locator('.risk-item[data-v="301"]').click();
            assert.match(await text('.path-low'),/−50[.,]00/);
            assert.match(await text('.path-event'),/−50[.,]00[\s\S]*Ask 100[.,]50/);
            assert.match(await text('.cutoff-reconciliation'),/77[.,]5%/);
            assert.ok(await page.locator('#detail').evaluate(el=>el.scrollWidth<=el.clientWidth));
            await page.locator('#detail [data-k=close]').click();
            await page.locator('.risk-item[data-v="302"]').click();
            const message=await text('.money-path');
            assert.match(message,/своп до смены отчётных суток|Swap recorded before the reporting day changed/);
            assert.ok(message.replace(',','.').includes(booked));
            await page.locator('#detail [data-k=close]').click();
            await page.locator('.risk-snapshot details summary').click();
          };
          await currentRisk('+3.00');
          await page.locator('.posted-details > summary').click();
          assert.match(await text('.archive-day'),/7 · [^\n]*\+7[,.]50 USD/);
          assert.match(await text('.archive-day'),/[0-9a-f]{12} · posted-usd-v2 · period-value-v1/);
          await page.locator('.cost-selected > summary').click();
          const booking=page.locator('.cost-source').filter({hasText:'#13020'});
          await booking.locator('summary').click();
          assert.match(await booking.innerText(),/(Версия проводки|Booking revision) · 0[\s\S]*−1[,.]00/);
          await fit();
          await page.locator('[data-filter=sym]').selectOption('OPEN-BUY');
          await page.locator('.posted-details > summary').click();
          assert.equal(await page.locator('.cost-selected .archive-version').count(),2);
          assert.equal(await page.locator('.cost-outside .archive-version').count(),5);
          assert.match(await text('.archive-day'),/7 · [^\n]*\+7[,.]50 USD/);
          await page.locator('[data-filter=sym]').selectOption('');
          await page.locator('[data-k=older]').click();
          await archivePeriod(12,'+223.00','+6.00');
          await page.locator('.cost-selected > summary').click();
          const openCutoff=async id=>{
            const source=page.locator('[data-booking="'+id+'"]');
            await source.locator('summary').click();
            await source.locator('[data-k=positionAt]').click();
            assert.equal(await page.locator('.position-cutoff .selected-fill').getAttribute('data-fill'),id);
            assert.ok(await page.locator('#detail').evaluate(el=>el.scrollWidth<=el.clientWidth));
          };
          const amounts=async()=> (await page.locator('[data-cutoff] b').allTextContents()).map(v=>v.replace(',','.'));
          await openCutoff('11031');
          assert.deepEqual(await amounts(),['+4.00','+4.00','+6.00','+10.00']);
          const event=()=>text('#detail .path-event');
          const jump=async i=>page.locator('.cutoff-reconciliation button').nth(i).click();
          assert.match(await text('.path-low'),/^−25[.,]00$/);
          assert.match(await text('.cutoff-reconciliation'),/· 0[.,]00 USD[\s\S]*2[\s,]?899 (мс|ms) · 58[.,]0%/);
          assert.equal(await page.locator('.path-summary,.path-final').count(),0);
          assert.match(await event(),/(Срез|Cutoff)[\s\S]*\+10[.,]00[\s\S]*23:59:59.999[\s\S]*Bid 100[.,]10/);
          await jump(0);
          assert.match(await event(),/−25[.,]00[\s\S]*23:59:55.100[\s\S]*Bid 99[.,]75/);
          await jump(1);
          assert.match(await event(),/\+10[.,]00[\s\S]*23:59:57.999/);
          await page.locator('.path-step').press('ArrowRight');
          assert.match(await event(),/#11031[\s\S]*\+4[.,]00[\s\S]*0[.,]6[\s\S]*\+6[.,]00/);
          await jump(2);
          assert.equal(await text('.path-count'),'5 / 5');
          const extremes=()=>page.locator('#detail .extreme strong').allTextContents();
          const points=n=>n+(ru?' пт':' pts');
          assert.deepEqual(await extremes(),[points(25),points(10)]);
          assert.equal(await page.locator('.tick-row').count(),2);
          await page.locator('.mae [data-k=basisTick]').click();
          assert.match(await text('.tick-row:focus'),/23:59:55.100[\s\S]*Bid 99[,.]75/);
          await page.locator('.mfe [data-k=basisTick]').click();
          assert.match(await text('.tick-row:focus'),/23:59:57.999[\s\S]*Bid 100[,.]10/);
          assert.match(await text('.position-cutoff'),/23:59:59.999 LAB-UTC[\s\S]*0[.,]6/);
          assert.doesNotMatch(await text('#detail'),/2024-01-02|11032|\+12[.,]00|\+16[.,]00/);
          assert.equal(await page.locator('.position-cutoff article').count(),2);
          await page.locator('[data-k=fullFromCutoff]').click();
          assert.equal(await page.locator('#detail .execution').count(),3);
          assert.deepEqual(await extremes(),[points(25),points(40)]);
          assert.match(await text('.path-final'),/\+16[.,]00/);
          assert.match(await text('.execution[data-deal="11032"]'),/После среза|After cutoff/);
          await page.locator('#detail [data-k=positionAt]').click();
          assert.deepEqual(await amounts(),['+4.00','+4.00','+6.00','+10.00']);
          await page.locator('#detail [data-k=close]').click();
          assert.ok(await page.locator('[data-booking="11031"][open]').isVisible());
          assert.match(await text('[data-quality=quotes] summary'),/1 \/ 1/);
          assert.match(await text('.risk-checks'),/(Совпали суммы|Amounts matched) · 1/);
          await page.locator('.risk-snapshot details summary').click();
          assert.match(await text('.risk-minimum'),/−25[.,]00 USD[\s\S]*23:59:55\.100/);
          assert.match(await text('.risk-item'),/\+6[.,]00[\s\S]*(Сумма остатка совпала|Floating amount matched)/);
          await fit();
          await page.locator('.risk-item[data-k=positionAt]').click();
          assert.equal(await page.locator('.path-step:focus').inputValue(),'1');
          assert.match(await event(),/−25[.,]00[\s\S]*23:59:55\.100/);
          assert.deepEqual(await extremes(),[points(25),points(10)]);
          await page.locator('#detail [data-k=close]').click();
          await page.locator('.review-report').click();
          assert.match(await text('.report-preview'),/MAE \/ MFE[^\n]*[\s\S]*1 \/ 1/);
          const verified=page.locator('.report-preview details').filter({hasText:/Сумма остатка совпала|Floating amount matched/});
          await verified.locator('summary').click();
          assert.match(await verified.innerText(),/(Сумма остатка совпала|Floating amount matched)[\s\S]*\+6[.,]00/);
          assert.doesNotMatch(await page.locator('.report-preview').textContent(),/No historical quotes|Нет исторических котировок/);
          await page.locator('#detail [data-k=close]').click();
          await page.locator('[data-k=period][data-v=all]').click();
          await archivePeriod(19,'+238.00','−1.50');
          await page.locator('[data-k=period][data-v=day]').click();
          assert.equal(await page.locator('.archive-funding').count(),0);
          await page.locator('.posted-details > summary').click();
          await page.locator('.cost-selected > summary').click();
          await openCutoff('11032');
          assert.deepEqual(await amounts(),['+12.00','+16.00','+16.00']);
          assert.equal(await page.locator('.position-cutoff article').count(),3);
          await page.locator('#detail [data-k=close]').click();
          await page.locator('.source-monitor summary').click();
          await page.locator('[data-k="sourceCase"][data-v="lost"]').click();
          assert.match(await text('[data-source="A"]'),/причина неизвестна|cause unknown/);
          assert.match(await text('[data-source="B"]'),/Есть свежие котировки|Fresh quotes/);
          await page.locator('[data-k="sourceCase"][data-v="stale"]').click();
          assert.match(await text('.source-time'),/снимок устарел|stale snapshot/);
          await fit();
          assert.deepEqual(await page.locator('.day-drawdown .pair b').allTextContents(),ru?['1,00','332,00']:['1.00','332.00']);
          await page.locator('.revision-nav a').click();
          await page.locator('.day-revisions[open]').waitFor();
          await verify();
          assert.match(page.url(),/day-corrected\.html#/);
          assert.match(await text('.revision-nav b'),/Исправленная|Corrected/);
          assert.match(await text('.period-account'),/337[.,]75.*336[.,]25/);
          assert.match(await text('[data-value=value]'),/\+7[.,]25/);
          await currentRisk('+2.75');
          assert.match(await text('.day-revisions summary'),/#13020 · −0[.,]25 USD/);
          const pair=async key=>(await page.locator('[data-correction-field="'+key+'"] b').allTextContents()).map(s=>s.replace(',','.'));
          assert.deepEqual(await pair('commission'),['−1.00','−1.25']);
          assert.deepEqual(await pair('booked'),['+15.00','+14.75']);
          assert.deepEqual(await pair('value'),['+7.50','+7.25']);
          assert.deepEqual(await pair('balance'),['338.00','337.75']);
          assert.deepEqual(await pair('equity'),['336.50','336.25']);
          assert.deepEqual(await page.locator('.day-drawdown .pair b').allTextContents(),ru?['1,25','332,00']:['1.25','332.00']);
          await page.locator('[data-filter=sym]').selectOption('LAB-BUY');
          await page.locator('[data-k=archiveBooking]').click();
          assert.equal(await page.locator('.cost-outside [data-booking="13020"] > summary:focus').count(),1);
          assert.match(await booking.innerText(),/(Версия проводки|Booking revision) · 1[\s\S]*−1[,.]25/);
          assert.equal(await page.locator('[data-filter=sym]').inputValue(),'LAB-BUY');
          await fit();
          await page.locator('[data-k=older]').click();
          await page.locator('.risk-snapshot details summary').click();
          await page.locator('.risk-item[data-low]').click();
          assert.equal(await text('.path-count'),'2 / 5');
          assert.match(await event(),/−25[.,]00/);
          await page.locator('#detail [data-k=close]').click();
          await page.locator('[data-filter=sym]').selectOption('LAB-SELL');
          assert.equal(await page.locator('.risk-minimum,.risk-checks').count(),0);
          await page.locator('[data-k=period][data-v=day]').click();
          await page.locator('[data-filter=sym]').selectOption('');
          await page.locator('[data-k=period][data-v=all]').click();
          await archivePeriod(19,'+237.75','−1.50');
          await page.locator('[data-k=period][data-v=day]').click();
          await page.locator('.day-revisions a').click();
          await page.locator('.day-revisions[open]').waitFor();
          await verify();
          assert.match(page.url(),/day\.html#/);
          assert.match(await text('[data-value=value]'),/\+7[,.]50/);
          await page.locator('[data-k=archiveBooking]').click();
          assert.match(await booking.innerText(),/(Версия проводки|Booking revision) · 0[\s\S]*−1[,.]00/);
        }else if(name==='response'){
          const select=(key,v)=>page.locator('[data-k="'+key+'"][data-v="'+v+'"]').click();
          const values=()=>page.locator('.trace-entry .trace-bar b').allTextContents();
          const ms=n=>n+(ru?' мс':' ms');
          assert.deepEqual(await values(),[ms(1000).replace('1000',ru?'1 000':'1,000'), 'N/A',ms(5),'N/A']);
          assert.match(await text('.trace-summary'),/1 \/ 2[\s\S]*N\/A/);
          await select('traceMode','sync');
          const results=async()=>assert.deepEqual((await values()).map(v=>v.replace(/[,\s]/g,'')),[1000,1020,5,1025].map(v=>ms(v).replace(' ','')));
          await results();
          assert.match(await text('.trace-summary'),/1 \/ 2[\s\S]*2 \/ 2/);
          assert.match(await text('.trace-ping'),/100[\s\S]*3[,.]2 (мс|ms)/);
          await select('readCase','stale');
          assert.match((await text('.trace-ping')).replace(/[,\s]/g,''),/2000(мс|ms)[\s\S]*N\/A[\s\S]*2000/);
          await results();
          await select('readCase','other');
          assert.doesNotMatch(await text('.trace-ping'),/3[,.]2 (мс|ms)/);
          await select('traceMode','async_call');
          await results();
          await page.locator('[data-ticket="2"] button').click();
          assert.match(await text('.focused-order .trace-fields'),/async[\s\S]*2 (мс|ms)[\s\S]*1[,\s]025/);
          await page.locator('#detail [data-k=close]').click();
          await select('traceMode','unrelated');
          assert.match(await text('.trace-fields'),/Другой запрос|Different request/);
          await select('traceMode','conflict');
          assert.match(await text('.trace-fields'),/Конфликт|Conflict/);
          assert.match(await text('.trace-summary'),/1 \/ 2[\s\S]*N\/A/);
          await fit();
          await select('orderView','distribution');
          assert.equal(await page.locator('tbody tr').count(),2);
          assert.match(await text('.order-stats'),/1 \/ 2/);
          await select('orderView','trace');
          assert.match(await text('.trace-fields'),/Конфликт|Conflict/);
        }else if(name==='risk'){
          assert.match(await text('button.winner-row'),/#212[\s\S]*240[,.]00[\s\S]*\+12[,.]00/);
          const ranks=await page.locator('button.winner-row').allTextContents();
          await page.locator('[data-k=rolloverExample]').click();
          assert.match(await text('.path-identity'),/BUY #401/);
          const steps=page.locator('.rollover-jumps button');
          assert.equal(await steps.count(),4);
          for(const [i,expected] of [
            /2024-01-02 00:00:00\.000[\s\S]*−0\.50[\s\S]*\+9\.50/,
            /\+3\.80[\s\S]*−0\.30[\s\S]*\+5\.70/,
            /2024-01-03 00:00:00\.000[\s\S]*−0\.90[\s\S]*−1\.20[\s\S]*\+4\.80/,
            /\+14\.60[\s\S]*0\.00[\s\S]*0\.00/
          ].entries()){
            await steps.nth(i).click();
            assert.match((await text('.path-event')).replaceAll(',','.'),expected);
            assert.ok(await page.locator('#detail').evaluate(el=>el.scrollWidth<=el.clientWidth));
          }
          await page.locator('#detail [data-k=close]').click();
          assert.deepEqual(await page.locator('button.winner-row').allTextContents(),ranks);
        }else if(name==='execution'){
          await page.locator('.execution-profiles summary').click();
          assert.match(await text('.execution-profiles li'),/40 \/ 60/);
          await page.locator('.execution-shift').click();
          await page.locator('[data-k=windowOrders][data-v="base.all"]').click();
          assert.match(await text('.book .heading'),/База|Baseline/);
          assert.match(await text('tbody tr'),/45 (мс|ms)/);
          assert.doesNotMatch(await text('tbody tr'),/N\/A/);
          await page.locator('[data-k=windowOrders][data-v="current.500"]').click();
          assert.match(await text('tbody tr'),/980 (мс|ms)/);
          assert.match(await text('.shift-result'),/\+935/);
          await fit();
        }else{
          assert.match(await text('.stops'),/4 \/ 7/);
          await page.locator('.stops [data-order="501"]').click();
          assert.match(await text('.focused-order .stop-detail'),/80 (мс|ms)/);
          await page.locator('#detail [data-k=close]').click();
        }
        await page.locator('.lab-link').click();
        await page.locator('#language').waitFor();
        await verify();
      }
    }
    assert.deepEqual(errors,[]);
    console.log('HISTORY-45/48/53/54/56/57/58/59/60/61/62/63 passed: 15 round trips, 3 comparisons, funding, cutoff ticks, USD, swaps, RU/EN, no outside requests');
  }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
