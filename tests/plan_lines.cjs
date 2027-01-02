'use strict';
const assert = require('node:assert/strict');
const vm = require('node:vm');
const source = require('node:fs').readFileSync('maal/static/flex.js','utf8');
const context = {structuredClone,document:{addEventListener(){}}};
vm.runInNewContext(source,context);
const layout = {groups:[
 ['income','Total Income',[['salary','Salary'],['other_income','Other']]],
 ['savings','Savings',[['travel','Vacation'],['ira','IRA']]],
 ['education','Education',Array.from({length:5},(_,i)=>['child'+(i+1),i?'Child '+(i+1):'Alex'])]
],lines:{}};
const edits=[{id:'income',value:4000},{id:'travel',value:1201,annual:true},
 {id:'education',value:290},{children:6},{children:5},{id:'education',value:500}];
const plan=context.planDraft(layout,'2027-01','year',edits);
assert.equal(plan.groups[2][2][0][1],'Alex');
assert.equal(plan.annual.salary,48000);
assert.equal(plan.annual.travel,1201);
assert.equal(plan.rows['2027-01'].travel,101);
assert.equal(plan.rows['2027-02'].travel,100);
assert.equal(plan.rows['2027-01'].child1,100);
assert.equal(plan.left(plan.annual),40799);
const saved={...layout,lines:plan.rows};
const update=context.planDraft(saved,'2027-07','forward',[{id:'income',value:54001,annual:true}]);
assert.equal(update.annual.salary,54001);
assert.equal(update.rows['2027-06'].salary,4000);
assert.equal(update.rows['2027-07'].salary,5001);
assert.equal(update.rows['2027-12'].salary,5000);
assert.throws(()=>context.planDraft(saved,'2027-07','month',[{id:'income',value:90,annual:true}]),/At least/);
const single=context.planDraft(saved,'2027-07','month',[{id:'child3',value:240},{id:'ira',value:30},{id:'savings',value:260}]);
assert.equal(single.rows['2027-07'].ira,60);
assert.equal(single.rows['2027-06'].ira,0);
assert.equal(single.annual.child3,1340);
assert.equal(plan.rows['2027-07'].child3,100);
console.log('Budget columns, annual remainders, proportional splits and education edits passed.');

// Group totals include refunds but exclude pending entries, income and savings.
const key='2027-01';
const month={groups:{education:'500.01',food:'-1.25',bills:'8.50',income:'7500',savings:'1900'},
 pending:{everyday:'100'}};
const data={simple:{months:{[key]:month},as_of:'2027-01-10'},layout:{
 groups:[...layout.groups,['food','Food',[['dining','Dining']]],['bills','Bills',[['insurance','Insurance']]]],
 lines:{[key]:{...plan.rows[key],dining:100,insurance:0}}}};
let review=context.planComparison(data,key);
assert.equal(review.total.planned,600);
assert.equal(review.total.amount,50726);
assert.equal(review.over.map(r=>r.id).join(','),'education,bills');
assert.equal(review.other.length,2);
context.budgetMoney=n=>'$'+n;
context.cash=n=>'$'+n.toFixed(2);
assert.equal(context.planDifference(review.over[0],false),'$0.01 over');
assert.equal(context.planDifference(review.total,false,true),'$92.74 left');
assert.equal(context.planDifference(review.total,true,true),'$92.74 under');
assert.equal(context.planDifference({planned:0,amount:0},false),'No budget');
assert.equal(context.planDifference({planned:20,amount:2000},false),'At budget');
assert.equal(context.planDifference({planned:null,amount:2000},false),'');
month.partial=true;
assert.equal(context.planComparison(data,key).over.length,0);
month.partial=false;
data.simple.as_of='2026-12-31';
assert.equal(context.planComparison(data,key).over.length,0);
console.log('Posted group comparisons, partial data and future plans passed.');
