import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {test} from 'node:test';
const page=readFileSync(new URL('../index.html',import.meta.url),'utf8');
const section=(a,b)=>page.slice(page.indexOf(a),page.indexOf(b));
const read=(a,b)=>section(a,b);
const ctx=vm.createContext({});
vm.runInContext(section('function heroldNorm(', '// Zeitvorschläge bleiben sichtbar')+'\n'+section('function heroldMoeglicheDuplikate(', 'function renderHerold('),ctx);
const e=(name,city,extra={})=>({name,city,country:'Deutschland',start:'2027-05-06',end:'2027-05-09',...extra});
const evidence=(a,b)=>{ctx.a=a;ctx.b=b;return vm.runInContext('heroldEditionEvidence(a,b)',ctx)};
test('MPS acronym and precise edition match, distinct weekends do not',()=>{
 const a=e('MPS Rastede','Rastede'),b=e('Mittelalterliches Phantasie Spectaculum','Rastede');
 assert.equal(evidence(a,b),2);
 assert.equal(evidence(a,{...b,start:'2027-05-13',end:'2027-05-16'}),0);
 assert.equal(evidence(a,{...b,country:'Schweiz'}),0);
});
test('changed place / typographic errors are review, never automatic deletion',()=>{
 const cases=[
 [e('Mittelalterspektakel Sandizell','Hilgertshausen-Tandern'),e('Mittelalter Spektakel Sandizell','Schrobenhausen')],
 [e('Ritterfest am Kloster','Jericho'),e('6. Ritterfest am Kloster Jerichow','Jerichow')],
 [e('Oster-Ritterfest Zitadelle Spandau','Berlin'),e('20. Osterspectaculum auf der Zitadelle Spandau','Berlin Spandau')]
 ];
 for(const [a,b] of cases){
  assert.equal(evidence(a,b),1);
  assert.equal(vm.runInContext('heroldSameEvent(a,b)',ctx),false);
  ctx.heroldApprovedDuplicateTargets=[{id:'target',event:b,linkable:true}];
  assert.equal(vm.runInContext('heroldMoeglicheDuplikate(a).length',ctx),1);
 }
});
test('generic titles and a shared catalogue are not sufficient',()=>{
 const a=e('Ritterfest München','München',{venue:'Burg Nordberg',website:'https://example.com/termine.php'});
 const b=e('Mittelaltermarkt München','München',{venue:'Schloss Südpark',website:'https://example.com/termine.php'});
 assert.equal(evidence(a,b),0);
 assert.equal(evidence(e('Ritterfest München','München'),e('Mittelaltermarkt München','München')),1);
 assert.equal(vm.runInContext('heroldSameEvent(a,b)',ctx),false);
});
test('all known merged favorites migrate, unrelated favorites retained',()=>{
 const aliasContext=vm.createContext({});
 vm.runInContext(section('const HEROLD_MERGED_PUBLIC_IDS =','function canonicalFavoriteId('),aliasContext);
 const entries=vm.runInContext('Object.entries(HEROLD_MERGED_PUBLIC_IDS)',aliasContext);
 assert.ok(entries.length>=43);
 const targets=[...new Set(entries.map(p=>p[1]))],ids=entries.map(p=>p[0]).concat(targets,'unrelated');
 const storage=new Map([['rabenrufFavorites',JSON.stringify(ids)]]);
 const c=vm.createContext({events:targets.map(id=>({id})),localStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)},EVENT_SNAPSHOT_KEY:'snap',EVENT_NOTICE_KEY:'notices',readCalendarEventStorage:(_,fallback)=>fallback});
 vm.runInContext(section('function heroldNorm(', '// Zeitvorschläge bleiben sichtbar')+'\n'+section('const HEROLD_MERGED_PUBLIC_IDS =','function isFavorite('),c);
 const actual=JSON.parse(JSON.stringify(vm.runInContext('getFavorites()',c)));
 assert.deepEqual(actual,targets.concat('unrelated'));
});
