// The saved report comes from week2.py. No browser calculation reads hidden outcomes to route a request.
import {table} from './workshop.js';
const $=id=>document.getElementById(id);
const pct=v=>v==null?'Undefined':(100*v).toFixed(1)+'%';
const num=v=>Number(v).toFixed(4);
const titles=['Metrics','Baselines','Pair votes','Gradient','Holdout','Posterior','Cost'];
const para=text=>'<p>'+text+'</p>';
const card=(heading,body)=>'<div class="box"><div class="bar"><h2>'+heading+'</h2></div><div class="pad">'+body+'</div></div>';
const rows=(names,metrics,policies)=>table(['Policy','Verified','Wrong','Withheld','Calls','Coverage','Risk'],
 names.map(name=>{const m=metrics[name];return [policies[name],m.verified,m.wrong,m.abstain,m.calls,pct(m.coverage),pct(m.risk)]}));
const pair=(a,b)=>'<div class="two">'+a+b+'</div>';
const chart=obj=>Object.entries(obj).sort((a,b)=>b[1]-a[1]).map(([name,val])=>
 '<div class="vote"><span>'+name+'</span><meter min="0" max="2" value="'+val+'" aria-label="'+name+' votes"></meter><b>'+num(val)+'</b></div>').join('');
const buttons=(id,labels)=>'<div class="segment" id="'+id+'">'+labels.map((label,i)=>'<button data-i="'+i+'" aria-pressed="'+(i===0)+'">'+label+'</button>').join('')+'</div>';
function wire(id,draw){
 const btns=[...$(id).querySelectorAll('button')];
 btns.forEach((button,i)=>button.onclick=()=>{
  btns.forEach(b=>b.setAttribute('aria-pressed',b===button));draw(i);
 });
 draw(0);
}
export async function rankingLab(api,policies){
 if($('dayPicker').children.length)return;
 const d=await api('week2'),panel=$('labPanel'),original=d.original;
 const intro=(title,text)=>$('dayContent').innerHTML='<h2>'+title+'</h2>'+para(text);
 const lessons=[
  ()=>{
   intro('08 / What counts as success?', 'A release is verified only if it passes every independent check. Risk asks how many released answers were wrong. Coverage asks how many requests got an answer.');
   panel.innerHTML=card('Original pilot · 24 starts',buttons('metricPicker',['Draft only','Switch model','Withhold all'])+'<div class="statgrid" id="ratios" aria-live="polite"></div><p id="ratioText"></p>');
   wire('metricPicker',i=>{
    const m=[original.draft,original.switch,{n:24,verified:0,wrong:0,abstain:24}][i],a=m.n-m.abstain;
    $('ratios').innerHTML=[['Verified fraction',m.verified,m.n],['Coverage',a,m.n],['Selective risk',m.wrong,a]].map(([label,n,total])=>
     '<div><small>'+label+'</small><strong>'+pct(total?n/total:null)+'</strong><span>'+n+' / '+total+'</span></div>').join('');
    $('ratioText').textContent=a?m.verified+' verified, '+m.wrong+' incorrect and '+m.abstain+' withheld. All three counts matter.':'No releases means there is no denominator for selective risk. Reporting zero would hide that fact.';
   });
  },
  ()=>{
   intro('09 / What does a second call buy?', 'Each start costs one draft. The original pilot has 21 failed drafts, so revising every failure consumes 24 + 21 = 45 calls.');
   panel.innerHTML=card('Original audit · before the optional gate',rows(['draft','repair','switch','qwen2','qwen3','votes','joint','cautious'],original,policies)+para('Switching on every failure verified one more request than draft only. It also released one more incorrect answer. The follow-up in Benchmarks uses a different audit distribution.'));
  },
  ()=>{
   intro('10 / Which revision should run next?', 'Pairwise logistic regression compares two actions at a time. A predicted preference p contributes p votes to the first and 1 − p to the second. The three pairs distribute three votes.');
   const ex=d.example;
   panel.innerHTML=pair(card('Latest ticket status · Qwen3',chart(ex.scores)+para('The leading action sends a failed public example to Qwen3. Click Run ranked replay to inspect its checks.')),
    card('Training evidence',para('Each pair has 17 observations from outside the support family. A tie contributes a half target. Missing outcomes are skipped. A 0.5 fallback with no comparisons carries no evidence.')+para('Vote totals rank alternatives. They do not estimate the probability that SQL is correct.')))+
    card('Pair comparisons',table(['First','Second','Wins','Ties','Losses','Missing','Preference'],ex.comparisons.map(c=>[c.a,c.b,c.wins,c.ties,c.losses,c.missing,num(c.estimate)])))+
    card('Separate synthetic example · rank.py',table(['First','Second','Observed','Missing row IDs','Preference'],d.lesson.example.comparisons.map(c=>[c.a,c.b,c.rows,c.missing_ids.join(', '),num(c.p_a_beats_b)]))+para('In example.json, row a explicitly prefers repair to switch. Row f lists only verify_more, so it contributes no pairs.'));
  },
  ()=>{
   intro('11 / Follow the first gradient update', 'Use two training rows [1, 7] and [3, 7], with targets 0 and 1. The second column is constant. Use scale 1 there so both centered values stay at zero.');
   const tr=d.lesson.trace;
   panel.innerHTML=pair(card('Scale the training features',table(['Input','Bias + scaled features','Error'],tr.standardized.map((r,i)=>['['+(i?3:1)+', 7]',JSON.stringify(r),tr.errors[i]]))+para('The first feature has mean 2 and scale 1. Both examples start at sigmoid(0) = 0.5.')),
    card('Take one step',para('The slope gradient is (0.5 × −1 + −0.5 × 1) / 2 = −0.5. The intercept and constant feature gradients are zero.')+para('With learning rate 1/3, the slope becomes '+num(tr.weights[1])+'. For [3, 7], the new probability is '+num(tr.after_first_step)+'. The example is a calculation check, separate from the SQL experiment.')));
  },
  ()=>{
   intro('12 / Inspect the training split', 'A whole schema stays out of training. Each family contributes two questions and two starting models. Only failed drafts from other families provide revision examples.');
   panel.innerHTML=card('Hold out one family','<label>Test family<select id="family">'+Object.keys(d.folds).map(f=>'<option '+(f==='support'?'selected':'')+'>'+f+'</option>').join('')+'</select></label><div id="split" aria-live="polite"></div>');
   const draw=()=>{
    const f=d.folds[$('family').value];
    $('split').innerHTML=para(f.training.length+' training failures + '+f.already_passed.length+' already passing drafts + '+f.held.length+' held-out starts = 24.')+
     '<h3>Held-out starts</h3>'+para(f.held.join(' · '))+'<h3>Training rows</h3>'+para('Feature order is Qwen3 indicator, invalid result, failed checks, table count. Outcome labels are available only from the other families.')+
     table(['Task | source','Features','Repair','Switch','Guided'],f.training.map(r=>[r.id,JSON.stringify(r.x),...['repair','switch','diagnostic'].map(a=>r.labels[a]??'Missing')]));
   };
   $('family').onchange=draw;draw();
  },
  ()=>{
   intro('13 / Estimate utility with little evidence', 'For a Qwen2 result mismatch on inventory, five matching examples remain. Four pairs withheld both answers. One withheld the repair and verified the switch.');
   const labels=['Verified','Withheld','Wrong'];
   panel.innerHTML=pair(card('Joint posterior · repair by switch',table(['Repair ↓ / Switch →',...labels],labels.map((label,i)=>[label,...d.costs.posterior.slice(i*3,i*3+3).map(pct)]))+para('Each of nine cells starts with 1/9 count. Adding five observations gives six units of total mass. Percentages are rounded.')),
    card('Expected reward',para('Verified earns +1, a wrong release earns −2, and stopping earns 0. Sum across a row for repair and down a column for switch.')+para('Repair = (3 − 2 × 3) / 54 = −0.0556. Switch = (12 − 2 × 3) / 54 = 0.1111. With zero time cost the cautious policy switches.')));
  },
  ()=>{
   intro('14 / When is a retry worth its cost?', 'Use the same failed inventory.high draft from Qwen2. The original audit is fixed. The 4-second repair and 8-second switch times are simulation inputs.');
   panel.innerHTML=card('Time price in reward units per second',buttons('scenario',['0.00 / s','0.02 / s'])+'<div id="tradeoff" aria-live="polite"></div>');
   wire('scenario',i=>{
    const c=d.costs.scenarios[i],point=c.results.cautious.point;
    $('tradeoff').innerHTML='<div class="statgrid">'+[['Repair',num(point.scores.repair)],['Switch',num(point.scores.switch)],['Decision',point.action]].map(([label,v])=>'<div><small>'+label+'</small><strong>'+v+'</strong></div>').join('')+'</div>'+
      para('On this draft, cautious routing used '+point.calls+' call'+(point.calls===1?'':'s')+' and '+(point.result==='wrong'?'released an incorrect answer.':'withheld the answer.'))+
      '<h3>Across all 24 starts</h3>'+rows(['draft','repair','switch','joint','cautious'],Object.fromEntries(Object.entries(c.results).map(([k,v])=>[k,v.metrics])),policies)+
      para('A fixed rule ignores the price. Cautious routing can stop at zero utility. The joint policy must revise if an action is feasible.');
   });
  }
 ];
 $('dayPicker').innerHTML=titles.map((title,i)=>'<button data-i="'+i+'"><span>Day '+(i+8)+'</span>'+title+'</button>').join('');
 wire('dayPicker',i=>lessons[i]());
}
