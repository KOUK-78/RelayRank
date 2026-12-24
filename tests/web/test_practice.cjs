const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(process.argv[2]||'RelayRank_Practice.html','utf8');
const map={};const storage={};
class Element{
 constructor(){this.children=[];this.className="";this.textContent="";this.disabled=false}
 get options(){return this.children}
 append(child){this.children.push(child)}
 replaceChildren(){this.children=[]}
 focus(){}
 setAttribute(name,value){this[name]=value}
 add(child){this.append(child)}
 click(){if(!this.disabled)this.onclick()}
}
for(const [,id] of html.matchAll(/ id="(\w+)"/g)){
 assert(!map[id],id);map[id]=new Element()
}
map.payload.textContent=html.split('id="payload">')[1].split('</script>')[0];
const sandbox={Blob,URL,location:{hash:''},document:{getElementById:id=>map[id],createElement:()=>new Element()},
window:{scrollTo(){}},Option:class{constructor(text,value){Object.assign(this,{text,value})}},
localStorage:{setItem(k,v){storage[k]=v},getItem(k){return storage[k]}},assert};
const script=html.split('<script>')[1].split('</script>')[0];
vm.runInNewContext(script,sandbox);
const days=JSON.parse(map.payload.textContent);
for(const d of days){
 map.choose.value=String(d.day);map.choose.onchange();
 assert.equal(map.title.textContent,d.title);
 assert.equal(map.tiles.children.length,d.lines.length);
 for(const text of map.tiles.children.map(b=>b.textContent))map.tiles.children.find(t=>t.textContent===text).click();
 map.verify.click();assert.equal(map.feedback.className,"retry");
 map.hint.click();map.undo.click();map.reset.click();assert(map.verify.disabled);
 for(const line of d.lines)map.tiles.children.find(t=>t.textContent===line).click();
 map.verify.click();assert.equal(map.feedback.className,"good");
 map.answers.children[(d.key+1)%3].click();assert.equal(map.grade.className,"retry");
 map.answers.children[d.key].click();assert.equal(map.grade.className,"good");
 assert(map.download.href.startsWith("blob:"));assert.equal(map.examples.children.length,d.tests.length)
}
assert.equal(map.progress.value,21);map.continue.click();assert.equal(map.choose.value,"1");
map.next.click();assert.equal(map.choose.value,"2");map.previous.click();assert.equal(map.choose.value,"1");
assert.equal(JSON.parse(storage["relayrank.lessons.v1"])["21"],3);
console.log("All 21 lessons passed. Order, undo, hints, wrong and correct answers, downloads, navigation and progress tested.")
