import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {test} from "node:test";
import {resolvePin,locationChanged,readPin} from "../_shared/rabenruf-pin.ts";
const place={city:"Domfront en Poiraie",country:"Frankreich",postcode:"61700",venue:"Château de Domfront",address:"Château de Domfront, 61700 Domfront en Poiraie, France"};
const valid={type:"Feature",geometry:{type:"Point",coordinates:[-0.653405,48.59444]},properties:{_type:"address",type:"street",name:"le Château",city:"Domfront en Poiraie",postcode:"61700",score:.626}};
const wrong={type:"Feature",geometry:{type:"Point",coordinates:[2.55,49.60]},properties:{_type:"address",type:"street",name:"Château",city:"Domfront",postcode:"60420",score:.99}};
const unfit={type:"Feature",geometry:{type:"Point",coordinates:[-.59897,48.569063]},properties:{_type:"poi",name:["Château"],city:["Domfront en Poiraie"],postcode:["61700"],score:.63,category:["Zone d’habitation"]}};
const req=(features)=>(url)=>{
 const u=new URL(url);assert.equal(u.hostname,"data.geopf.fr");assert.match(u.searchParams.get("q"),/61700/);
 return Response.json({features});
};
test("exact 61700 wins over wrong postcode and zone",async()=>{
 const out=await resolvePin(place,{request:req([wrong,unfit,valid])});
 assert.deepEqual(out,{lat:48.59444,lng:-0.653405,pin_status:"verified",pin_source:"ign"});
});
test("uncertain/ambiguous or unavailable results never invent coordinates",async()=>{
 for(const request of [req([wrong,unfit]),req([valid,{...valid,geometry:{type:"Point",coordinates:[-.75,48.6]}}]),()=>{throw Error("unavailable")}]) {
   const r=await resolvePin(place,{request});
   assert.equal(r.lat,null);assert.equal(r.lng,null);assert.equal(r.pin_status,"needs_review");
 }
});
test("no bare town centroid; after any venue change lookup must run",async()=>{
 let count=0;const request=(...args)=>{count++;return req([valid])(...args)};
 await resolvePin({...place,address:"Domfront en Poiraie, Frankreich",venue:""},{request});
 assert.equal(count,0);
 const previous={...place,venue:"Autre château",address:"Autre château",lat:48.7,lng:-0.6};
 assert.equal(locationChanged(previous,place),true);
 const r=await resolvePin(place,{previous,request});assert.equal(count,1);assert.equal(r.lat,48.59444);
});
test("keep all four confirmed pins without lookup",async()=>{
 for(const [lat,lng] of [[43.33722781,5.48361047],[49.3502612,1.3096905],[43.5480024,-1.0129774],[48.5941896,-0.6524929]]){
  const out=await resolvePin(place,{previous:{...place,lat,lng},request(){assert.fail("unexpected lookup")}});
  assert.deepEqual([out.lat,out.lng],[lat,lng]);
 }
 assert.equal(readPin({lat:null,lng:5}),null);
});
test("provenance is required for raw coords, and edits invalidate them",async()=>{
 const raw={...place,lat:48.594,lng:-.652,source_provider:"DATAtourisme"};
 const accepted=await resolvePin(place,{source:raw,request(){assert.fail("unexpected lookup")}});
 assert.equal(accepted.pin_source,"datatourisme");
 const notTrusted=await resolvePin(place,{source:{...raw,source_provider:"generic"},request:req([])});
 assert.equal(notTrusted.lat,null);
});
test("Geoapify provider verifies country, exact address and requested postal code",async()=>{
 const german={city:"Berlin",country:"Deutschland",postcode:"10117",address:"Unter den Linden 1",venue:""};
 const features=[{lat:52.516,lng:13.38,result_type:"building",street:"Unter den Linden",housenumber:"1",postcode:"10117",city:"Berlin",country_code:"de",rank:{confidence:.95}}];
 const result=await resolvePin(german,{key:"test-only",request(url){assert.equal(new URL(url).searchParams.get("filter"),"countrycode:de");return Response.json({results:[{...features[0],country_code:"at"},...features]})}});
 assert.equal(result.pin_source,"geoapify");
});
if(process.env.RUN_LIVE_FIXTURE==="1")test("recorded live IGN response yields a pin beside Domfront castle",async()=>{
 const data=JSON.parse(readFileSync("domfront.json","utf-8"));
 const result=await resolvePin(place,{request:req(data.features)});
 assert.equal(result.pin_status,"verified");assert.ok(Math.abs(result.lat-48.59419)<.002&&Math.abs(result.lng+.65249)<.002);
});
const livorno={city:"Livorno",country:"Italien",venue:"Fortezza Nuova",address:"Scali della Fortezza Nuova, 57123 Livorno"};
const livornoPoi={lat:43.55407,lng:10.31161,result_type:"amenity",name:"Fortezza Nuova",
 postcode:"57123",city:"Livorno",country_code:"it",rank:{confidence:.97}};
