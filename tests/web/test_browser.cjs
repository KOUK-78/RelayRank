// Run against an isolated Studio instance. Never touch the learner's history.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {spawn} = require('node:child_process');
const {once} = require('node:events');
const {createInterface} = require('node:readline');
const {chromium} = require('playwright');

const serve = `
import sys
from deploy import listener
from studio import create_app
with listener(create_app(":memory:"), "127.0.0.1", 0) as (url, _):
    print(url, flush=True)
    sys.stdin.readline()
`;

async function verify(browser,url,width,offline) {
  const page = await browser.newPage({viewport:{width,height:940}});
  page.setDefaultTimeout(12000);
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('response', r => {if (r.status()>=400) errors.push(r.status()+' '+r.url())});
  page.on('console', m => {if (m.type()==='error') errors.push(m.text())});
  const at = s => page.locator(s);
  const fit = async name => {
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    assert.ok(overflow <= 1, name+' exceeds viewport by '+overflow+'px');
    if(process.env.RELAY_QA_DIR) {
      const file = path.join(process.env.RELAY_QA_DIR, 'rr-'+name+'-'+width+'.png');
      await page.screenshot({path:file});
    }
  };
  const go = async hash => {
    await at('nav a[href="#'+hash+'"]').click();
    await at('section#'+hash).waitFor();
  };
  try {
    await page.goto(url);
    await at('.rr-timings').waitFor();
    assert.equal(await at('.rr-map button').count(),6);
    assert.equal(await at('.rr-table [data-policy]').count(),11);
    assert.equal(await at('.rr-stats strong').first().innerText(),'4 / 24');
    assert.equal(await at('.rr-pilot tbody tr').count(),2);
    assert.equal(await at('.rr-pilot tbody td').last().innerText(),'Undefined');
    const study = at('#rr-study');
    const evidence = at('.rr-study');
    for (const [name, expected] of Object.entries({
      'transfer-geography':'50.0% risk','transfer-restaurants':'Undefined risk',
      'followup-geography':'One col','followup-restaurants':'One col',
      'transfer-development':'7 / 7','transfer-extension':'5 / 5','transfer-bird':'32 / 32',
      bird_40:'51 / 58', bird_full:'65 / 70', extension:'27 / 30', development:'27 / 30',
      paired:'Undefined risk', catalog:'19.74 ms', power:'92.05%',
      strict:'5 / 48', deadline:'2 / 48', public:'16.7% risk'
    })) {
      await study.selectOption(name);
      assert.ok((await evidence.innerText()).includes(expected),name+' research metric');
      await fit('study-'+name);
    }
    await study.selectOption('bird_40');
    await fit(offline?'report':'overview');
    assert.equal(await at('.rr-pair').count(),11);
    assert.equal(await at('#rr-policy').inputValue(),'diagnostic');
    assert.match(await at('#rr-breakdown').innerText(),/16\.7%/);
    await at('[data-pair="draft"]').click();
    assert.equal(await at('#rr-policy').inputValue(),'draft');
    assert.match(await at('#rr-breakdown').innerText(),/8\.3%/);
    await at('#rr-measure').selectOption('calls');
    assert.match(await at('[data-pair="draft"]').getAttribute('aria-label'),/strict gate 24, public only 24/);
    await at('#rr-policy').selectOption('diagnostic');
    assert.equal(await at('[data-pair="diagnostic"]').getAttribute('aria-pressed'),'true');
    await at('#rr-measure').selectOption('wrong');
    assert.match(await at('[data-pair="diagnostic"]').getAttribute('aria-label'),/strict gate 0, public only 3/);
    await at('#rr-measure').selectOption('released');
    await at('[data-gate="public"]').click();
    assert.match(await at('#rr-breakdown').innerText(),/42\.9%/);
    assert.match(await at('#rr-breakdown').innerText(),/29\.2%/);
    assert.match(await at('.rr-inspect').innerText(),/released 7 of 24/);
    await at('[data-policy="ridge"]').click();
    assert.equal(await at('#rr-policy').inputValue(),'ridge');
    assert.match(await at('.rr-inspect').innerText(),/Ridge regression/);
    await at('#rr-sort').selectOption('calls');
    assert.equal(await at('.rr-table [data-policy]').first().getAttribute('data-policy'),'draft');
    const download = page.waitForEvent('download');
    await at('#rr-export').click();
    const csv = fs.readFileSync(await (await download).path(),'utf8').trim().split(/\r?\n/);
    assert.equal(csv.length,12);
    assert.ok(csv[1].startsWith('draft,false,'));
    for (const [id,outcome] of [['0','Release'],['1','Withhold'],['2','Withhold']]) {
      await at('#rr-scenario').selectOption(id);
      await at('[data-stage="5"]').click();
      assert.match(await at('[data-stage="5"]').innerText(), new RegExp(outcome));
      if (offline) {
        await at('#rr-replay').click();
        await at('#explorer[open]').waitFor();
        const outcomeText = await at('#offlineResult').innerText();
        assert.match(outcomeText, id==='0'?/Checked SQL/:/Withheld/);
        if (id==='0') {
          await at('#choices [name="policy"]').selectOption('rpc');
          assert.equal(await at('#offlineResult li').count(),3);
          await at('#choices [name="calls"]').selectOption('1');
          assert.match(await at('#offlineResult').innerText(),/Withheld/);
        }
        if (id==='2') {
          assert.match(outcomeText,/fixture 2006/);
          await at('#choices [name="strict"]').selectOption('0');
          assert.match(await at('#offlineResult').innerText(),/Checked SQL/);
          await fit('explorer');
        }
        await at('#closeExplorer').click();
        continue;
      }
      await at('#rr-replay').click();
      await at('#status.'+(id==='0'?'public_pass':'abstain')).waitFor();
      await at('#submit').waitFor();
      assert.equal(await at('#copy').count(), id==='0'?1:0);
      assert.equal(await at('#task').inputValue(), id==='2'?'inventory.second':'support.latest');
      assert.equal(await at('#calls').inputValue(),id==='1'?'1':'2');
      await at('[data-show="checks"]').click();
      assert.equal(await at('#results tbody tr').count(),id==='0'?8:4);
      if (id==='2') assert.match(await at('#results').innerText(),/expected \[2,5\]/);
      await fit('play-'+id);
      await go('overview');
      await at('#rr-replay').waitFor();
    }
    if (!offline) {
      await go('ranking');
      await at('#dayPicker [data-i="2"]').click();
      assert.match(await at('#dayContent').innerText(),/10 \//);
      await fit('ranking');
      await at('#tryRpc').click();
      await at('#results .rankrow').first().waitFor();
      assert.equal(await at('#results .rankrow').count(),3);
      assert.match(await at('#results .rankrow').first().innerText(),/diagnostic/);
      await go('week');
      await at('#lessons details').first().waitFor();
      assert.equal(await at('#lessons details').count(),7);
      await at('#lessons summary').first().click();
      await fit('week');
      await go('quiz');
      assert.equal(await at('#quizForm fieldset').count(),10);
      await fit('quiz');
      await go('history');
      await at('#historyList button').first().waitFor();
      assert.ok(await at('#historyList button').count()>=4);
      await go('bench');
      await at('#benchView tbody').waitFor();
      assert.equal(await at('#benchView tbody tr').count(),11);
      await fit('bench');
      await go('research');
      await at('#j-live progress').waitFor();
        if(await at('#j-study option[value="router_v5/report.json"]').count()){
          await at('#j-study').selectOption('router_v5/report.json');
          assert.equal(await at('#j-focus').inputValue(),'v5');
          assert.equal(await at('#j-base').inputValue(),'tabpfn');
          assert.equal(await at('#j-group').inputValue(),'extension');
          assert.match(await at('#j-total').innerText(),/200/);
          await at('#j-group').selectOption('all');
          assert.match(await at('#j-total').innerText(),/400/);
          await fit('hybrid');
          await at('#j-study').selectOption('router_v2/report.json');
        }
        if(await at('#j-study option[value="router_v4/report.json"]').count()){
          await at('#j-study').selectOption('router_v4/report.json');
          assert.equal(await at('#j-focus').inputValue(),'v4');
          assert.match(await at('#j-source').innerText(),/both audit copies/);
          assert.match(await at('#j-total').innerText(),/200/);
          await at('#j-base').selectOption('rule');
          await fit('patterns');
          await at('#j-study').selectOption('router_v2/report.json');
        }
        if(await at('#j-study option[value="router_v3/report.json"]').count()){
          await at('#j-study').selectOption('router_v3/report.json');
          assert.equal(await at('#j-focus').inputValue(),'rule');
          assert.match(await at('#j-source').innerText(),/3 BIRD dev/);
          await at('#j-group').selectOption('bird');
          assert.match(await at('#j-total').innerText(),/461/);
          await at('#j-focus').selectOption('equal_tabpfn');
          await at('#j-base').selectOption('equal_logistic');
          await fit('transfer');
          await at('#j-study').selectOption('router_v2/report.json');
        }
      if(await at('#j-study').inputValue()==='router_v2/report.json'){
        assert.equal(await at('#j-focus').inputValue(),'intersection');
        assert.match(await at('#j-source').innerText(),/Exploratory replay/);
        assert.match(await at('#j-summary').innerText(),/12.79%/);
        await fit('tabpfn');
        await at('#j-focus').selectOption('rank_tabpfn');
        await at('#j-base').selectOption('rank_logistic');
        assert.match(await at('#j-summary').innerText(),/\+22/);
        await at('#j-group').selectOption('bird');
        assert.match(await at('#j-summary').innerText(),/37.5%/);
        await at('#j-study').selectOption('study_release1/report.json');
      }
      if(await at('#j-study').inputValue()==='study_release1/report.json'){
        assert.equal(await at('#j-focus').inputValue(),'learned');
        assert.match(await at('#j-total').innerText(),/1169/);
        await fit('original');
        await at('#j-study').selectOption('router_v1/report.json');
      }
      await at('#j-rows [data-method="adaptive"]').waitFor();
      assert.match(await at('#j-live').innerText(), /GPU utilization/i);
      assert.match(await at('#j-live').innerText(), /Estimated finish/i);
      await at('#j-intake summary').click();
      assert.match(await at('#j-intake').innerText(), /669 held out/);
      await at('#j-intake summary').click();
      assert.match(await at('#j-summary').innerText(), /-13/);
      await fit('research');
      await at('#j-group').selectOption('bird');
      await at('#j-rows [data-method="filtered"]').click();
      assert.match(await at('#j-summary').innerText(), /Undefined/);
      await at('#j-axis').selectOption('risk');
      await at('#j-base').selectOption('switch');
      await fit('bird');
      await at('#j-study').selectOption('router_v1/strict.json');
      await at('#j-focus').selectOption('diagnostic');
      await at('#j-base').selectOption('lr');
      assert.match(await at('#j-summary').innerText(), /Equal recorded SQL calls/);
      await at('#j-plot button').last().click();
      await at('#j-reload').click();
      await at('#j-reload:enabled').waitFor();
      assert.ok(await at('#j-checks button').count()>=1);
    }
    assert.deepEqual(errors,[]);
    console.log((offline?'Offline report':'Studio')+' passed at '+width+'px');
  } finally {
    await page.close();
  }
}

async function main() {
  const browser = await chromium.launch({executablePath:process.env.RELAY_CHROMIUM});
  const server = spawn(process.env.RELAY_PYTHON || 'python',['-c',serve],
    {stdio:['pipe','pipe','inherit'],windowsHide:true});
  const finished = once(server,'close');
  try {
    const lines = createInterface({input:server.stdout});
    const {value:url} = await lines[Symbol.asyncIterator]().next();
    assert.match(url || '',/^http:\/\/127\.0\.0\.1:\d+$/);
    for (const width of [1440,390]) {
      await verify(browser,url,width,false);
      if (process.argv[2]) await verify(browser,pathToFileURL(process.argv[2]).href,width,true);
    }
  } finally {
    server.stdin.end();
    await browser.close();
    const [code] = await finished;
    assert.equal(code,0,'Studio must shut down cleanly after browser testing');
  }
}
main().catch(e => { console.error(e); process.exitCode=1 });
