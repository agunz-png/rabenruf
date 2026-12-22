import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {stripTypeScriptTypes} from 'node:module';
import {locationChanged, readPin, resolvePin} from '../supabase/functions/_shared/rabenruf-pin.ts';

const file=readFileSync(new URL('../supabase/functions/herold-event-update-pin-test/index.ts',import.meta.url),'utf8');
const entry=stripTypeScriptTypes(file.replace(/^import .*;$/gm,''));
const id='manual-it-livorno-fixture';
const requestId='12345678-1234-1234-1234-123456789abc';
const original={id,name:'Fixture Livorno',type:'Spezialevent',tags:['Spezialevent'],city:'Livorno',country:'Italien',
 start:'2027-05-07',end:'2027-05-09',lat:0,lng:0,address:'',venue:'',
 dailyHours:[{date:'2027-05-07',open:'10:00',close:'17:00'}]};
const proposal={...original,address:'Scali della Fortezza Nuova, 57123 Livorno',venue:'Fortezza Nuova'};
const origin='https://rabenruf-test.vercel.app';
function setup({geo=[]}={}){
  let handler, pending; let approved={event_id:id,status:'approved',event:structuredClone(original)};
  const writes=[];
  const admin={from(table){
    const builder={ filters:{}, mode:'read',
      select(){return this;},eq(k,v){this.filters[k]=v;return this;},
      in(){return this;},limit(){return this;},
      insert(value){assert.equal(table,'herold_update_requests');writes.push(table);pending={...value,id:requestId};return this;},
      upsert(value){assert.equal(table,'herold_decisions');writes.push(table);approved=value;return {};},
      update(value){this.mode='update';this.value=value;return this;},
      async maybeSingle(){return {data:table==='herold_update_requests'?pending:this.filters.status==='approved'?approved:null};},
      async single(){return {data:pending};},
      then(next){if(this.mode==='update'){writes.push(table);Object.assign(pending,this.value);}next({});}
    };return builder;
  }};
  const createClient=(_url,key)=>key==='fake-service'?admin:{auth:{getUser:async()=>({data:{user:{email:entry.match(/const ADMIN_EMAIL = "([^"]+)"/)[1],email_confirmed_at:true}}})}};
  const deno={serve(fn){handler=fn;},env:{get(k){return {SUPABASE_URL:'https://fixture.invalid',SUPABASE_ANON_KEY:'fake-anon',SUPABASE_SERVICE_ROLE_KEY:'fake-service',GEOAPIFY_API_KEY:'fixture'}[k];}}};
  const fakeResolver=(event,options)=>resolvePin(event,{...options,request:()=>Response.json({results:geo})});
  new Function('createClient','Deno','locationChanged','readPin','resolvePin',entry)(createClient,deno,locationChanged,readPin,fakeResolver);
  const post=(payload,from=origin)=>handler(new Request('https://fixture.invalid',{method:'POST',headers:{Origin:from,Authorization:'Bearer test'},body:JSON.stringify(payload)}));
  return {post,writes,approved:()=>approved,pending:()=>pending};
}
const ven={lat:43.55407,lng:10.31161,result_type:'amenity',name:'Fortezza Nuova',postcode:'57123',city:'Livorno',country_code:'it',rank:{confidence:.97}};
test('test route: same-city edit proposes a pin, approval preserves the date and confirmed daily hours',async()=>{
  const f=setup({geo:[ven]});
  const p=await f.post({action:'submit',event_id:id,old_event:original,proposed_event:proposal});
  assert.equal(p.status,200);
  assert.equal(f.pending().proposed_event.lat,ven.lat);
  assert.deepEqual(f.approved().event,original);
  const a=await f.post({action:'approve',request_id:requestId});
  assert.equal(a.status,200);
  assert.deepEqual(f.writes,['herold_update_requests','herold_decisions','herold_update_requests']);
  assert.equal(f.approved().event.id,id);
  assert.equal(f.approved().event.start,original.start);
  assert.equal(f.approved().event.end,original.end);
  assert.deepEqual(f.approved().event.dailyHours,original.dailyHours);
  assert.equal(f.approved().event.lat,ven.lat);
});
test('test route: unknown venue is warned and receives no fake pin; app origin cannot use the test route',async()=>{
  const f=setup();
  const body={action:'submit',event_id:id,old_event:original,proposed_event:proposal};
  assert.equal((await f.post(body,'https://agunz-png.github.io')).status,403);
  assert.deepEqual(f.writes,[]);
  const r=await f.post(body);
  assert.match((await r.json()).warning,/Pin prüfen/);
  assert.equal(f.pending().proposed_event.lat,null);
  assert.equal(f.pending().proposed_event.lng,null);
  assert.deepEqual(f.approved().event,original);
});
