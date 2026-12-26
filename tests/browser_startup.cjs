// Regression: a fast API response must not render before deferred modules load.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const listeners=new Map(),elements=new Map();
const element=key=>{
 if(!elements.has(key))elements.set(key,{value:'',textContent:'',innerHTML:'',classList:{toggle(){}},addEventListener(){}});
 return elements.get(key);
};
const context=vm.createContext({Intl,Date,Set,Map,Number,String,Math,Error,console,
 document:{documentElement:{classList:{toggle(){}}},querySelector:element,querySelectorAll:()=>[],addEventListener:(name,fn)=>{if(!listeners.has(name))listeners.set(name,[]);listeners.get(name).push(fn);}},
 fetch:async path=>({ok:true,json:async()=>path==='/api/state'?{accounts:[],transactions:[],rules:[],imports:[],demo:false,simplefin:{accounts:[],mapping:{}}}:{}})});
for(const file of ['app.js','banks.js','imports.js','guide.js','workspace.js','explore.js','grouped.js','sms.js'])vm.runInContext(fs.readFileSync('maal/static/'+file,'utf8'),context,{filename:file});
assert.equal(vm.runInContext('typeof importModal',context),'function');
assert.equal(listeners.get('DOMContentLoaded').length,1);
(async()=>{
 await listeners.get('DOMContentLoaded')[0]();
 assert.match(element('#content').innerHTML,/Start with what you have/);
 assert.equal(element('#notice').textContent,'');
 // Hidden account activity stays excluded even with the Accounts-only toggle enabled.
 vm.runInContext(`state.accounts=[{id:'a',name:'Visible'},{id:'b',name:'Quiet',hidden:true}];
 state.transactions=[{id:'v',account_id:'a',date:'2026-11-01',description:'Visible row',category:'Bills',kind:'unresolved'},
 {id:'h',account_id:'b',date:'2026-11-01',description:'Hidden row',category:'Bills',kind:'unresolved'}];
 totals={currency:'USD',accounts:state.accounts,categories:[],monthly:[],fx_dates:[]};
 $('#start').value='2026-11-01';$('#end').value='2026-11-30';`,context);
 assert.equal(vm.runInContext('filteredTransactions().length',context),1);
 vm.runInContext('showHiddenAccounts=true',context);
 assert.equal(vm.runInContext('filteredTransactions().length',context),1);
 vm.runInContext('showHiddenAccounts=false; selected.add("h")',context);
 // Toggle clears old selections so invisible records cannot be bulk-classified accidentally.
 for(const fn of listeners.get('change')||[])fn({target:{id:'show-hidden-accounts',checked:true,classList:{contains:()=>false}}});
 assert.equal(vm.runInContext('selected.size',context),0);
 vm.runInContext("state.accounts=[{id:'a',bank_type:'ira'}]",context);
 assert.match(vm.runInContext("bankMappingBanner({account_id:'a'})",context),/mapped.*✓ Mapped.*Investment \/ IRA/);
 assert.match(vm.runInContext("bankMappingBanner(null)",context),/unmapped.*Not mapped.*Type not set/);
 assert.equal(vm.runInContext("Object.keys(bankTypes).length",context),6);
 console.log('Deferred modules load before first render; unified import and guide are available.');
})().catch(error=>{console.error(error);process.exitCode=1;});
