import {workshop, benchmark} from './workshop.js';
const $=id=>document.getElementById(id);
const icons={
 overview:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 flow:'M5 6h14M5 18h14M8 6v12M16 6v12M3 4h4v4H3zM17 16h4v4h-4z',
 clock:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 7v5l4 2',
 history:'M3 10a9 9 0 1 1 2 8M3 4v6h6M12 7v5l4 2',
 chart:'M4 4v16h16M9 15v-4M14 15V5M19 15V8',
 book:'M12 6q-6-4-10-1v14q5-3 10 0 5-3 10 0V5q-5-3-10 1v13',
 list:'M9 4H5v17h14V4h-4M9 3h6v4H9zM9 12l2 2 4-4M9 17h6',
 chip:'M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3M19 9h3m-3 6h3',
 layers:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
 help:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M9 9a3 3 0 1 1 4 3q-1 .5-1 2m0 3h.1',
 bolt:'M13 2 4 14h7l-1 8 10-13h-8z', pulse:'M2 12h5l3-9 4 18 3-9h5',
 tune:'M3 6h4m4 0h10M3 12h10m4 0h4M3 18h4m4 0h10M7 4h4v4H7zM13 10h4v4h-4zM7 16h4v4H7z',
 database:'M4 6a8 3 0 1 0 16 0A8 3 0 0 0 4 6v12a8 3 0 0 0 16 0V6M4 12a8 3 0 0 0 16 0',
 play:'M6 4l13 8-13 8z',x:'M6 6l12 12M6 18 18 6',
 code:'M7 7l-5 5 5 5m10-10 5 5-5 5M14 3l-4 18', download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
 copy:'M8 8h12v13H8zM4 16V3h12', pass:'M4 12l5 5L20 6', repair:'M14 4a6 6 0 0 0-5 8l-6 6 3 3 6-6a6 6 0 0 0 8-7l-4 3-3-3 3-4z',
 shield:'M12 2 3 6v6q1 7 9 10 8-3 9-10V6zM8 12l3 3 5-6',switch:'M3 7h16l-4-4m6 14H5l4 4',
 stop:'M4 4h16v16H4zM8 12h8',target:'M3 12h18M12 3v18M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0'
};
const icon=name=>`<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[name]}"/></svg>`;
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
const list=q=>[...document.querySelectorAll(q)];
list('[data-icon]').forEach(e=>e.insertAdjacentHTML('afterbegin',icon(e.dataset.icon)));
const taskTitles=['Available bikes','Overlapping rentals','Net payments','Balanced orders','Latest ticket status','Reopened tickets','Two-hop destinations','One-way routes','All required skills','One missing skill','Second-highest stock','Above-average stock'];
const policies={diagnostic:'Guided repair · Qwen3',cautious:'Cautious routing',joint:'Joint expected utility',votes:'Pairwise voting',draft:'Draft only',switch:'Switch model',repair:'Same-model repair',qwen2:'Always revise with Qwen2',qwen3:'Always revise with Qwen3'};
const hints={diagnostic:'Send one failing example to Qwen3 to guide the correction.',cautious:'Choose the highest utility action, including withholding the answer.',joint:'Compare the estimated reward of repair and switch.',votes:'Use observed wins between repair and switch.',draft:'Check the first draft without spending another model call.',switch:'Ask the other model for a revision after failure.',repair:'Retry with the starting model after a failed check.'};
Object.assign(policies,{rpc:'Pairwise logistic',ridge:'Utility regression'});
Object.assign(hints,{rpc:'Rank three revisions from public checks. Uses time limits and relative wins, without a time price.',ridge:'Predict each revision’s reward after estimated time cost. Stop when none is positive.'});
const statuses={running:'Running',cancelling:'Cancelling',cancelled:'Cancelled',public_pass:'Checks passed',abstain:'Withheld',failed:'Run failed'};
const model=m=>m==='qwen3:8b'?'Qwen3 8B':'Qwen2 7B';
let setup,display,live=false,active=null,view='sql',gpu={},names={},currentPage='play',waiting=false;
const isRunning=r=>['running','cancelling'].includes(r?.status);
const duration=t=>t==null?'—':t<1000?Math.round(t)+' ms':(t/1000).toFixed(1)+' s';
const badge=(state,text=statuses[state]||state)=>'<span class="badge '+state+'">'+esc(text)+'</span>';
async function api(path,body){
 const r=await fetch('/api/'+path,body?{method:'POST',headers:{'Content-Type':'application/json','X-Relay-Key':setup.key},body:JSON.stringify(body)}:{});
 const json=await r.json();
 if(!r.ok)throw Error(typeof json.detail==='string'?json.detail:'Review the run settings.');
 return json;
}
function alertUser(e){$('alert').hidden=!e;$('alert').textContent=e?e.message:''}
function modal(title,html){$('dialogTitle').textContent=title;$('dialogBody').innerHTML=html;if(!$('dialog').open)$('dialog').showModal()}
$('close').onclick=()=>$('dialog').close();
$('help').onclick=()=>modal('How to use RelayRank','<h3>Replay or run live</h3><p>Replay uses recorded SQL and runs the checks locally. Live starts the installed, pinned Qwen models through Ollama. Cold starts can take several minutes.</p><h3>Read the path</h3><p>The first candidate gets four checks. After a failure, the policy can revise or stop. Strict mode runs up to eight more database checks before release.</p><h3>Inspect the result</h3><p>Checks passed means the selected fixtures passed. Finite tests cannot certify arbitrary SQL. Use Checks for expected versus returned IDs, Event log for timing, and Export for JSON.</p><p>Ctrl + Enter starts a run. The history stores the latest 100 runs on this computer. A cancellation discards output after the current generation returns.</p>');
$('schema').onclick=()=>modal('SQLite schema','<pre>'+esc(setup.schemas[$('task').value.split('.')[0]].replaceAll('; ',';\n\n'))+'</pre><p>Only predefined synthetic tasks are available. Each result should be a single column of unique, ascending IDs.</p>');
function hintsFor(){
 $('prompt').textContent=setup.tasks[$('task').value];
 $('hint').textContent=hints[$('policy').value]||'Ask the specified model for a revision only after a failed check.';
 $('runText').innerHTML=icon('play')+(live?'Run live':'Run replay');
 $('runHint').textContent=live?'Runs locally through Ollama. Loading weights may take several minutes.':'Uses saved SQL. No model is loaded.';
 list('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.mode===(live?'live':'replay')));
}
function apply(s={}){
 HTMLFormElement.prototype.reset.call($('settings'));
 Object.entries({task:'support.latest',first:'qwen3:8b',policy:'diagnostic',...s}).forEach(([k,v])=>{
  const field=$('settings').elements.namedItem(k);
  if(field){if(field.type==='checkbox')field.checked=v;else field.value=v}
 });
 live=!!s.live;hintsFor();
}
function settings(){
 const obj=Object.fromEntries(new FormData($('settings')));
 for(const k of ['calls','deadline_s','price','harm','repair_s','switch_s'])obj[k]=Number(obj[k]);
 return {...obj,live,strict:$('strict').checked};
}
function busy(b){
 $('config').disabled=b;$('reset').disabled=b;$('submit').hidden=b;$('cancel').hidden=!b;$('cancel').disabled=false;
 $('cancel').textContent='Cancel run';
 list('[data-mode]').forEach(e=>e.disabled=b||(e.dataset.mode==='live'&&!setup.ollama));
}
function eventText(e){
 switch(e.kind){
 case 'start':return e.mode==='live'?'Starting private Ollama session':'Reading saved responses';
 case 'generate':return 'Request '+e.attempt+' · '+model(e.model);
 case 'candidate':return model(e.model)+' returned '+(e.tokens??'—')+' tokens';
 case 'checks':return e.checks.filter(c=>c.verdict==='pass').length+'/4 public checks passed';
 case 'decision':return e.action+' · '+e.reason;
 case 'gate':return e.passed?'All extra checks passed':'Stopped at extra fixture '+e.key;
 case 'finish':return statuses[e.state];
 default:return e.kind;
 }
}
function render(r){
 if(r.status==='ready'){
  display=null;
  $('path').innerHTML='<p class="pad">Run a query to see each routing step.</p>';
  $('status').textContent='Ready';$('status').className='badge';
  $('rationale').textContent='Choose a task, policy and model call limit.';
  $('metrics').replaceChildren();$('export').disabled=true;
  $('results').textContent='SQL, checks and events appear after a run.';
  return;
 }
 display=r;
 const events=r.events, all=k=>events.filter(e=>e.kind===k), start=all('generate'),cand=all('candidate'),tests=all('checks'),dec=all('decision')[0],gate=all('gate')[0];
 const running=isRunning(r),pass=r.status==='public_pass',end=!running,n=start.length;
 const good=check=>check?.checks.filter(t=>t.verdict==='pass').length||0;
 const step=(yes,done)=>yes?'done':done?'active':'';
 const request=dec?.action,revision=['repair','switch'].includes(request);
 const nodes=[['database','Task',r.settings.task.split('.')[0],'done'],
 ['chip','Draft',model(r.settings.first),step(cand[0],running)],
 ['list','Verify',tests[0]?good(tests[0])+'/4 passed':'4 checks',tests[0]&&good(tests[0])<4?'done warn':step(tests[0],cand[0]&&running)],
 [request==='switch'?'switch':revision?'repair':'flow',revision?request==='switch'?'Switch':'Repair':'Route',revision?model(start[1]?.model||r.settings.first):request==='draft'?'Keep draft':request==='abstain'?'Stop':'Policy',step(dec&&(!revision||cand[1]),running&&dec)],
 [pass?'shield':end?'stop':'target',pass?'Release':end?'Stop':'Result',pass?(gate?'Strict pass':'Public pass'):running?'Pending':statuses[r.status],pass?'final':end?'warn':running&&tests.length&&(!revision||cand[1])?'active':'']];
 $('path').innerHTML=nodes.map(([i,a,b,c])=>'<div class="node '+c+'"><i>'+icon(i)+'</i><strong>'+a+'</strong><span>'+esc(b)+'</span></div>').join('');
 $('status').className='badge '+r.status;$('status').textContent=statuses[r.status];
 const rule=policies[r.settings.policy];
 let reason=r.message||dec?.reason||'';
 if(running)reason=r.status==='cancelling'?'Stopping after the current request':events.length?eventText(events.at(-1)):'Starting';
 $('rationale').innerHTML='<b>'+esc(names[r.settings.task])+'</b> · '+(r.settings.live?'Live':'Replay')+' · '+esc(rule)+'<br>'+esc(reason);
 const ms=running?Math.max(0,Date.now()-Date.parse(r.started)):r.duration_ms;
 const metrics=[['Model calls',n+' / '+r.settings.calls],['Run time',duration(ms)],['Last check',tests.length?good(tests.at(-1))+' / 4':'—'],['Extra checks',gate?(gate.passed?'8 / 8':'Failed'):'—']];
 $('metrics').innerHTML=metrics.map(([a,b])=>'<div><small>'+a+'</small><b>'+b+'</b></div>').join('');
 $('export').disabled=running;
 output();
}
function output(){
 list('[data-show]').forEach(e=>e.setAttribute('aria-pressed',e.dataset.show===view));
 if(!display)return;
 const r=display,events=r.events,candidates=events.filter(e=>e.kind==='candidate'),candidate=candidates.at(-1),gate=events.find(e=>e.kind==='gate');
 let html='';
 if(view==='events'){
   html='<div class="events">'+events.map(e=>'<time>'+duration(e.ms)+'</time><span>'+esc(eventText(e))+'</span>').join('')+'</div>';
   const d=events.find(e=>e.kind==='decision');
   if(d?.ranking){
    html+='<h3>Revision ranking</h3><p class="muted">'+d.support+' training starts · '+(r.settings.policy==='rpc'?'Pairwise votes':'Predicted net utility')+'</p>'+
     d.ranking.map((name,i)=>'<div class="rankrow"><span>'+ (i+1)+'. '+esc(name)+'</span><b>'+d.scores[name].toFixed(4)+'</b></div>').join('');
   }
   if(d?.scores)html+='<details><summary>Decision evidence</summary><pre>'+esc(JSON.stringify(d,null,2))+'</pre></details>';
 }else if(view==='checks'){
   for(const e of events.filter(x=>x.kind==='checks')){
    html+='<h3>Attempt '+e.attempt+' · '+model(e.model)+'</h3><div class="scroll"><table><thead><tr><th>Fixture</th><th>Expected</th><th>Observed</th><th>Verdict</th></tr></thead><tbody>'+e.checks.map(t=>'<tr><td>'+t.name+'</td><td>'+JSON.stringify(t.expected)+'</td><td>'+(t.observed===null?'Invalid':JSON.stringify(t.observed))+'</td><td>'+badge(t.verdict)+'</td></tr>').join('')+'</tbody></table></div>';
   }
   if(gate)html+='<p class="muted">'+(gate.passed?'All eight extra fixtures passed.':'Extra fixture '+gate.key+' expected '+JSON.stringify(gate.expected)+' but received '+JSON.stringify(gate.observed)+'.')+'</p>';
 }else if(candidate){
   const sql=candidate.sql||'No usable SQL returned';
   const formatted=sql.replace(/\s+(FROM|WHERE|ORDER BY|GROUP BY|LEFT JOIN|JOIN|HAVING|AND|UNION)\s+/gi,'\n$1 ');
   const title=r.result?.answer?'Checked SQL':isRunning(r)?'Candidate':'Rejected candidate';
   html='<div class="editor"><div class="flex"><span>'+title+' · '+model(candidate.model)+'</span>'+(r.result?.answer?'<button id="copy" class="bare">'+icon('copy')+'Copy SQL</button>':'')+'</div><pre>'+formatted.split('\n').map(l=>'<span>'+esc(l).replace(/\b(SELECT|DISTINCT|FROM|WHERE|ORDER BY|GROUP BY|AS|DESC|ASC|MAX|JOIN|INNER|LEFT|COUNT|EXISTS|NOT|IS|NULL|HAVING|AND|OR|AVG|SUM|ON|IN)\b/gi,'<em>$1</em>').replace(/\b(\d+)\b/g,'<b>$1</b>')+'</span>').join('')+'</pre></div>';
   if(candidates.length>1)html+='<details><summary>Compare first draft · '+model(candidates[0].model)+'</summary><pre>'+esc(candidates[0].sql||'Empty response')+'</pre></details>';
   if(!r.result?.answer&&!isRunning(r))html+='<p class="muted">No answer released. The candidate is shown for diagnosis only.</p>';
 }
 $('results').innerHTML=html||'<p role="status">'+(isRunning(r)?'Waiting for the model response…':'No candidate was returned.')+'</p>';
 if($('copy'))$('copy').onclick=async()=>{try{await navigator.clipboard.writeText(r.result.answer);$('copy').textContent='Copied'}catch{modal('Copy SQL','<pre>'+esc(r.result.answer)+'</pre>')}};
}
async function observe(id){
 active=id;busy(true);view='sql';
 try{
  while(active===id){
   const r=await api('runs/'+id);render(r);
   if(!isRunning(r))break;
   await new Promise(ok=>setTimeout(ok,450));
  }
 }finally{active=null;busy(false);if(currentPage==='history')historyView()}
}
async function start(){
 if(active||waiting)return;
 waiting=true;alertUser(null);
 const s=settings();busy(true);
 try{const r=await api('runs',s);await observe(r.id)}
 catch(e){alertUser(e);busy(false)}
 finally{waiting=false}
}
async function historyView(){
 const rows=await api('runs'),mode=$('filter').value;
 $('historyList').innerHTML='<table><thead><tr><th>Task</th><th>Started</th><th>Mode</th><th>Policy</th><th>Time</th><th>Result</th></tr></thead><tbody>'+rows.filter(r=>mode==='all'||mode===(r.settings.live?'live':'replay')).map(r=>'<tr><td><button class="link" data-open="'+r.id+'">'+esc(names[r.settings.task])+'</button></td><td>'+new Date(r.started).toLocaleString()+'</td><td>'+(r.settings.live?'Live':'Replay')+'</td><td>'+policies[r.settings.policy]+'</td><td>'+duration(r.duration_ms)+'</td><td>'+badge(r.status)+'</td></tr>').join('')+'</tbody></table>';
 if(!$('historyList').querySelector('button'))$('historyList').innerHTML='<p class="pad">No saved runs for this filter.</p>';
 list('[data-open]').forEach(b=>b.onclick=async()=>{
  if(active){alertUser(Error('Wait for the current run or cancel it in Playground.'));return}
  try{const r=await api('runs/'+b.dataset.open);apply(r.settings);view='sql';render(r);location.hash='play';if(isRunning(r))await observe(r.id)}catch(e){alertUser(e)}
 });
}
async function navigate(){
 currentPage=['play','history','bench','week','quiz','ranking','research'].includes(location.hash.slice(1))?location.hash.slice(1):'overview';
 if(currentPage!=='week')document.querySelector('#week video').pause();
 list('main section').forEach(s=>s.hidden=s.id!==currentPage);
 list('nav a').forEach(a=>{if(a.hash==='#'+currentPage){a.setAttribute('aria-current','page');$('crumb').textContent=a.textContent}else a.removeAttribute('aria-current')});
 document.title='RelayRank · '+$('crumb').textContent;
 alertUser(null);
 try{
  if(currentPage==='overview'){
   const {mountDashboard}=await import('./dashboard.js');
   const data=await api('week4');
   mountDashboard($('overview'),data,{operations:()=>api('operations'),replay:async spec=>{
    if(active||waiting){alertUser(Error('Wait for the current run to finish.'));return}
    apply(spec);location.hash='play';await start();
   }});
  }
  if(currentPage==='research'){
   const {mountJournal}=await import('./journal.js');
   await mountJournal($('research'),api,esc);
  }
  if(currentPage==='history')await historyView();
  if(currentPage==='bench')await benchmark(api,policies);
  if(currentPage==='ranking'){
   const {rankingLab}=await import('./ranking.js');
   await rankingLab(api,policies);
  }
  if(['week','quiz'].includes(currentPage))await workshop(api,esc);
 }catch(e){if(currentPage==='overview')$('overview').textContent='Check that Studio v4 is running and reload this page.';alertUser(e)}
 window.scrollTo(0,0);
}
async function monitor(){
 try{
  gpu=await api('gpu');const c=gpu.card;
  $('serverLabel').textContent='Local server';$('serverDot').classList.add('on');
  $('gpuDot').classList.toggle('on',!!c);
  $('device').textContent=c?c.name.replace('NVIDIA GeForce ','').replace(' Laptop GPU',''):'Telemetry unavailable';
  $('mini').textContent=c?'GPU '+c.load+'% · '+c.temp+'°C':'GPU unavailable';
  $('load').textContent=c?c.load+'%':'—';$('temp').textContent=c?c.temp+'°C':'—';
  $('ram').textContent=c?(c.used/1024).toFixed(1)+' / '+(c.total/1024).toFixed(1)+' GB':'—';
  $('memory').value=c?c.used*100/c.total:0;
  const pts=gpu.samples.map((s,i)=>(200-(gpu.samples.length-1-i)*200/34).toFixed(1)+','+(44-.42*s.load).toFixed(1));
  const d=pts.length?'M'+pts.join(' L'):'';
  $('line').setAttribute('d',d);$('fill').setAttribute('d',d?d+' L200,45 L'+pts[0].split(',')[0]+',45 Z':'');
  if($('telemetry'))showCard();
 }catch{$('serverLabel').textContent='Disconnected';$('serverDot').classList.remove('on');$('gpuDot').classList.remove('on');$('device').textContent='Last reading · offline'}
 finally{setTimeout(monitor,2500)}
}
function showCard(){
 const c=gpu.card;
 $('telemetry').innerHTML=c?'<h3>'+esc(c.name)+'</h3><p>'+c.load+'% utilization · '+c.temp+'°C · '+c.used+' of '+c.total+' MiB allocated</p><p>Read from NVIDIA SMI every 2.5 seconds. These readings include other applications.</p>':'<p>GPU telemetry unavailable. Replay works without an NVIDIA device.</p>';
}
$('gpuView').onclick=()=>{modal('Local system','<div id="telemetry"></div><p>Ollama CLI '+(setup.ollama?'detected. Model versions are checked on each live run.':'unavailable. Use replay.')+'</p>');showCard()};
$('settings').onsubmit=e=>{e.preventDefault();start()};
$('settings').onchange=hintsFor;
$('settings').addEventListener('invalid',()=>{$('more').open=true},true);
$('cancel').onclick=async()=>{if(active){$('cancel').disabled=true;$('cancel').textContent='Cancelling…';try{await api('runs/'+active+'/cancel',{})}catch(e){alertUser(e)}}};
$('reset').onclick=()=>apply();
$('tryRpc').onclick=async()=>{
 if(active||waiting){alertUser(Error('A run is already in progress. Check Playground first.'));return}
 apply({policy:'rpc'});location.hash='play';await start();view='events';output();
};
$('filter').onchange=$('refresh').onclick=()=>historyView().catch(alertUser);
$('export').onclick=()=>{
 if(!display)return;
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(display,null,2)],{type:'application/json'}));a.download='RelayRank-'+display.id.slice(0,8)+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),500);
};
list('[data-mode]').forEach(b=>b.onclick=()=>{live=b.dataset.mode==='live';hintsFor()});
list('[data-show]').forEach(b=>b.onclick=()=>{view=b.dataset.show;output()});
document.addEventListener('keydown',e=>{if(e.ctrlKey&&e.key==='Enter'&&currentPage==='play'&&!$('dialog').open&&!active)$('settings').requestSubmit()});
async function init(){
 setup=await api('setup');
 if(!setup.policies.includes('rpc')){
  $('config').disabled=true;$('submit').disabled=true;$('reset').disabled=true;
  throw Error('This window is connected to an older Studio server. Start the current launcher and open http://127.0.0.1:8794/.');
 }
 Object.keys(setup.tasks).forEach((id,i)=>{names[id]=taskTitles[i];$('task').add(new Option(names[id],id))});
 setup.models.forEach(m=>$('first').add(new Option(model(m),m)));
 for(const [id,label] of Object.entries(policies))$('policy').add(new Option(label,id));
 apply();busy(false);monitor();window.onhashchange=navigate;await navigate();
 const rows=await api('runs'),running=rows.find(isRunning);
 if(running){apply(running.settings);await observe(running.id)}
 else{
  const example=rows.find(r=>!r.settings.live && r.settings.task==='support.latest' && r.settings.first==='qwen3:8b' && r.settings.calls===2 && r.settings.policy==='diagnostic' && r.settings.strict && r.status==='public_pass');
  if(example){apply(example.settings);render(await api('runs/'+example.id))}
  else if(currentPage==='play')await start();
  else render({events:[],status:'ready',settings:settings(),message:'Set your budget and run a replay.'});
 }
}
init().catch(alertUser);
