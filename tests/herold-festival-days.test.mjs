import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';
const page=readFileSync(new URL('../index.html',import.meta.url),'utf8');
const section=(a,b)=>page.slice(page.indexOf(a),page.indexOf(b));
const parent={id:'herold-datatourisme-bd3004c9-6779-3d2b-b343-c1b8e7af76d4-2027-08-01',name:'Les Médiévales de Gourdon',country:'Frankreich',city:'Gourdon',postcode:'46300',start:'2027-08-01',end:'2027-08-02',website:'https://medievalesdegourdon.jimdofree.com/',tags:['Markt']};
const sun={...parent,id:'herold-datatourisme-8467c949-1de0-3979-a13f-35d26b8baa07-2027-08-01',name:parent.name+' : Dimanche 1er Août 2027',end:'2027-08-01'};
const mon={...parent,id:'herold-datatourisme-9bd91672-a8fe-38df-97ff-128a7080e47f-2027-08-02',name:parent.name+' : Lundi 2 Août 2027',start:'2027-08-02'};
const setup=(events,ids=[])=>{
 const storage=new Map([['rabenrufFavorites',JSON.stringify(ids)]]);
 const ctx=vm.createContext({events,localStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)},EVENT_SNAPSHOT_KEY:'snap',EVENT_NOTICE_KEY:'notices',readCalendarEventStorage:(_,fallback)=>fallback});
 vm.runInContext(section('function heroldNorm(', '// Zeitvorschläge bleiben sichtbar')+'\n'+section('const HEROLD_MERGED_PUBLIC_IDS =','function isFavorite('),ctx);
 return {ctx,storage};
};
test('real titles collapse in either order, whole edition survives',()=>{
 for(const order of [[sun,mon,parent],[parent,sun,mon],[mon,parent,sun]]){
  const {ctx}=setup(order);
  assert.equal(vm.runInContext('heroldDeduplicate(events).map(e=>e.id).join()',ctx),parent.id);
 }
});
test('old day favourites migrate to surviving whole edition even after archived aliases removed',()=>{
 const other='unrelated-favorite';
 for(const order of [[parent,sun,mon],[parent]]){
  const {ctx,storage}=setup(order,[sun.id,mon.id,other,parent.id]);
  assert.deepEqual(JSON.parse(JSON.stringify(vm.runInContext('getFavorites()',ctx))),[parent.id,other]);
  assert.deepEqual(JSON.parse(storage.get('rabenrufFavorites')),[parent.id,other]);
 }
});
test('other weekend, place, venue link and actual programme not hidden',()=>{
 for(const changed of [{...sun,city:'Paris'},{...sun,postcode:'00000'},{...sun,website:'https://different.example'},{...sun,name:sun.name+' : Tournoi'},{...sun,name:parent.name+' : Dimanche 8 Août 2027',start:'2027-08-08',end:'2027-08-08'}]){
  const {ctx}=setup([changed,parent]);
  assert.equal(vm.runInContext('heroldDeduplicate(events).length',ctx),2);
 }
});
test('day-only records are not merged without a full festival',()=>{
 const {ctx}=setup([sun,mon]);assert.equal(vm.runInContext('heroldDeduplicate(events).length',ctx),2);
});
