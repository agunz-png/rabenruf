import assert from 'node:assert/strict';
import test from 'node:test';
import fs from 'node:fs';
import vm from 'node:vm';
const html=fs.readFileSync(new URL('../index.html',import.meta.url),'utf8');
const code=html.slice(html.indexOf('/* Display-only fallback.'),html.indexOf('function eventCard(event){'));
function env(results=[],failed=false){
  const requests=[],cache=new Map();
  const c=vm.createContext({URL,URLSearchParams,AbortSignal,Date,Map,Set,Promise,Math,Number,String,Array,JSON,clearTimeout,setTimeout,
    localStorage:{getItem:k=>cache.get(k),setItem:(k,v)=>cache.set(k,v)},
    weatherCountryCode:c=>({Italien:'IT',Deutschland:'DE',Schweiz:'CH',Frankreich:'FR'})[c]||'',
    escapeHTML:v=>String(v).replace(/&/g,'&amp;').replace(/"/g,'&quot;'),
    fetch:async url=>{requests.push(url);if(failed)throw Error('offline');return {ok:true,json:async()=>({results})}}
  });
  vm.runInContext(code,c);
  return {requests,eval:script=>vm.runInContext(script,c)};
}
const city={city:'Teststadt',country:'Italien',lat:0,lng:0};
const place={name:'Teststadt',country_code:'IT',feature_code:'PPLA3',latitude:43.85447,longitude:11.16608};
const call=(e,fn,arg)=>e.eval(fn+'('+JSON.stringify(arg)+')');
test('municipality fallback is labelled, cached, not written into event',async()=>{
  const e=env([place,{...place,name:'Teststadt I'}]);
  const pin=await call(e,'resolveCityPin',city);
  assert.equal(pin.lat,43.85447);assert.equal(pin.approximate,true);
  assert.equal(city.lat,0);
  const markup=call(e,'calendarRouteMarkup',city);
  assert.match(markup,/Ungefährer Standort/);assert.match(markup,/Route zum Ortszentrum/);assert.match(markup,/43\.85447%2C11\.16608/);
  assert.match(markup,/GeoNames/);
  await call(e,'resolveCityPin',city);assert.equal(e.requests.length,1);
});
test('exact point wins over cached city centre and no lookup is needed',async()=>{
  const e=env([place]);await call(e,'resolveCityPin',city);
  const exact={...city,lat:43.55407,lng:10.31161,pin_status:'verified'};
  assert.equal((await call(e,'resolveCityPin',exact)).lat,43.55407);
  const m=call(e,'calendarRouteMarkup',exact);
  assert.match(m,/43\.55407%2C10\.31161/);assert.doesNotMatch(m,/Ungefährer Standort/);assert.equal(e.requests.length,1);
});
test('homonyms, wrong countries, prefix matches, non-town results, and mismatching postcode rejected',async()=>{
  for(const [results,event] of [
    [[place,{...place,latitude:42}],city],
    [[{...place,country_code:'DE'}],city],
    [[{...place,name:'Teststadt I'}],city],
    [[{...place,feature_code:'T'}],city],
    [[place],{...city,postcode:'50041'}]
  ]){const e=env(results);assert.equal(await call(e,'resolveCityPin',event),null)}
});
test('invalid null, zero, partial and explicit needs_review never navigate to bogus coordinates',()=>{
  const e=env();
  for(const v of [{lat:null,lng:null},{lat:0,lng:0},{lat:null,lng:10},{lat:'',lng:5},{lat:100,lng:0},{lat:43,lng:10,pin_status:'needs_review'}]){
    const event={...city,...v};
    assert.equal(call(e,'readCalendarPin',event),null);
    assert.doesNotMatch(call(e,'calendarRouteMarkup',event),/destination=/);
  }
});
test('provider outage does not prevent detail rendering or result in retries per repaint',async()=>{
  const e=env([],true);
  assert.equal(await call(e,'resolveCityPin',city),null);
  assert.equal(await call(e,'resolveCityPin',city),null);
  assert.equal(e.requests.length,1);
  assert.match(call(e,'calendarRouteMarkup',city),/Ort in Google Maps suchen/);
});
test('parallel requests for same city coalesce; precise venue search remains available',async()=>{
  const e=env([place]);
  const venue={...city,venue:'Castello di Teststadt'};
  await Promise.all([call(e,'resolveCityPin',city),call(e,'resolveCityPin',venue)]);
  assert.equal(e.requests.length,1);
  const m=call(e,'calendarRouteMarkup',venue);
  assert.match(m,/Route zum Ortszentrum/);assert.match(m,/Veranstaltungsort in Google Maps suchen/);
});
test('both map and detail use same fallback; marker differentiates approximation',()=>{
  assert.match(html,/requestMapCityPins\(candidates\)/);
  assert.match(html,/refreshDetailCityPin\(event\)/);
  assert.match(html,/pin\.approximate\?'<br><em>Ungefährer Standort/);
  assert.doesNotMatch(html,/isHeroldPinTest\(\)\?calendarRouteMarkup/);
});

test('seeded real current event gets a city pin immediately without a provider call',async()=>{
 const e=env([],true);
 const pin=await call(e,'resolveCityPin',{city:'Calenzano',country:'Italien',lat:null,lng:null});
 assert.equal(pin.lat,43.85447);assert.equal(pin.cityFallback,true);assert.equal(e.requests.length,0);
});
