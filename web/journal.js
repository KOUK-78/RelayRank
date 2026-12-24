const studies={
 'router_v5/report.json':'Two waves · 100 Spider schemas',
 'router_v4/report.json':'Unseen SQL patterns · 50 Spider schemas',
 'router_v3/report.json':'Schema transfer · 873 questions',
 'router_v2/report.json':'TabPFN v2 replay · 1,169 questions',
 'study_release1/report.json':'Original dev databases · 1,169 questions',
 'router_v1/report.json':'Routing study · 96 questions',
 'external/report.json':'Transfer pilot · 192 questions',
 'router_v1/strict.json':'Strict replay · 24 starts',
 'router_v1/projection.json':'Column order · post-hoc',
 'contract/signed.json':'Signed ID audit',
 'contract/robust.json':'ID robustness',
 'relations/comparison.json':'Example search',
 'relations/paired.json':'Aggregation gate'
};
const names={agreement:'Agreement',learned:'Learned',executable:'Executable',adaptive:'Adaptive',filtered:'Filtered',logistic:'Logistic',
 tabpfn:'TabPFN v2',witness:'Witness',gated_tabpfn:'Gated TabPFN',gated_logistic:'Gated logistic',
 v4:'V4 probe rule',v4_no_probes:'V4 without probes',stable:'Stable agreement',compact_quota:'Compact quota',
 v5:'V5 hybrid',stable_pfn:'Stable TabPFN',development:'Earlier 50',extension:'Additional 50',
 compact:'Compact',rule:'Priority rule',within_rule:'Rule per database',within_tabpfn:'TabPFN per database',
 within_logistic:'Logistic per database',equal_logistic:'Equal count logistic',equal_tabpfn:'Equal count TabPFN',
 intersection:'Both gates',rank_logistic:'Logistic rank',rank_tabpfn:'TabPFN rank',
 guided:'Shape checks',scalar:'Scalar',simple_scalar:'No-join scalar',count_only:'Count only',
 draft:'Draft only',switch:'Always switch',revise:'Always revise',fallback:'Fallback',second:'Second model',
 lr:'Logistic',diagnostic:'Guided repair',all:'All questions',bird:'BIRD',spider:'Spider',starts:'All starts',
 train:'Earlier panel',test:'New panel',before:'Original',after:'Reordered'};
const label=k=>names[k]||k.replaceAll('_',' ');
const measures={yield:'Match yield',coverage:'Coverage',risk:'Selective risk',calls:'SQL calls'};
const pct=v=>v==null?'Undefined':Number((v*100).toFixed(2))+'%';
const stats=([match,wrong,held,calls])=>{
 const n=match+wrong+held, released=match+wrong;
 return {match,wrong,held,calls,n,released,coverage:released/n,risk:released?wrong/released:null,yield:match/n};
};
const stamp=e=>e.at?'#'+e.id+' · '+new Date(e.at).toLocaleString('en-IN',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false,timeZone:'Asia/Kolkata'})+' IST':'Saved reports';
const diff=(v,b,unit='')=>v==null||b==null?'Undefined':(v>b?'+':'')+Number(((v-b)*(unit?100:1)).toFixed(2))+unit;

