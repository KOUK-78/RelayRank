// This module also powers the standalone view. Only recorded data goes into the export.
const labels={draft:'Draft only',repair:'Same-model repair',switch:'Switch model',qwen2:'Qwen2 revision',
 qwen3:'Qwen3 revision',votes:'Pairwise voting',joint:'Joint utility',cautious:'Cautious routing',
 diagnostic:'Guided repair',rpc:'Logistic ranking',ridge:'Ridge regression'};
const escapeText=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
const percent=x=>x==null?'Undefined':(x*100).toFixed(1)+'%';
const ms=n=>n==null?'—':n.toFixed(2)+' ms';
const one=(root,selector)=>root.querySelector(selector);
const glyphs={
  export:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  play:'M7 4v16l13-8Z',
  verified:'M21 12a9 9 0 1 1-6-8.5M8 11l4 4 9-10',
  held:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M9.5 9v6m5-6v6',
  calls:'M12 2 2 7l10 5 10-5ZM2 12l10 5 10-5M2 17l10 5 10-5',
  clock:'M20 14a8 8 0 1 1-16 0 8 8 0 0 1 16 0M12 14l3-4M9 2h6m-3 0v3m6 3 2-2'
};
const symbol=key=>`<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="${glyphs[key]}"/></svg>`;
const metric=(key,title,value,note)=>`<div class="rr-card rr-${key}"><span>${title}</span><i>${symbol(key)}</i><strong>${value}</strong><small>${note}</small></div>`;
const shortNames={draft:'Draft',repair:'Repair',switch:'Switch',qwen2:'Qwen2',qwen3:'Qwen3',votes:'Votes',joint:'Joint',cautious:'Cautious',diagnostic:'Guided',rpc:'Logistic',ridge:'Ridge'};
const gateSwitch=()=>`<div class="rr-toggle" role="group" aria-label="Gate settings"><button type="button" data-gate="strict">Strict gate</button><button type="button" data-gate="public">Public only</button></div>`;
function overviewCharts(){
 return `<div class="rr-visuals">
 <article class="rr-panel rr-chart"><div class="rr-head">
 <div><h2>Policy comparison</h2><div class="rr-key"><span>Strict gate</span><span>Public only</span></div></div>
 <select id="rr-measure" aria-label="Chart metric"><option value="released">Releases</option><option value="verified">Verified</option><option value="wrong">Wrong</option><option value="calls">Model calls</option></select>
 </div><div class="rr-chart-scroll"><div class="rr-plot" role="group" aria-label="Select a policy to inspect"></div></div></article>
 <article class="rr-panel rr-outcomes"><div class="rr-head"><h2>Outcomes</h2><select aria-label="Selected policy" id="rr-policy">${Object.entries(labels).map(([key,title])=>`<option value="${key}">${title}</option>`).join('')}</select></div>
 <div id="rr-breakdown" aria-live="polite"></div></article></div>`;
}
function plotPolicies(root,data,focus){
 const field=one(root,'#rr-measure').value;
 const get=row=>field==='released'?row.n-row.withheld:row[field];
 const ceiling=Math.max(4,Math.ceil(Math.max(...data.policies.map(get))/4)*4);
 const grid=Array.from({length:5},(_,i)=>`<div class="rr-gridline" style="bottom:${i*25}%"><span>${ceiling*i/4}</span></div>`).join('');
 const bars=data.policies.filter(r=>r.strict).map(row=>{
  const key=row.policy, other=data.policies.find(x=>x.policy===key&&!x.strict);
  const a=get(row),b=get(other);
  const description=`${labels[key]}, strict gate ${a}, public only ${b}`;
  return `<button class="rr-pair" type="button" data-pair="${key}" aria-pressed="${key===focus}" aria-label="${description}">
    <span class="rr-bar-tip" aria-hidden="true">${a} / ${b}</span>
    <i style="height:${100*a/ceiling}%"></i><i style="height:${100*b/ceiling}%"></i>
    <span class="rr-x">${shortNames[key]}</span></button>`;
 }).join('');
 one(root,'.rr-plot').innerHTML=grid+bars;
}
function breakdown(root,data,row){
 const {verified,wrong,withheld,n,coverage,strict,calls}=row;
 const gate=strict?'Strict gate':'Public only';
 one(root,'.rr-stats').innerHTML=
  metric('verified','Verified releases',`${verified} <em>/ ${n}</em>`,percent(verified/n)+' of starts')+
  metric('held','Withheld',withheld,`${wrong} incorrect release${wrong===1?'':'s'}`)+
  metric('calls','Model calls',calls,`${(calls/n).toFixed(2)} per start`)+
  metric('clock','HTTP replay p95',`${data.http.p95_ms.toFixed(2)} <em>ms</em>`,`${data.http.n} local requests`);
 const counts=[verified,wrong,withheld],names=['Verified','Wrong','Withheld'];
 let offset=0;
 const rings=counts.map((count,i)=>{
   const share=100*count/n;
   const ring=share?`<circle class="slice-${i}" cx="66" cy="66" r="55" pathLength="100" stroke-dasharray="${share-(share===100?0:.65)} 100" stroke-dashoffset="${-offset}"/>`:'';
   offset+=share;return ring;
 }).join('');
 one(root,'#rr-policy').value=row.policy;
 one(root,'#rr-breakdown').innerHTML=`<div class="rr-ring"><svg viewBox="0 0 132 132" aria-hidden="true">${rings}</svg>
    <div><b>${percent(coverage)}</b><span>Coverage</span></div></div>
    <div class="rr-counts">${counts.map((c,i)=>`<div><i class="slice-${i}"></i>${names[i]}<b>${c}</b></div>`).join('')}</div>
    <div class="rr-risk"><span>${gate}</span><span>Selective risk <b>${percent(row.risk)}</b></span></div>`;
}

