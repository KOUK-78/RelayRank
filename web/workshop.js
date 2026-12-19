const $=id=>document.getElementById(id);
export function table(head,rows){
 return '<div class="scroll"><table><thead><tr>'+head.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(value=>'<td>'+value+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}
export async function benchmark(api,policies){
 const data=await api('benchmark');
 const draw=()=>{
  const gate=$('benchGate').checked;
  const rows=Object.keys(data).filter(k=>k.endsWith('_strict')===gate).map(k=>{
    const m=data[k];
    return [policies[k.replace('_strict','')],m.verified+' / '+m.n+'<span class="track"><i style="width:'+100*m.verified/m.n+'%"></i></span>',
    m.wrong,m.abstain,(m.coverage*100).toFixed(1)+'%',m.risk===null?'Undefined':(m.risk*100).toFixed(1)+'%',m.calls];
  });
  $('benchView').innerHTML='<div class="box"><div class="bar"><h2>Independent audit</h2></div>'+table(['Policy','Verified','Wrong','Withheld','Coverage','Risk','Calls'],rows)+'</div><div class="box pad"><h3>What the counts mean</h3><p>Each released query ran against 48 follow-up databases. A single mismatch counts as a wrong release. The stricter gate screens each candidate on up to eight separate databases before release.</p><p>Risk is the share of releases that failed the audit. A zero here describes a small sample. Calls are the requests each policy would spend on these 24 recorded starts. The comparison is exploratory and stays separate from local run history.</p></div>';
 };
 $('benchGate').onchange=draw;draw();
}

export async function workshop(api,esc){
 if($('lessons').children.length)return;
 const {week,quiz,plan,script,chapters}=await api('workshop');
 const proof=[
 'The practical now validates budgets and accepts exactly four passes. A failed draft switches only when another call is available.',
 'The alternate replay in practice.py gives ABSTAIN with one call and SWITCH → ACCEPT with two.',
 'The JSONL reader grouped '+week.total+' records by model and branch. Duplicate prompt keys within a file are rejected.',
 'In the combined fixture, the row filter returns [1, 2, 3]. NOT IN returns no rows when its list contains NULL. NOT EXISTS returns [2, 3].',
 'The verifier computes the expected IDs with Python sets and checks candidate SQL on a fresh in-memory database.',
 'The original zero-call replay failed its new regression test. The fixed version rejects that input before reading a model response.',
 'See the recorded walkthrough, SQL evidence and test log. Your personal quiz score stays separate from the worked solutions.'
 ];
 $('lessons').innerHTML=plan.slice(0,7).map(([title,task,,source],i)=>'<details class="box"><summary>0'+(i+1)+' · '+esc(title)+'</summary><p><b>'+proof[i]+'</b></p>'+chapters[i].map(p=>'<p>'+esc(p)+'</p>').join('')+'<code>'+esc(source)+'</code></details>').join('');
 $('transcript').innerHTML=script.map((s,i)=>'<p><b>'+15*i+'s</b> '+esc(s.voice)+'</p>').join('');
 const sql=Object.entries(week.sql).map(([k,q])=>[k,...Object.values(q).map(v=>v.got===null?'Rejected':esc(JSON.stringify(v.got))),esc(JSON.stringify(q['NOT EXISTS'].expected))]);
 $('worked').innerHTML='<div class="box"><div class="bar"><h2>SQL counterexamples</h2></div>'+table(['Fixture','Row filter','NOT IN','NOT EXISTS','Invalid SQL','Expected'],sql)+'</div><div class="box"><div class="bar"><h2>Model records · '+week.total+'</h2></div>'+table(['Source','Model','Branch','Rows'],week.records.map(r=>[esc(r.file),esc(r.model),esc(r.branch),r.count]))+'</div>';
 const form=$('quizForm');
 const draw=()=>{
  form.innerHTML=quiz.map(([q,options],i)=>'<fieldset class="box"><h3>'+(i+1)+'. '+esc(q)+'</h3>'+options.map((s,k)=>'<label><input type="radio" name="q'+i+'" required value="'+k+'">'+esc(s)+'</label>').join('')+'<p hidden id="why'+i+'"></p></fieldset>').join('')+'<button class="primary">Grade answers</button> <button type="button" id="retry">Retry</button><p id="grade" role="status"></p>';
  $('retry').onclick=draw;
 };
 draw();
 form.onsubmit=e=>{
  e.preventDefault();
  const a=new FormData(form);let n=0;
  quiz.forEach(([,opts,key,why],i)=>{
   const ok=a.get('q'+i)===String(key);
   n+=Number(ok);
   const p=$('why'+i);p.hidden=false;p.className=ok?'pass':'fail';p.textContent=(ok?'Correct. ':'Review. ')+why;
  });
  $('grade').textContent=n+'/10 · '+(n>=8?'Quiz threshold met. Rebuild next_action without notes and run all seven practical checks.':'Review the explanations and retry.');
 };
 form.onchange=()=>{$('grade').textContent='';for(const node of form.querySelectorAll('fieldset p'))node.hidden=true};
}
