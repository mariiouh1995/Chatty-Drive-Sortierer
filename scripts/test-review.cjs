const fs=require('node:fs');const vm=require('node:vm');const assert=require('node:assert/strict');
const {runParallel}=require('../web/upload-queue.js');
class Element {
 constructor(tag){this.tag=tag;this.children=[];this.style={};this.dataset={};this.value='';this.checked=false;this.disabled=false;this.attrs={}}
 append(...children){this.children.push(...children)}
 replaceChildren(...children){this.children=children}
 setAttribute(key,value){this.attrs[key]=value}
 addEventListener(){}
 showModal(){this.open=true}close(){this.open=false}
}
async function scenario(available){
 const nodes=new Map();const get=selector=>{if(!nodes.has(selector))nodes.set(selector,new Element('node'));return nodes.get(selector)};
 const requests=[];const analysis={kind:'Angebot',typeConfidence:'hoch',dateEvidence:'Beschriftetes Inhaltsdatum',summary:'Angebot Testprojekt',warnings:[],typeEvidence:['Dokumentüberschrift'],duplicates:{label:'Keine Dublette gefunden',matches:[]}};
 const staged=Array.from({length:20},(_,i)=>({id:String(i),source:'upload',name:'test-'+i+'.txt',size:10,folder:'Eingang',selected:true,analysis}));
 const source=fs.readFileSync(require.resolve('../web/index.html'),'utf8').split('<script nonce="__NONCE__">')[1].split('</script>')[0];
 const context=vm.createContext({document:{querySelector:get,createElement:tag=>new Element(tag)},window:{},setInterval:()=>{},runParallel,console,fetch:async(path,options)=>{
  const body=options?.body?JSON.parse(options.body):null;requests.push({path,body});let result;
  if(path==='/api/state')result={drive:available,folders:available?['Eingang']:[],config:{fallback:'Eingang',rules:[],naming:'preserve'},history:[],preparedCount:0,connection:{local:available?'readable':'unavailable',structure:'local_ready',fallbackReady:available}};
  else if(path==='/api/staged')result=staged;
  else if(path==='/api/confirm-batch')result=body.items.map(i=>({id:i.id,source:i.source,ok:true,confirmation:'approval-'+i.id}));
  else throw Error('Unexpected request: '+path);
  return {ok:true,json:async()=>structuredClone(result)};
 }});
 vm.runInContext(source,context);await new Promise(resolve=>setImmediate(resolve));
 await get('#review-open').onclick();assert.equal(get('#review').open,true);assert.equal(get('#review-rows').children.length,20);
 assert.equal(get('#review-confirm').disabled,true);
 get('#review-ack').checked=true;get('#review-ack').onchange();
 assert.equal(get('#review-confirm').disabled,!available);
 if(available){
  await get('#review-confirm').onclick();assert.equal(get('#review').open,false);assert.equal(get('#commit').disabled,false);
  assert.equal(requests.filter(r=>r.path==='/api/confirm-batch')[0].body.items.length,20);
  assert.equal(requests.some(r=>r.path==='/api/commit'),false);
  const nameInput=get('#items').children[0].children[1].children.find(e=>e.tag==='input');nameInput.value='changed.txt';nameInput.onchange();
  assert.equal(get('#commit').disabled,true);
 }
}
(async()=>{await scenario(true);await scenario(false);console.log('Stapelvorschau: 20 Ziele, ausdrückliche Bestätigung, kein Kopieren bei Freigabe und Sperre fehlender Ziele: OK')})().catch(error=>{console.error(error);process.exitCode=1});
