import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const page=readFileSync(new URL('../index.html',import.meta.url),'utf8');
const slice=(a,b)=>page.slice(page.indexOf(a),page.indexOf(b));
const script=[
  slice('function heroldNorm(', 'function heroldSameEvent('),
  slice('function heroldDatumsKonflikt(', 'function heroldDashboardIsDuplicate('),
  slice('function heroldDatumsAenderungen(', 'async function heroldDatumsAenderungPruefen('),
  slice('function heroldMoeglicheDuplikate(', 'function renderHerold('),
].join('\n');
const fund={id:'laxenburg-second',name:'Ritterturnier zu Pferde Laxenburg',city:'Laxenburg',country:'Österreich',start:'2027-09-25',end:'2027-09-26'};
const approved={...fund,id:'herold-laxenburg-first',start:'2027-09-18',end:'2027-09-19'};
const persisted={id:'laxenburg-first',event:approved,linkable:true};
function setup(targets,confirmed=true){
  const calls=[], prompts=[];
  const ctx=vm.createContext({heroldFunde:[fund],heroldApprovedDuplicateTargets:targets,
    confirm:msg=>{prompts.push(msg); return confirmed;},alert:()=>{},
    starteHeroldAktion:(...args)=>calls.push(args)});
  vm.runInContext(script,ctx);
  return {calls,prompts,run:code=>vm.runInContext(code,ctx)};
}
test('two Laxenburg weekends stay separate and send only the second to approval',()=>{
  const {calls,prompts,run}=setup([{id:approved.id,event:approved},persisted]);
  assert.equal(run('heroldWeitereWochenenden(heroldFunde[0]).length'),1);
  run('heroldWeiteresWochenendeUebernehmen(0,{currentTarget:"button"})');
  assert.deepEqual(JSON.parse(JSON.stringify(calls)),[[0,'approve','button',{fixedRange:{start:fund.start,end:fund.end}}]]);
  assert.match(prompts[0],/Bleibt im Kalender: 2027-09-18 bis 2027-09-19/);
  assert.match(prompts[0],/Kommt zusätzlich dazu: 2027-09-25 bis 2027-09-26/);
});
test('overlapping periods and already confirmed dates cannot be added as another weekend',()=>{
  for(const event of [{...approved,end:fund.start},{...fund,id:'existing-second'}]){
    const {calls,run}=setup([persisted,{id:event.id,event,linkable:true}]);
    assert.equal(run('heroldWeitereWochenenden(heroldFunde[0]).length'),0);
    run('heroldWeiteresWochenendeUebernehmen(0)');
    assert.equal(calls.length,0);
  }
});
test('cancelling the confirmation writes nothing',()=>{
  const {calls,run}=setup([persisted],false);
  run('heroldWeiteresWochenendeUebernehmen(0)');
  assert.equal(calls.length,0);
});