function watchRun(panel,api,esc){
 const states={running:'Collecting',stale:'No recent update',interrupted:'Interrupted',
  generated:'Generation complete',sealed:'Decisions sealed',graded:'Primary grading complete',audited:'Audit complete',
  idle:'No collection yet',unavailable:'Status unavailable'};
 const tm=t=>new Date(t).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit',hour12:false})+' IST';
 const duration=t=>t<60?Math.round(t)+'s':t<3600?Math.floor(t/60)+'m '+Math.floor(t%60)+'s':Math.floor(t/3600)+'h '+Math.floor(t%3600/60)+'m';
 const cell=(title,value,detail)=>`<div><span>${title}</span><strong>${esc(String(value))}</strong><small>${esc(detail)}</small></div>`;
 async function tick(){
  if(location.hash!=='#research'||!panel.isConnected)return;
  if(!document.hidden){
   try{
    const d=await api('experiment'), g=d.gpu, count=d.completed||0, total=d.total||3130;
    const done=count===total, eta=d.eta_seconds, active=d.state==='running';
    panel.innerHTML=`<div class="j-head"><h2>Release study 1</h2><span class="j-state">${states[d.state]||'Unavailable'}</span></div>
     <div class="j-live-grid">${cell('Generations',count.toLocaleString('en-US')+' / 3,130',d.model?d.model+' · '+(total-count)+' remaining':'Two models per question')}
     ${cell('Estimated finish',done?'Complete':eta!=null?tm(Date.now()+eta*1000):active?'Warming up':'Unavailable',
      eta!=null?'About '+duration(eta)+' left · generation only':done?duration(d.wall_seconds)+' in calls':'Waiting for steady throughput')}
     ${cell('Throughput',d.seconds_per_call&&(active||done)?(60/d.seconds_per_call).toFixed(1)+' / min':'—',done?'Last batch':'Recent calls · excludes cold loads')}
     ${cell('GPU utilization',g?g.load+'%':'Unavailable',g?g.used+' / '+g.total+' MiB · '+g.temp+' °C':'No device reading')}</div>
     <progress aria-label="Completed model generations" value="${count}" max="3130"></progress>
     <div class="j-foot"><span>${pct(count/total)} complete ${d.total?' · '+d.empty+' empty outputs · '+d.input_tokens.toLocaleString('en-US')+' input / '+d.output_tokens.toLocaleString('en-US')+' output tokens':''}</span>
     <span>${g?esc(g.name)+' · ':''}${d.age!=null&&!done?'Last save '+duration(d.age)+' ago':'Device at '+tm(Date.now())}</span></div>`;
   }catch{panel.textContent='Live monitor offline. Retrying shortly.'}
   panel.hidden=false;
  }
  if(panel.isConnected&&location.hash==='#research')setTimeout(tick,3000);
 }
 tick();
}

