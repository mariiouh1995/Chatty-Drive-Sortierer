/* Shared by the browser and the concurrency test. No build step needed. */
(function(root){
  async function runParallel(entries, worker, {concurrency=20,onSettled=()=>{}}={}) {
    if(!Number.isInteger(concurrency)||concurrency<1)throw new Error('Ungültige Parallelität');
    const queue=Array.from(entries), results=new Array(queue.length);let next=0,finished=0;
    await Promise.all(Array.from({length:Math.min(concurrency,queue.length)},async()=>{
      while(next<queue.length){
        const index=next++;
        try{results[index]={ok:true,value:await worker(queue[index],index)}}
        catch(error){results[index]={ok:false,error}}
        onSettled(results[index],index,++finished,queue.length);
      }
    }));
    return results;
  }
  if(typeof module!=='undefined'&&module.exports)module.exports={runParallel};
  else root.runParallel=runParallel;
})(typeof window!=='undefined'?window:globalThis);