function panel(title,description,body,action=''){
 return `<article class="rr-panel"><div class="rr-head"><div><h2>${title}</h2><p>${description}</p></div>${action}</div>${body}</article>`;
}
function download(rows){
 const columns=Object.keys(rows[0]);
 const csv=[columns.join(','),...rows.map(r=>columns.map(k=>r[k]??'').join(','))].join('\r\n');
 const a=document.createElement('a');
 a.download='RelayRank-policies.csv';a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}
function comparison(root,data){
 let strict=true,focus='diagnostic',order='verified';
 const table=one(root,'.rr-table');
 const detail=one(root,'.rr-inspect');
 const select=one(root,'#rr-sort');
 function draw(){
  const rows=data.policies.filter(r=>r.strict===strict).sort((a,b)=>
    (order==='verified'?b.verified-a.verified||a.wrong-b.wrong:a[order]-b[order])||a.calls-b.calls);
  const chosen=rows.find(r=>r.policy===focus);
  const counter=data.policies.find(r=>r.policy===focus&&r.strict!==strict);
  breakdown(root,data,chosen);
  one(root,'#rr-context-name').textContent=labels[focus];
  for(const item of root.querySelectorAll('[data-pair]'))item.setAttribute('aria-pressed',String(item.dataset.pair===focus));
  table.innerHTML=`<table><caption>${strict?'Strict gate':'Public checks only'} · 24 starts per policy</caption>
    <thead><tr><th>Policy</th><th>Outcomes</th><th>Verified</th><th>Wrong</th><th>Held</th><th>Calls</th><th>Coverage</th><th>Risk</th><th>p95</th></tr></thead><tbody>`+
   rows.map(r=>`<tr class="${focus===r.policy?'chosen':''}"><th scope="row"><button type="button" data-policy="${r.policy}" aria-pressed="${focus===r.policy}">${labels[r.policy]}</button></th>
    <td><div aria-hidden="true" class="rr-bar"><i style="width:${100*r.verified/r.n}%"></i><b style="width:${100*r.wrong/r.n}%"></b></div></td>
    <td>${r.verified}</td><td>${r.wrong}</td><td>${r.withheld}</td><td>${r.calls}</td><td>${percent(r.coverage)}</td><td>${percent(r.risk)}</td><td>${ms(r.p95_ms)}</td></tr>`).join('')+'</tbody></table>';
  detail.innerHTML=`<b>${labels[focus]}</b><span>${strict?'Strict gate':'Public checks'} released ${chosen.n-chosen.withheld} of ${chosen.n}. With ${strict?'only public checks':'the strict gate'}, ${counter.n-counter.withheld} were released and ${counter.wrong} failed audit.</span>`;
  for(const button of root.querySelectorAll('[data-gate]'))button.setAttribute('aria-pressed',String((button.dataset.gate==='strict')===strict));
  one(root,'#rr-export').onclick=()=>download(rows);
 }
 plotPolicies(root,data,focus);
 one(root,'#rr-measure').onchange=()=>plotPolicies(root,data,focus);
 one(root,'.rr-plot').onclick=e=>{
  const pair=e.target.closest('[data-pair]');
  if(pair){focus=pair.dataset.pair;draw()}
 };
 one(root,'#rr-policy').onchange=e=>{focus=e.target.value;draw()};
 table.onclick=e=>{
  const button=e.target.closest('[data-policy]');if(!button)return;
  focus=button.dataset.policy;draw();
  one(table,'button[aria-pressed="true"]').focus({preventScroll:true});
 };
 for(const button of root.querySelectorAll('[data-gate]'))button.onclick=()=>{strict=button.dataset.gate==='strict';draw()};
 select.onchange=()=>{order=select.value;draw()};draw();
}

