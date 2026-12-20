import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';
const page=readFileSync(new URL('../index.html',import.meta.url),'utf8');
const slice=(a,b)=>page.slice(page.indexOf(a),page.indexOf(b,page.indexOf(a)+1));
const source=slice('function readCalendarPin(', 'function eventCard(');
const display={city:'Livorno',country:'Italien',venue:'Fortezza Nuova',address:'Scali della Fortezza Nuova, 57123 Livorno'};
const context=vm.createContext({URL,escapeHTML:s=>String(s).replace(/&/g,'&amp;').replace(/"/g,'&quot;')});
const {pin,markup}=vm.runInContext(source+';({pin:readCalendarPin,markup:calendarRouteMarkup})',context);
function urlOf(html){
  return new URL(html.match(/href="([^"]+)"/)[1].replace(/&amp;/g,'&'));
}
test('coordinate directions share the validated Livorno pin',()=>{
  const event={...display,lat:'43.55407',lng:10.31161};
  assert.equal(pin(event).lat,43.55407);
  const url=urlOf(markup(event));
  assert.equal(url.pathname,'/maps/dir/');
  assert.equal(url.searchParams.get('destination'),'43.55407,10.31161');
  assert.equal(pin({lat:0,lng:15}).lng,15);
});
test('empty or bad coordinates never create a coordinate route',()=>{
  for(const x of [{lat:null,lng:null},{lat:null,lng:10},{lat:' ',lng:10},{lat:false,lng:1},
    {lat:0,lng:0},{lat:91,lng:20},{lat:20,lng:-181},{lat:'0x10',lng:20},{lat:43,lng:10,pin_status:'needs_review'}]){
    const e={...display,...x};
    assert.equal(pin(e),null);
    const html=markup(e);
    assert.match(html,/Kartenpin noch nicht geprüft/);
    const u=urlOf(html);
    assert.equal(u.pathname,'/maps/search/');
    assert.match(u.searchParams.get('query'),/Fortezza Nuova/);
    assert.equal(u.searchParams.has('destination'),false);
  }
});
test('locality-only addresses never get a Maps button',()=>{
  for(const address of ['','Livorno, Italien','57123 Livorno, Italien','Livorno 57123, Italien','Livorno, 57123, Italien']){
    assert.doesNotMatch(markup({city:'Livorno',country:'Italien',address,venue:'Livorno'}),/href=/);
  }
  const precise=markup({city:'Livorno',country:'Italien',address:'Via Grande 120, 57123 Livorno'});
  assert.match(urlOf(precise).searchParams.get('query'),/Via Grande 120/);
});
test('test route protects marker and distance without changing installed mode',()=>{
  assert.match(page,/if\(isHeroldPinTest\(\)\)return !!readCalendarPin\(e\)/);
  assert.match(page,/const pin=isHeroldPinTest\(\)\?readCalendarPin\(event\):/);
  assert.match(page,/isHeroldPinTest\(\)\?!!strictPin:/);
  assert.match(page,/isHeroldPinTest\(\)\?calendarRouteMarkup\(event\):/);
});
