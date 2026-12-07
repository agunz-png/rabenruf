import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {stripTypeScriptTypes} from 'node:module';
import {test} from 'node:test';
import vm from 'node:vm';
const read = p => readFileSync(new URL('../'+p, import.meta.url), 'utf8');
const page = read('index.html');
const edge = read('supabase/functions/herold-decision/index.ts');
const fund = JSON.parse(read('herold-funde.json')).find(x => x.id === 'eu-source-4f611bbd9cf9875b') ?? {
  id:'eu-source-4f611bbd9cf9875b',name:'Ritterfest Maria Enzersdorf',city:'Maria Enzersdorf',country:'Österreich',start:'2027-04-17',end:'2027-04-18'
};
const targetId = 'eu-source-146fbf6c2f75c97c';
const approved = {id:'herold-'+targetId,name:'Ritterfest',city:'Maria Enzersdorf',country:'Österreich',start:'2027-04-17',end:'2027-04-18'};
const slice = (from,to) => page.slice(page.indexOf(from),page.indexOf(to));
const browser = [
  slice('function heroldNorm(', 'function heroldSameEvent('),
  slice('function heroldMoeglicheDuplikate(', 'function renderHerold('),
  slice('async function heroldDuplikatZuordnen(', 'function heroldVerwerfen(')
].join('\n');
test('preview and button use the persisted target ID, without creating a calendar event',async ()=>{
  const requests = [];
  const context = vm.createContext({
    heroldFunde:[fund],heroldSession:{access_token:'test'},heroldSessionErneuern:async()=>{},
    heroldApprovedDuplicateTargets:[
      {id:approved.id,event:approved},
      {id:targetId,event:approved,linkable:true},
      {id:'other-weekend',linkable:true,event:{...approved,end:'2027-04-19'}}
    ],
    heroldApi:async (path,options)=>{requests.push([path,options.body]);return {ok:true};},
    ladeHeroldFunde:async()=>{},alert:()=>{},confirm:()=>true
  });
  vm.runInContext(browser,context);
  assert.equal(vm.runInContext('heroldMoeglicheDuplikate(heroldFunde[0]).map(x=>x.id).join()',context),targetId);
  await vm.runInContext('heroldDuplikatZuordnen(0)',context);
  assert.deepEqual(JSON.parse(JSON.stringify(requests)),[['functions/v1/herold-decision',{
    action:'duplicate',event_id:fund.id,approved_event_id:targetId,manual_confirmation:true
  }]]);
  context.confirm=()=>false;
  await vm.runInContext('heroldDuplikatZuordnen(0)',context);
  assert.equal(requests.length,1);
});
const edgeScript = stripTypeScriptTypes(edge.replace(/^import .*;\n/gm,''));
async function runEdge(event, manual_confirmation, status='approved'){
  let handler;const writes=[];
  const admin = {from(table){
    if(table==='herold_decisions')return {
      select:()=>({eq:(_key,id)=>({maybeSingle:async()=>({data:id===targetId?{event_id:id,status,event}:null})})})
    };
    assert.equal(table,'herold_duplicate_links');
    return {upsert:async record=>{writes.push(record);return {error:null};}};
  }};
  vm.runInNewContext(edgeScript,{
    Request,Response,AbortSignal,
    Deno:{env:{get:key=>key},serve:fn=>{handler=fn;}},
    createClient:(_url,key)=>key==='SUPABASE_SERVICE_ROLE_KEY'?admin:{
      auth:{getUser:async()=>({data:{user:{email:edge.match(/const ADMIN_EMAIL = "([^"]+)"/)[1],email_confirmed_at:'confirmed'}}})}
    },
    fetch:async()=>Response.json([fund])
  });
  const res = await handler(new Request('https://example.invalid',{method:'POST',
    headers:{Origin:'https://rabenruf.ch',Authorization:'Bearer test'},
    body:JSON.stringify({action:'duplicate',event_id:fund.id,approved_event_id:targetId,manual_confirmation})
  }));
  return {status:res.status,writes:JSON.parse(JSON.stringify(writes))};
}
test('Maria Enzersdorf links even with a short title; only the link table changes',async ()=>{
  for(const flag of [undefined,true]){
    const result = await runEdge(approved,flag);
    assert.deepEqual(result,{status:200,writes:[{candidate_id:fund.id,approved_event_id:targetId}]});
  }
});
test('manual selection can match an alternate title but cannot override city, country, dates or approval',async ()=>{
  assert.equal((await runEdge({...approved,name:'Historisches Fest'},true)).status,200);
  assert.equal((await runEdge({...approved,name:'Historisches Fest'},false)).status,422);
  for(const change of [{city:'Wien'},{country:'Deutschland'},{end:'2027-04-19'},{start:'2027-04-18'}]){
    assert.deepEqual(await runEdge({...approved,...change},true),{status:422,writes:[]});
  }
  assert.deepEqual(await runEdge(approved,true,'rejected'),{status:422,writes:[]});
});
