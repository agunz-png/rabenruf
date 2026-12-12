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
 const german={city:"Berlin",country:"Deutschland",postcode:"10117",address:"Unter den Linden",venue:""};
 const features=[{lat:52.516,lng:13.38,result_type:"street",street:"Unter den Linden",postcode:"10117",city:"Berlin",country_code:"de",rank:{confidence:.95}}];
 const result=await resolvePin(german,{key:"test-only",request(url){assert.equal(new URL(url).searchParams.get("filter"),"countrycode:de");return Response.json({results:[{...features[0],country_code:"at"},...features]})}});
 assert.equal(result.pin_source,"geoapify");
});
if(process.env.RUN_LIVE_FIXTURE==="1")test("recorded live IGN response yields a pin beside Domfront castle",async()=>{
 const data=JSON.parse(readFileSync("domfront.json","utf-8"));
 const result=await resolvePin(place,{request:req(data.features)});
 assert.equal(result.pin_status,"verified");assert.ok(Math.abs(result.lat-48.59419)<.002&&Math.abs(result.lng+.65249)<.002);
});
