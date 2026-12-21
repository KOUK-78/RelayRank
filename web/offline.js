// Used only by export_dashboard.py. All traces come from relay.run at export.
function offlineExplorer(data) {
 const dialog = document.getElementById('explorer');
 function pick(key, title, items, names={}) {
   const options = items.map(id => '<option value="'+escapeText(id)+'">'+escapeText(names[id] || id)+'</option>');
   return '<label>'+title+'<select name="'+key+'">'+options.join('')+'</select></label>';
 }
 dialog.innerHTML =
   '<div class="bar"><h2 id="explorerTitle">Offline replay explorer</h2><button type="button" id="closeExplorer">Close</button></div>'+
   '<div class="pad"><form id="choices">'+
   pick('task','SQL task',Object.keys(data.tasks))+
   pick('first','First model',data.models)+
   pick('policy','Routing policy',data.policies,labels)+
   pick('calls','Call limit',['1','2'])+
   pick('strict','Verification',['1','0'],{'1':'Strict gate','0':'Public only'})+
   '</form><p id="offlinePrompt"></p><div id="offlineResult" aria-live="polite"></div>'+
   '<p class="muted">Precomputed Python traces for '+Object.keys(data.runs).length.toLocaleString('en-US')+
   ' settings. Changing a selection loads a saved result. Live generation requires Studio.</p></div>';
 const form = dialog.querySelector('form');
 const fields = form.elements;
 const show = () => {
   const key = ['task','first','policy','calls','strict'].map(name=>fields.namedItem(name).value).join('|');
   const r = data.runs[key];
   const released = r.state === 'public_pass';
   dialog.querySelector('#offlinePrompt').textContent = data.tasks[fields.namedItem('task').value];
   const gate = r.gate ? (r.gate.passed?'8 extra checks passed':'Blocked on fixture '+r.gate.key+
     '. Expected '+JSON.stringify(r.gate.expected)+' and observed '+JSON.stringify(r.gate.observed)) :
     (fields.namedItem('strict').value==='1'?'Extra gate skipped':'Public checks only');
   const votes = r.ranking.map(([arm,score])=>'<li>'+escapeText(arm)+' · '+score.toFixed(4)+'</li>').join('');
   const attempts = r.trace.map((id,i) => {
     const t = data.attempts[id];
     const status = i===r.trace.length-1 && released ? 'Checked SQL' : 'Rejected candidate';
     const checks = t.checks.map(c=>escapeText(c.name)+' · '+escapeText(c.verdict)+' · expected '+
       escapeText(JSON.stringify(c.expected))+' · got '+escapeText(JSON.stringify(c.observed))).join('\n');
     return '<h3>'+status+' · '+escapeText(t.model)+'</h3><pre>'+escapeText(t.candidate||'Empty result')+
       '</pre><details><summary>'+t.checks.filter(c=>c.verdict==='pass').length+'/4 public checks passed</summary><pre>'+
       checks+'</pre></details>';
   });
   dialog.querySelector('#offlineResult').innerHTML =
     '<span class="badge '+r.state+'">'+(released?'Checks passed':'Withheld')+'</span> '+
     'Calls used · '+r.trace.length+' / '+fields.namedItem('calls').value+
     '<p>'+escapeText(r.reason)+' · '+escapeText(gate)+'</p>'+
     (votes?'<h3>Revision ranking</h3><ol>'+votes+'</ol>':'')+attempts.reverse().join('');
 };
 form.onchange=show;
 dialog.querySelector('#closeExplorer').onclick=()=>dialog.close();
 return spec => {
   for (const name of ['task','first','policy','calls']) fields.namedItem(name).value=String(spec[name]);
   fields.namedItem('strict').value=spec.strict?'1':'0';
   show();
   dialog.showModal();
   dialog.scrollTop=0;
 };
}
