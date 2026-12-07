const assert=require('node:assert/strict');
const {runParallel}=require('../web/upload-queue.js');
(async()=>{
 let active=0,peak=0;let release;const barrier=new Promise(resolve=>release=resolve);
 const settled=[];
 const results=await runParallel(Array.from({length:25},(_,i)=>i),async i=>{
  active++;peak=Math.max(peak,active);if(active===20)release();await barrier;
  await new Promise(resolve=>setTimeout(resolve,5));active--;
  if(i===7)throw Error('Simulierter Uploadfehler');return i;
 },{concurrency:20,onSettled:(_,index)=>settled.push(index)});
 assert.equal(peak,20);assert.equal(results.length,25);assert.equal(settled.length,25);
 assert.equal(results.filter(r=>r.ok).length,24);assert.equal(results[7].ok,false);assert.equal(results[24].value,24);
 console.log('20 gleichzeitige Uploads, Warteschlange und Weiterverarbeitung nach Einzelfehler: OK');
})().catch(error=>{console.error(error);process.exitCode=1});