test("same-city address edit resolves an exact Italian venue with embedded postcode",async()=>{
 const previous={...livorno,address:"",venue:"",lat:0,lng:0};
 const result=await resolvePin(livorno,{previous,key:"fixture",request(url){
  const q=new URL(url).searchParams;
  assert.equal(q.get("text"),"Fortezza Nuova 57123 Livorno");
  assert.equal(q.get("filter"),"countrycode:it");
  return Response.json({results:[{...livornoPoi,postcode:"57122",lat:42}, {...livornoPoi,result_type:"street",lat:42},livornoPoi]});
 }});
 assert.deepEqual(result,{lat:43.55407,lng:10.31161,pin_status:"verified",pin_source:"geoapify"});
});
test("a missing pin retries even if the address is unchanged",async()=>{
 const previous={...livorno,lat:0,lng:0};
 let calls=0;
 const result=await resolvePin(livorno,{previous,key:"fixture",request(){calls++;return Response.json({results:[livornoPoi]})}});
 assert.equal(calls,1);
 assert.equal(result.pin_status,"verified");
});
test("ambiguous, wrong country and missing providers leave Italian pins unresolved",async()=>{
 const alone=await resolvePin(livorno);
 assert.deepEqual(alone,{lat:null,lng:null,pin_status:"needs_review",pin_source:""});
 for(const results of [[livornoPoi,{...livornoPoi,lat:43.58}],[{...livornoPoi,country_code:"fr"}],[{...livornoPoi,result_type:"street"}],[{...livornoPoi,postcode:undefined}]]){
  const out=await resolvePin(livorno,{key:"fixture",request(){return Response.json({results})}});
  assert.deepEqual(out,alone);
 }
});
test("town placeholders and unnumbered street matches do not become precise pins",async()=>{
 for(const event of [{...livorno,address:"Livorno, Italien",venue:"Livorno"},{...livorno,venue:""}]){
  const out=await resolvePin(event,{key:"fixture",request(){assert.fail("lookup must not guess the pin")}});
  assert.equal(out.pin_status,"needs_review");
 }
});
test("Zero coordinates and a provider failure never overwrite an unchanged verified pin",async()=>{
 const result=await resolvePin(livorno,{previous:{...livorno,lat:43.55407,lng:10.31161},key:"fixture",request(){assert.fail("lookup must not touch existing pin")}});
 assert.equal(result.lat,43.55407);
 assert.equal(readPin({lat:0,lng:0}),null);
});
test("DATAtourisme locality-only coordinates are not marked as verified",async()=>{
 const raw={city:"Domfront",country:"Frankreich",venue:"",address:"",lat:48.594,lng:-.652,source_provider:"DATAtourisme"};
 const out=await resolvePin(raw,{source:raw,request(){assert.fail("no venue query")}});
 assert.equal(out.pin_status,"approximate");
});
test("equivalent blank/city-only address and venue do not invalidate existing exact pins",async()=>{
 const raw={city:"Livorno",country:"Italien",lat:43.55407,lng:10.31161,venue:"",address:""};
 const event={...raw,venue:"Livorno",address:"Livorno, Italien"};
 assert.equal(locationChanged(raw,event),false);
 const out=await resolvePin(event,{previous:raw,request(){assert.fail("no lookup needed")}});
 assert.equal(out.lat,raw.lat);
});

test("DZT coordinates remain approximate; source edits or foreign coordinates invalidate fallback",async()=>{
 const loc={city:"Kirkel",country:"Deutschland",venue:"Burg Kirkel",address:"Schlossbergstrasse, 66459 Kirkel",postcode:"66459"};
 const source={...loc,lat:49.282847,lng:7.24014,source_provider:"Open Data Germany",pin_status:"approximate"};
 const out=await resolvePin(loc,{source});
 assert.deepEqual(out,{lat:49.282847,lng:7.24014,pin_status:"approximate",pin_source:"open-data-germany"});
 for(const other of [{...source,lat:43},{...source,venue:"Andere Burg"},{...source,country:"Frankreich"},{...source,pin_status:"verified"}]){
   assert.equal((await resolvePin(loc,{source:other})).pin_status,"needs_review");
 }
 const old={...loc,lat:49.283,lng:7.24,pin_status:"verified"};
 assert.equal((await resolvePin(loc,{previous:old,source})).pin_status,"verified");
});