const scenarios={guided:'Successful repair',limited:'One-call limit',blocked:'Gate failure'};
const nodeIcons=[
 'M4 4h16v16H4zM8 9l3 3-3 3m5 0h4',
 'M5 5h14v14H5zM9 9h6v6H9zM2 8h3m-3 8h3M19 8h3m-3 8h3M8 2v3m8-3v3M8 19v3m8-3v3',
 'M4 6l2 2 3-4M4 13l2 2 3-4M12 6h8m-8 7h8M4 20h16',
 'M4 7h15l-4-4m4 4-4 4M20 17H5l4-4m-4 4 4 4',
 'M12 2 3 6v6q1 7 9 10 8-3 9-10V6zM8 12l3 3 5-6',
 'M3 5h18v14H3zM4 6l8 7 8-7'
];
function stages(ex){
 const draft=ex.trace[0],revision=ex.trace[1],checks=draft.checks;
 const pass=items=>items.filter(c=>c.verdict==='pass').length;
 const explain=items=>items.map(c=>c.name+'   '+c.verdict+'   expected '+JSON.stringify(c.expected)+'   got '+JSON.stringify(c.observed)).join('\n');
 const list=[
  ['Request',ex.spec.calls+' call cap','Registered SQL task','The client selects a synthetic schema, policy and request budget.',ex.spec.task+'  /  '+ex.spec.policy],
  ['Draft','Qwen3 8B','First candidate','The draft is replayed from a saved model response. It still needs checks before release.',draft.candidate],
  ['Public tests',pass(checks)+'/4 passed','Four public examples','Only a public failure may inform the next model call.',explain(checks)]];
 if(revision)list.push(['Repair',pass(revision.checks)+'/4 passed','Counterexample-guided repair','One failing example goes to Qwen3. Separate table aliases fix the per-ticket maximum.',revision.candidate+'\n\n'+explain(revision.checks)]);
 else list.push(['Decision',ex.decision.action==='draft'?'Keep draft':'Stop','Router decision',ex.decision.reason,'Calls used   '+ex.trace.length+' / '+ex.spec.calls]);
 const g=ex.gate;
 list.push(['Release gate',!g?'Skipped':g.passed?'Passed':'Blocked','Extra verification',
 !g?'The public checks failed and the call limit was reached.':g.passed?'The candidate passed all eight extra databases.':'The query ranked stock across categories. Ranking within each category would also include item 5.',
 !g?'No gate executed':g.passed?'8 / 8 passed':'Fixture '+g.key+'   expected '+JSON.stringify(g.expected)+'   got '+JSON.stringify(g.observed)]);
 const sent=ex.state==='public_pass';
 list.push([sent?'Release':'Withhold',sent?'SQL returned':'No answer','Final decision',sent?'The checked SQL can be returned. The independent audit is a separate offline measurement.':'No SQL was released. Rejected candidates remain available for diagnosis.',
  sent?ex.trace.at(-1).candidate:'Decision   ABSTAIN\nCalls used   '+ex.trace.length+' / '+ex.spec.calls]);
 return list;
}
function architecture(root,data,replay){
 let current=0,step=3;
 const canvas=one(root,'.rr-map'),info=one(root,'.rr-info');
 const choose=one(root,'#rr-scenario');
 const draw=()=>{
  const example=data.examples[current],nodes=stages(example);
  const sent=example.state==='public_pass';
  canvas.innerHTML=nodes.map(([label,detail],i)=>`<button type="button" data-stage="${i}" aria-pressed="${i===step}"
    class="${(i===5&&!sent)||(i===4&&example.gate&&!example.gate.passed)?'halt':''}">
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="${nodeIcons[i]}"/></svg>
    <b>${label}</b><span>${detail}</span></button>`).join('');
  const [, ,title,why,trace]=nodes[step];
  info.innerHTML=`<div><span class="rr-label">Stage 0${step+1} / 06</span><h3>${title}</h3><p>${escapeText(why)}</p></div><pre>${escapeText(trace)}</pre>`;
  one(root,'#rr-prev').disabled=step===0;
  one(root,'#rr-next').textContent=step===5?'Restart trace':'Next stage →';
  one(root,'#rr-case').textContent=example.spec.task+' · '+example.trace.length+' of '+example.spec.calls+' calls used';
  if(replay)one(root,'#rr-replay').onclick=()=>replay(example.spec);
 };
 choose.innerHTML=data.examples.map((e,i)=>`<option value="${i}">${scenarios[e.id]}</option>`).join('');
 choose.onchange=()=>{current=Number(choose.value);step=[3,3,4][current];draw()};
 canvas.onclick=e=>{
  const button=e.target.closest('[data-stage]');if(!button)return;
  step=Number(button.dataset.stage);draw();one(canvas,'[aria-pressed="true"]').focus({preventScroll:true});
 };
 one(root,'#rr-prev').onclick=()=>{step=Math.max(0,step-1);draw()};
 one(root,'#rr-next').onclick=()=>{step=(step+1)%6;draw()};
 draw();
}
function holdout({summary,example}){
 const row=(name,r)=>`<tr><th scope="row">${name}</th><td>${r.verified}</td><td>${r.wrong}</td>
   <td>${r.withheld}</td><td>${r.calls}</td><td>${percent(r.coverage)}</td><td>${percent(r.risk)}</td></tr>`;
 const ids=items=>escapeText(JSON.stringify(items));
 return panel('Unseen schema test','A separate library pilot used two new questions and two starting models. Both policies withheld every answer.',
  `<div class="rr-table rr-pilot" tabindex="0" role="region" aria-label="Frozen library pilot">
  <table><thead><tr><th>Policy</th><th>Verified</th><th>Wrong</th><th>Held</th><th>Calls</th><th>Coverage</th><th>Risk</th></tr></thead>
  <tbody>${row('Draft only',summary.draft)}${row('Guided repair',summary.guided)}</tbody></table></div>
  <p class="rr-caption">With zero releases, risk is undefined. A later review found that the overdue query returned ${ids(example.observed)} instead of ${ids(example.expected)}. The task required ascending IDs. The original scores stand.</p>`);
}
function timings({matched,before,after}){
 const row=(label,key)=>`<tr><th scope="row">${label}</th><td>${after[key].n}</td>
   <td>${ms(before[key].p50_ms)}</td><td>${ms(after[key].p50_ms)}</td>
   <td>${ms(before[key].p95_ms)}</td><td>${ms(after[key].p95_ms)}</td></tr>`;
 return panel('Replay latency',`All ${matched} requests kept the same action, call count and audit outcome after the update.`,
  `<div class="rr-table rr-timings" tabindex="0" role="region" aria-label="Replay timing comparison">
  <table><thead><tr><th>Request group</th><th>Runs</th><th>Median before</th><th>Median after</th><th>p95 before</th><th>p95 after</th></tr></thead>
  <tbody>${row('All policies','http')}${row('Logistic and ridge','learned')}</tbody></table></div>
  <p class="rr-caption">Two local runs in the same order, one request at a time. The updated router reuses fitted weights and feature scales. The first fit in each group still takes time. These timings exclude model inference.</p>`);
}
function profile(data){
 const max=Math.max(...data.live.map(r=>r.wall_ms));
 return `<div class="rr-latency">`+['qwen2:7b','qwen3:8b'].map(model=>{
  const samples=data.live.filter(r=>r.model===model);
  return `<div><h3>${model==='qwen2:7b'?'Qwen2 · 7B':'Qwen3 · 8B'}</h3>`+samples.map(r=>
   `<div class="rr-trial"><span>${r.residency} · ${r.round}</span><div><i class="${r.residency}" style="width:${100*r.wall_ms/max}%"></i></div><b>${(r.wall_ms/1000).toFixed(2)} s</b></div>`).join('')+'</div>';
 }).join('')+'</div>';
}

