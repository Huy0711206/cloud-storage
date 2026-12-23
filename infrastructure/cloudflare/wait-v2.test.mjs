import worker from './wait-v2.mjs';
import assert from 'node:assert/strict';
import vm from 'node:vm';
let status=503;
global.fetch=async()=>new Response('original',{status});
const get=(path='/',method='GET',accept='text/html')=>worker.fetch(new Request('https://cloudbox.rachiba.top'+path,{method,headers:{accept}}));
for(status of [502,503,504,530]){
 for(const p of ['/','/login','/dashboard']){
  const r=await get(p);
  assert.equal(r.status,status);
  assert.equal(r.headers.get('X-CloudBox-Wait'),'1');
  assert.match(await r.text(),/CloudBox/);
 }
}
for(const args of [['/readyz'],['/api/files'],['/login','POST'],['/','GET','application/json']])assert.equal(await (await get(...args)).text(),'original');
for(status of [200,401,403,404,429])assert.equal(await (await get()).text(),'original');
status=503;
const script=(await (await get()).text()).split('<script>')[1].split('</script>')[0];
let callback, reloads=0,ready=false;
const button={};
vm.runInNewContext(script,{AbortController,document:{querySelector:s=>s==='button'?button:{}},setTimeout:f=>{callback=f},clearTimeout(){},location:{reload:()=>reloads++},fetch:async()=>Response.json({status:ready?'ok':'unavailable'})});
await callback();assert.equal(reloads,0);
ready=true;await callback();assert.equal(reloads,1);
console.log('PASS');