export async function mountJournal(root,api,esc){
 const el=id=>root.querySelector('#j-'+id);
 const options=(items,current,fn=label)=>items.map(k=>`<option value="${esc(k)}" ${k===current?'selected':''}>${esc(fn(k))}</option>`).join('');
 const select=(id,title)=>`<label>${title}<select id="j-${id}"></select></label>`;
 let events=[], index=0, study='router_v1/report.json', group='all', focus='adaptive', base='agreement', axis='yield';
 root.innerHTML=`<div class="title"><div><h1>Research journal</h1><p>Compare release policies and inspect recorded sessions.</p></div><button id="j-reload">Refresh journal</button></div>
 <p id="j-message" role="status"></p>
 <article class="j-card" id="j-live" hidden></article>
 <details id="j-intake" hidden><summary>Locked evaluation · Original databases</summary><div></div></details>
 <div id="j-body" hidden>
 <div class="j-controls">${select('snapshot','Snapshot')}${select('study','Experiment')}${select('group','Question set')}</div>
 <p id="j-source"></p>
 <div class="j-grid">
 <article class="j-card"><div class="j-head"><h2>Outcomes by policy</h2><span id="j-total"></span></div>
 <div class="j-key"><span>Matched</span><span>Mismatch</span><span>Withheld</span></div>
 <div id="j-rows"></div><p class="j-tip">Select a row to compare it with the baseline. The right column shows matches.</p></article>
 <article class="j-card"><h2>Policy comparison</h2><div class="j-pair">${select('focus','Selected policy')}${select('base','Baseline')}</div>
 <div id="j-summary" aria-live="polite"></div></article></div>
 <article class="j-card j-trend"><div class="j-head"><div><h2>Progress by snapshot</h2><p id="j-sub"></p></div>${select('axis','Metric')}</div>
 <div id="j-plot"></div><p class="j-tip">Select a snapshot to inspect it above. Repeated reports can appear in several sessions. A gap means the metric was unavailable.</p></article>
 <article class="j-card"><h2>Verification history</h2><div id="j-checks"></div></article></div>`;
 el('axis').innerHTML=options(Object.keys(measures),axis,k=>measures[k]);
 function draw(){
  const event=events[index],report=event.reports[study];
  el('snapshot').innerHTML=options(events.map((_,i)=>String(i)),String(index),k=>stamp(events[+k]));
  el('study').innerHTML=options(Object.keys(event.reports),study,k=>studies[k]||k);
  el('group').innerHTML=options(Object.keys(report?.groups||{}),group);
  const rows=report?.groups[group]||{}, ids=Object.keys(rows);
  const actual=study.startsWith('router_v1/')||study==='external/report.json';
  el('source').textContent=[actual?'Generated SQLite rows · No official benchmark score':(studies[study]?'Controlled synthetic study':'Recorded study · Check its protocol'),report?.status,
     report?.groups.bird?.filtered?.slice(0,2).every(x=>x===0)?'Filtered withheld every BIRD answer.':''].filter(Boolean).join('   ·   ');
  if(study==='study_release1/report.json')el('source').textContent='Original dev data · Local scoring. Mismatches include released cases with limited references. Both calls charged per question.';
  if(study==='router_v5/report.json'){
   el('source').textContent='100 Spider training schemas · Separate quotas for the earlier 50 and the additional 50. Use the additional wave for inference. Two model calls per question, with the original plus two reserved instances for grading.';
  }
  if(study==='router_v4/report.json'){
   el('source').textContent='200 Spider training questions on 50 new schemas. Each release must match on the original and both audit copies. V4 also checks two public copies before release. All methods share two model calls per question.';
  }
  if(study==='router_v3/report.json'){
   el('source').textContent='Transfer on 3 BIRD dev and 12 Spider training databases. Rule, Logistic and TabPFN rank informative agreements up to a 15% quota rounded up by source. Equal count ranks executable drafts at agreement coverage. Both calls charged. Ungradable releases count as errors.';
  }
  if(study==='router_v2/report.json'){
   el('source').textContent='Exploratory replay on original dev data · Two SQL calls per question. Rank rows match agreement’s release count within each source. Gated rows require a nonempty, informative agreement. Limited releases count as errors.';
  }
  root.querySelector('.j-grid').hidden=root.querySelector('.j-trend').hidden=!ids.length;
  el('checks').innerHTML=events.map((e,i)=>`<button class="j-check" data-session="${i}" aria-pressed="${index===i}"><span>${esc(stamp(e))} · ${esc(e.trigger)}</span><span>${Object.entries(e.checks).map(([k,v])=>`<b class="${v==='FAIL'?'j-bad':''}">${esc(k)} ${esc(v)}</b>`).join('')||'Checks not recorded'}</span></button>`).join('');
  if(!ids.length)return;
  if(!ids.includes(focus))focus=ids.includes('adaptive')?'adaptive':ids.at(-1);
  if(!ids.includes(base))base=ids.includes('agreement')?'agreement':ids[0];
  el('focus').innerHTML=options(ids,focus);
  el('base').innerHTML=options(ids,base);
  const a=stats(rows[focus]),b=stats(rows[base]);
  el('total').textContent=a.n+' '+(group==='all'||['spider','bird','train','test','development','extension'].includes(group)?'questions':'starts');
  el('rows').innerHTML=ids.map(k=>{
   const r=stats(rows[k]);
   const desc=`${label(k)}, ${r.match} matched, ${r.wrong} mismatches, ${r.held} withheld, ${r.calls} calls`;
   return `<button data-method="${esc(k)}" title="${esc(desc)}" aria-label="${esc(desc)}" aria-pressed="${k===focus}"><span>${esc(label(k))}</span><span class="j-stack">${rows[k].slice(0,3).map(v=>`<i style="width:${100*v/r.n}%"></i>`).join('')}</span><strong>${r.match}/${r.n}</strong></button>`;
  }).join('');
  const cells=[['Matches','match'],['Mismatches','wrong'],['Withheld','held'],['SQL calls','calls'],['Coverage','coverage',1],['Risk','risk',1],['Match yield','yield',1]];
  el('summary').innerHTML=`<div class="j-metrics"><span>Metric</span><span>Selected</span><span>Baseline</span><span>Change</span>${cells.map(([t,k,p])=>`<span>${t}</span><strong>${p?pct(a[k]):a[k]}</strong><span>${p?pct(b[k]):b[k]}</span><span>${a.n!==b.n?'—':diff(a[k],b[k],p?' pp':'')}</span>`).join('')}</div>
  <p class="j-note">${a.n!==b.n?'Different sample sizes. No paired comparison.':!a.released||!b.released?'Zero releases make selective risk undefined.':a.calls===b.calls?'Equal recorded SQL calls.':'Unequal SQL calls. Compare cost alongside yield.'} Changes in rates use percentage points (pp).</p>`;
  el('sub').textContent=label(focus)+' vs '+label(base)+' · '+label(group)+' · Oldest first';
  const points=events.map((e,i)=>{
   const d=e.reports[study]?.groups[group]||{};
   return {i,e,values:[focus,base].map(k=>d[k]&&stats(d[k])[axis])};
  }).reverse();
  const max=axis==='calls'?Math.max(1,...points.flatMap(p=>p.values).filter(Number.isFinite)):1;
  el('plot').innerHTML=points.map(({e,i,values})=>`<button class="j-point" aria-pressed="${i===index}" data-session="${i}"><span>${e.id?'#'+e.id:'Files'}</span><span>${values.map((v,j)=>`<span class="j-measure"><span>${esc(label(j?base:focus))}</span><span class="j-track"><i style="width:${100*(v??0)/max}%"></i></span><strong>${v==null?'—':axis==='calls'?v:pct(v)}</strong></span>`).join('')}</span></button>`).join('');
 }
 function choose(i){
  index=i;
  const reports=events[i].reports;
  if(!reports[study])study=Object.keys(reports)[0]||'';
  const sets=reports[study]?.groups||{};
  if(!sets[group])group=Object.keys(sets)[0]||'';
  draw();
 }
 root.onchange=e=>{
  const k=e.target.id,v=e.target.value;
  if(k==='j-snapshot')return choose(+v);
  if(k==='j-study'){
   study=v;group='all';base='agreement';
   focus=({'router_v5/report.json':'v5','router_v4/report.json':'v4','router_v3/report.json':'rule','router_v2/report.json':'intersection','study_release1/report.json':'learned'})[v]||'adaptive';
   if(v==='router_v5/report.json'){base='tabpfn';group='extension'}
   return choose(index);
  }
  if(k==='j-group')group=v;
  if(k==='j-focus')focus=v;
  if(k==='j-base')base=v;
  if(k==='j-axis')axis=v;
  draw();
 };
 root.onclick=e=>{
  const button=e.target.closest('button');
  if(!button)return;
  if(button.dataset.method){focus=button.dataset.method;draw();root.querySelector('[data-method][aria-pressed=true]').focus({preventScroll:true})}
  if(button.dataset.session!=null){choose(+button.dataset.session);el('snapshot').focus()}
 };
 async function refresh(){
  el('reload').disabled=true;
  el('message').textContent='Reading session history…';
  try{
   const data=await api('research');
   if(!events.length&&data.events[0]?.reports['router_v5/report.json']?.groups.extension?.v5){
    study='router_v5/report.json';group='extension';focus='v5';base='tabpfn';
   }else if(!events.length&&data.events[0]?.reports['router_v2/report.json']?.groups.all?.intersection){
    study='router_v2/report.json';focus='intersection';base='agreement';
   }else if(!events.length&&data.events[0]?.reports['study_release1/report.json']?.groups.all?.learned){
    study='study_release1/report.json';focus='learned';base='agreement';
   }
   events=data.events;
   const ready=data.intake;
   el('intake').hidden=!ready;
   if(ready){
    el('intake').querySelector('div').innerHTML=ready.changed?'Protocol files changed. Verify the study lock.':
     ['spider','bird'].map(k=>{
      const r=ready[k];
      return `<p><strong>${label(k)}</strong> · ${r.heldout} held out · ${r.ok} of ${r.total} reference queries passed preflight · ${r.limited} held-out references exceed scoring limits</p>`;
     }).join('')+'<p>Preflight counts describe the original databases. Choose a study below to see its results.</p>';
   }
   el('body').hidden=!events.length;
   const portable=data.mode==='portable';
   el('reload').hidden=portable;
   root.querySelector('.j-trend').nextElementSibling.hidden=portable;
   el('snapshot').parentElement.hidden=portable;
   if(portable){
    root.querySelector('.j-controls').style.gridTemplateColumns='repeat(auto-fit,minmax(min(280px,100%),1fr))';
    el('intake').open=true;
    root.querySelector('.title p').textContent='Offline report · Compare measured policies on a common set of questions.';
   }
   el('message').textContent=!events.length?'Journal unavailable. Check the local recorder and retry.':data.mode==='files'?'Saved reports only. Run python research_log.py close to record a session.':'';
   if(events.length)choose(0);
   if(portable)root.querySelector('.j-trend').style.display='none';
   if(events.length&&!Object.keys(events[0].reports).length)el('message').textContent='No research reports are available in this checkout.';
  }catch{
   el('message').textContent='Could not refresh the journal. Check Studio and retry.';
  }finally{el('reload').disabled=false}
 }
 el('reload').onclick=refresh;
 await refresh();
 if(!el('reload').hidden)watchRun(el('live'),api,esc);
}