function researchPanel(){
 const selector=`<select id="rr-study" aria-label="Research comparison">
 <optgroup label="V8 · new model calls">
 <option value="transfer-geography">Geography · pilot</option><option value="transfer-restaurants">Restaurants · pilot</option>
 <option value="followup-geography">Geography · follow-up</option><option value="followup-restaurants">Restaurants · follow-up</option></optgroup>
 <optgroup label="V8 · archived replay"><option value="transfer-development">Spider · first wave</option>
 <option value="transfer-extension">Spider · second wave</option><option value="transfer-bird">BIRD · voting</option></optgroup>
 <optgroup label="Archived SQL · exploratory">
 <option value="bird_40">BIRD · batches of 40</option><option value="bird_full">BIRD · full archive</option>
 <option value="extension">Spider · extension</option><option value="development">Spider · development</option></optgroup>
 <optgroup label="V6 · recorded local runs"><option value="paired">SQL vs operation</option><option value="catalog">Operation vs search</option>
 <option value="public">Prompts · public gate</option><option value="strict">Prompts · strict gate</option><option value="deadline">Prompts · strict within 2 s</option></optgroup>
 <option value="power">V6 · study planning</option></select>`;
 return panel('SQL routing research','Independent of the replay controls above.',
   '<div class="rr-study" aria-live="polite"></div>',selector);
}
function researchView(root,research){
 const choose=one(root,'#rr-study'),target=one(root,'.rr-study');
 const names={rule:'Priority rule',tabpfn:'TabPFN',logistic:'Logistic',v5:'V5 hybrid',stable_pfn:'Stable TabPFN',
  mean_rank:'Mean rank',robust:'Worst deletion',v7:'V7 · breadth',sql:'Direct SQL',operation:'Operation',
  model:'Model selector',search:'Catalog search',original:'Original',predicate:'Predicate prompt'};
 const row=(title,value,ratio,details,highlight=false)=>
  `<div class="rr-study-row ${highlight?'rr-study-focus':''}"><strong>${title}</strong>
   <div class="rr-study-track"><span style="width:${100*ratio}%"></span></div><b>${value}</b>
   <small>${details}</small></div>`;
 const render=()=>{
   const key=choose.value, panel=research.replay.panels[key];
   let title,description,chart,note;
   if(key.includes('-')){
     const [section,db]=key.split('-'), follow=section==='followup';
     const a=research[section][db], fresh=['geography','restaurants'].includes(db);
     const display={...names,v8:'V8 majority',unanimous:'Unanimous',single_v8:'One col · V8',
       single_unanimous:'One col · all',matched_rule:'Priority¹',matched_logistic:'Logistic¹',matched_tabpfn:'TabPFN¹'};
     title=(follow?'Same-schema follow-up':fresh?'External pilot':'Retrospective replay')+' · reference matches / releases';
     description=`${a.n} questions · ${a.calls} shared ${fresh?'new':'archived'} attempts · two calls per question`;
     chart=Object.entries(a.methods).map(([m,d])=>row(display[m],d.released?d.matched+' / '+d.released:'Held all',
       d.matched/(d.released||1),`${percent(d.released?(d.wrong+d.unknown)/d.released:null)} risk · ${percent(d.released/a.n)} coverage · ${d.withheld} held`,
       m===(follow?'single_v8':'v8'))).join('');
     note=follow?'The single-column restriction was added after seeing pilot errors. These are fresh questions on the same two schemas.':
       '¹ Baselines capped at the V8 release count. Risk counts missing grades as errors. '+(fresh?'The pilot uses two previously unused schemas.':'These observations informed policy design.');
     if(fresh)note+=' Unavailable references across all questions — '+(a.missing_references??a.unknown_refs)+'.';
   }else if(panel){
     const bird=key.startsWith('bird');
     title='Exploratory replay · reference matches / releases';
     description=`${panel.n} questions · ${panel.databases} databases · ${panel.batches} batch${panel.batches===1?'':'es'} · ${panel.calls} shared archived calls · up to ${panel.quota} releases`;
     chart=['rule','logistic','tabpfn','v7','v5','stable_pfn','mean_rank','robust'].map(m=>{
       const a=panel.methods[m],risk=a.released?(a.wrong+a.unknown)/a.released:null;
       return row(names[m],a.matched+' / '+a.released,a.matched/(a.released||1),
        `${percent(risk)} risk · ${percent(a.released/panel.n)} coverage · ${a.databases} DBs · ${a.shared_priority} shared with priority`,m==='v7');
     }).join('');
     note=(bird?'BIRD dev uses original databases only. The 400-question view reuses part of the 461-question archive. Its ten batches come from three databases.':
      'Spider train uses the original and two additional instances. Each wave contains four questions per database.')+
      ' Unknown grades count toward risk. V7 was designed after these panels were seen. Reference agreement cannot establish semantic correctness.';
   }else if(key==='power'){
     const intake=research.replay.intake,sim=research.power;
     title='Planning simulation · estimated chance of meeting both criteria';
     description=`External study pending · ${intake.approved_families} of ${intake.required_families} families approved · ${intake.required_questions.toLocaleString('en-US')} questions required`;
     const scenario=sim.scenarios.find(s=>s.overlap===.8 && s.exclusive_rule_match===.85);
     chart=scenario.outcomes.map(x=>row(x.families+' families',(100*x.rejection_and_risk).toFixed(2)+'%',x.rejection_and_risk,
       (x.families*40).toLocaleString('en-US')+' questions',x.families===intake.required_families)).join('');
     note=`${sim.draws} simulations per size, assuming 80% overlap and 95% vs 85% matches on exclusive releases. Success requires a significant positive difference and at most 10% observed TabPFN risk. No new benchmark outcomes.`;
   }else{
     const record=research[key],arms=record?record.arms:research.prompts[key];
     title='Measured locally · verified / attempts';
     description=record?`Qwen2 · 12 known tasks repeated twice · warm-up excluded (${(record.startup_ms/1000).toFixed(2)} s)`:
       'Qwen2 and Qwen3 · 48 attempts per prompt · 96 calls shared across gate views';
     chart=Object.entries(arms).filter(([k])=>k!=='transitions').map(([k,a])=>
       row(names[k],a.verified+' / '+a.attempts,a.verified/a.attempts,
         `${ms(a.p95_ms)} p95 · ${percent(a.coverage)} coverage · ${percent(a.risk)} risk · ${a.withheld} held · ${a.calls??a.attempts} calls`)).join('');
     note=key==='catalog'?'Search tested six predefined operations per request, 144 candidates in total. It requires a trusted checker and a finite catalog.':
       'Repeated synthetic tasks only. Risk is undefined when no answers are released. Timings describe this machine.';
   }
   target.innerHTML=`<h3>${title}</h3><p>${description}</p>${chart}<p>${note}</p>`;
 };
 choose.onchange=render;
 render();
}
export function mountDashboard(root,data,{replay,operations}={}){
 if(!data?.policies?.length||!data?.live?.length||!data?.examples?.length){
  root.innerHTML='<p role="alert">This report has no measurements. Check the Week 4 data files.</p>';return;
 }
 const top=`<div class="rr-title"><div><h1>Routing overview</h1>
 <p>Recorded replay <span>·</span> 12 SQL tasks <span>·</span> 6 schemas <span>·</span> 24 starts per policy</p></div>
 <div class="rr-launch"><button id="rr-export" type="button">${symbol('export')}Export CSV</button>
 ${replay?`<button id="rr-open" type="button" class="rr-main">${symbol('play')}${data.offline?'Explore replays':'Open playground'}</button>`:''}</div></div>`;
 root.innerHTML=top+`<div class="rr-context"><span id="rr-context-name"></span>${gateSwitch()}</div>
 <div class="rr-stats"></div>`+overviewCharts()+
 (data.research?researchPanel():'')+
 panel('Request trace','Choose a separate example and inspect each stage.',
 `<div class="rr-map" role="group" aria-label="Routing stages"></div>
 <div class="rr-info" aria-live="polite"></div><div class="rr-head rr-bottom"><span id="rr-case"></span>
 <div class="rr-actions"><button id="rr-prev" type="button">← Back</button><button id="rr-next" type="button">Next stage →</button>
 ${replay?'<button id="rr-replay" type="button" class="rr-main">'+(data.offline?'Explore replays':'Run in playground')+'</button>':''}</div></div>`,
 '<label>Scenario<select id="rr-scenario"></select></label>')+
 panel('Policy details','Select a row to update the dashboard.',
 `<div class="rr-head rr-settings"><div class="rr-legend"><span>Verified</span><span>Wrong</span><span>Withheld</span></div>
 <label>Sort by<select id="rr-sort"><option value="verified">Most verified</option><option value="calls">Fewest calls</option><option value="p95_ms">Lowest p95</option></select></label></div>
 <div class="rr-table" tabindex="0" role="region" aria-label="Policy comparison"></div><div class="rr-inspect" aria-live="polite"></div>`,
 '')+
 (data.holdout?holdout(data.holdout):'')+
 (data.comparison?timings(data.comparison):'')+
 panel('Live model latency','Two recorded rounds on the same support query',profile(data)+
 '<p class="rr-caption">Cold runs include loading the model. Warm runs reuse a model already in memory. These measurements describe the original test machine.</p>')+
 (operations?panel('Studio activity','Current server process · HTTP timings include dashboard traffic.','<div id="rr-health" role="status">Reading counters…</div>','<button id="rr-refresh" type="button">Refresh</button>'):'')+
 '<p class="rr-footnote">Replay uses archived model outputs. Coverage is the share released. Risk is the share of releases that failed the private audit. Each policy has 24 starts per gate setting.</p>';
 comparison(root,data);architecture(root,data,replay);
 if(data.research)researchView(root,data.research);
 if(replay)one(root,'#rr-open').onclick=()=>{
   if(data.offline)replay(data.examples[Number(one(root,'#rr-scenario').value)].spec);
   else location.hash='play';
 };
 if(operations){
  const refresh=async()=>{
   const health=one(root,'#rr-health'),btn=one(root,'#rr-refresh');btn.disabled=true;
   try{const s=await operations();health.textContent=`${s.active?'Run active':'Idle'}  ·  ${s.requests} requests  ·  ${s.server_errors} server errors  ·  p95 ${ms(s.p95_ms)} over ${s.window} requests`}
   catch{health.textContent='Counters unavailable. Check the Studio connection and retry.'}
   finally{btn.disabled=false}
  };
  one(root,'#rr-refresh').onclick=refresh;refresh();
 }
}
