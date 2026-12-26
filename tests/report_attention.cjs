const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const el={value:'',textContent:'',classList:{toggle(){}},addEventListener(){}};
const ctx=vm.createContext({Intl,Date,Set,Map,Number,String,Math,Error,console,document:{querySelector:()=>el,querySelectorAll:()=>[],documentElement:{classList:{toggle(){}}},addEventListener(){}}});
vm.runInContext(fs.readFileSync('maal/static/app.js','utf8'),ctx);
const run=s=>vm.runInContext(s,ctx);
run(`state={accounts:[{id:'a'}],transactions:[],simplefin:{queued:19,unmapped:0}};totals={currency:'USD',missing_count:3,missing_balance_count:3,missing_rate_count:0,missing_balance_accounts:[{id:'a',name:'<Unused>'}],review_count:0,accounts:[],categories:[],monthly:[],fx_dates:[]};`);
let html=run('overviewView()');
assert(html.includes('missing balances'));assert(html.includes('&lt;Unused&gt;'));assert(!html.includes('<Unused>'));
assert(html.includes('Review account balances'));assert(!html.includes('incomplete conversions'));assert(!html.includes('0 transactions to review'));assert(!html.includes('need account mapping'));
run('totals.missing_balance_count=0;totals.missing_rate_count=3;');html=run('overviewView()');assert(html.includes('could not be valued'));assert(!html.includes('exchange rates'));
run('totals.missing_count=0;totals.missing_rate_count=0;state.simplefin.queued=0;');assert(!run('overviewView()').includes('Report needs attention'));
assert.equal(run("visibleAccount({archived:true})"),false);
console.log('Report warnings distinguish balances, FX and bank exceptions; archived setup accounts stay out of daily views.');

run(`totals.accounts=[{id:'a',name:'<Example>'}];totals.balance_differences=[{account_id:'a',id:'r',date:'2025-01-02',observed:'2025-01-03 02:00 EST',source:'Broker',reference:'25000',feed:'25500',difference:'500',percent:'2.00'}]`);
html=run('overviewView()');
assert(html.includes('investment balance difference')&&html.includes('&lt;Example&gt;'));
assert(html.includes('Mark reviewed')&&html.includes('private-value">2.00%'));
run('totals.balance_differences[0].reviewed=true');
assert.equal(run('balanceReview()'),'');
assert.match(run('balanceReview(true)'),/Reviewed investment balances/);

run("Object.assign(totals.balance_differences[0],{reconciled:true,origin:'Performance',source:'Account history'})");
html=run('balanceReview(true)');
assert(html.includes('Reconciled') && html.includes('Performance') && !html.includes('SimpleFIN'));
