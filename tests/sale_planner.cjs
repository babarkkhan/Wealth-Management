const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const handlers={};
const context=vm.createContext({document:{addEventListener:(ev,fn)=>handlers[ev]=fn},
 esc:s=>String(s??'').replaceAll('<','&lt;'),privateText:s=>'masked('+s+')',cash:s=>'masked('+s+')',
 localDate:()=> '2026-12-25',reportAccount:a=>!a.hidden,isInvestmentAccount:()=>true,transactionInScope:()=>true});
const run=s=>vm.runInContext(s,context);
run(fs.readFileSync('maal/static/sale_planner.js','utf8'));
const {longOn,calc,quantity,rollup,taxation}=run('lotMath');
const book={quantity:'3.25',basis:'44.50',records:[
 {opened:'2024-01-02',qty:'2',basis:'20',line:3,term:'Long Term',gain:'10',unit:'10'},
 {opened:'2026-12-01',qty:'1.25',basis:'24.50',line:4,term:'Short Term',gain:'-5.75',unit:'19.6'}
]};
const base={date:'2026-12-25',asof:'2026-12-25',method:'oldest',price:'15',mode:'shares',amount:'2.25'};
const simulate=opts=>calc(book,{...base,...opts});
assert.equal(longOn('2024-02-29'),'2025-03-01');
assert.equal(longOn('2024-12-31'),'2026-01-01');
assert.equal(longOn('2023-02-28'),'2024-02-29');
assert.equal(quantity(10000000n),'10');
assert.equal(quantity(12345n),'0.012345');
assert.equal(simulate().long,1000n);
assert.equal(simulate().short,-115n);
assert.equal(simulate({method:'highest'}).short,-575n);
assert.equal(simulate({method:'newest'}).basis,3450n);
assert.equal(simulate({method:'specific',custom:{4:'0.125'}}).basis,245n);
assert.equal(simulate({method:'specific',custom:{4:'1.25'}}).loss,true);
assert.equal(simulate({mode:'usd',amount:'33.75'}).qty,2250000n);
assert.equal(simulate({amount:'3.25',average:true}).basis,4450n);
assert.equal(simulate({average:true,amount:'1'}).basis,1369n);
assert.equal(simulate({date:'2027-12-01'}).short,-115n);
assert.equal(simulate({date:'2027-12-02'}).short,0n);
for(const bad of [{amount:'-2'},{amount:'3.26'},{price:'0'},{price:'1e3'},{amount:'0'},{date:'2026-12-24'},{date:'2027-02-29'},{method:'specific',custom:{3:'3'}},{method:'highest',average:true}])assert.throws(()=>simulate(bad));
const rates={short:3000n,long:1500n,extra:380n};
assert.equal(taxation(-2000n,12000n,rates),1880n);
assert.equal(taxation(11000n,-1000n,rates),3380n);
assert.equal(taxation(-1000n,500n,rates),0n);
assert.equal(rollup([{term:'Long Term',gain:'1.01',proceeds:'20',basis:'18.99'}]).long,101n);
const snap=role=>({date:base.date,securities:[{symbol:'XYZ',description:'<script>',price:'15',quantity:'3.25',gain:'4.25'}],
 taxReport:{role,start:'2024-01-01',date:base.date,open:{XYZ:book},forms:[{year:'2024',form:'5498',conversion:'1',fmv:'5'}],closed:[]}});
context.state={accounts:[{id:'b',name:'Broker',bank_type:'brokerage'},{id:'r',name:'Retirement',bank_type:'ira'}],
 imports:[{account_id:'b',positions:snap('taxable')},{account_id:'r',positions:snap('roth')}],
 transactions:[{date:'2026-12-20',status:'posted',account_id:'r',brokerage:{action:'Buy',symbol:'XYZ'}}]};
const html=()=>run('salePlanner.view()');
const body={innerHTML:''};
const choose=(lotField,value)=>handlers.change({target:{value,dataset:{lotField},tagName:'SELECT',closest:()=>body}});
const tab=lotTab=>handlers.click({target:{closest:()=>({dataset:{lotTab},closest:()=>({...body,querySelector:()=>null})})}});
assert.match(html(),/Same-symbol purchases/);
assert.match(html(),/Federal short term/);
assert.doesNotMatch(html(),/<script>/);
choose('method','specific');
assert.match(html(),/row-3/);
// Selector and loss shortcuts must initialize a fresh scenario for the new security.
const positions=context.state.imports[0].positions;
positions.securities.push({symbol:'ZZZ',description:'Second',price:'21.25',quantity:'2',gain:'-1'});
positions.taxReport.open.ZZZ={quantity:'2',basis:'20',records:[book.records[0]]};
choose('symbol','ZZZ');
assert.match(html(),/data-lot-field="price"[^>]+value="21.25"/);
assert.match(html(),/data-lot-field="amount"[^>]+value="2"/);
assert.doesNotMatch(html(),/row-3/);
handlers.click({target:{closest:()=>({dataset:{lotSymbol:'XYZ'},closest:()=>({...body,querySelector:()=>null})})}});
assert.match(html(),/data-lot-field="price"[^>]+value="15"/);
assert.match(html(),/data-lot-field="amount"[^>]+value="3.25"/);
choose('account','r');
assert.match(html(),/performance only/);
assert.doesNotMatch(html(),/Federal short term/);
assert.doesNotMatch(html(),/UBTI/);
tab('Tax records');assert.match(html(),/Box 3/);
assert.doesNotMatch(html(),/Box 10/);
context.state.imports[1].positions.taxReport.forms=[{form:'5498',year:'2023',contribution:'123.45'}];
assert.match(html(),/Box 10 · Roth contributions/);
assert.match(html(),/masked\(123.45\)/);
assert.doesNotMatch(html(),/Box 3|Box 5|undefined|NaN/);
context.state.imports[1].positions.taxReport.forms.push({form:'8868',year:'2024'});
tab('Scenario');assert.match(html(),/UBTI/);
tab('Realized');assert.match(html(),/No closed lots/);
tab('Scenario');choose('account','b');
context.state.imports[0].positions.securities[0].description='Example LP';
assert.match(html(),/K-1/);assert.doesNotMatch(html(),/Federal short term/);
context.state.accounts[0].hidden=true;
assert.doesNotMatch(html(),/Broker|K-1/);
context.state.imports[1].undone=true;assert.equal(html(),'');
console.log('Sale planner math, filtering, account isolation and scenario rendering passed.');
