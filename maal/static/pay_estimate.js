'use strict';
// Estimated pay does not change ledger balances or net worth.
let includePay=true;
function estimatedWorkPay(r){
 return r.kind==='planned_income'&&r.recurring&&r.category==='Work income'&&r.currency==='USD'&&
  r.basis==='estimate'&&r.date_precision==='day';
}
function payCycleStart(plan,cutoff){
 const payday=offset=>{
  const year=Number(cutoff.slice(0,4)),month=Number(cutoff.slice(5,7))-1+offset;
  const day=Math.min(Number(plan.date.slice(8,10)),new Date(Date.UTC(year,month+1,0)).getUTCDate());
  return new Date(Date.UTC(year,month,day)).toISOString().slice(0,10);
 };
 return payday(0)<=cutoff?payday(0):payday(-1);
}
function payCents(plan,key){return Math.round(Number(plan.pay_months?.[key]??plan.year_pay?.[key]??plan.amount)*100);}
function payView(t,today=localDate()){
 const posted={income:t.income,cash_flow:t.cash_flow,monthly:t.monthly||[],estimate:0};
 const cutoff=t.end<today?t.end:today;
 if(!t.start||!cutoff||t.start>cutoff)return posted;
 const months=new Map(posted.monthly.map(m=>[m.month,{...m}]));
 let cents=0;
 for(const r of t.planning?.plan_rows||[]){
  if(!estimatedWorkPay(r))continue;
  const start=r.date>t.start?r.date:t.start;
  let year=Number(start.slice(0,4)),month=Number(start.slice(5,7));
  while(year<=Number(cutoff.slice(0,4))){
   const key=String(year).padStart(4,'0')+'-'+String(month).padStart(2,'0');
   if(key>cutoff.slice(0,7)||r.until&&key>r.until.slice(0,7))break;
   const day=Math.min(Number(r.date.slice(8,10)),new Date(Date.UTC(year,month,0)).getUTCDate());
   const due=key+'-'+String(day).padStart(2,'0');
   if(due>=start&&due<=cutoff&&(!r.until||due<=r.until)){
    const amount=payCents(r,key);
    cents+=amount;
    const row=months.get(key)||{month:key,income:'0.00',spending:'0.00'};
    row.income=((Math.round(Number(row.income)*100)+amount)/100).toFixed(2);
    months.set(key,row);
   }
   if(++month>12){month=1;year++;}
  }
 }
 if(!includePay||!cents)return {...posted,estimate:cents/100};
 const add=value=>((Math.round(Number(value)*100)+cents)/100).toFixed(2);
 return {income:add(t.income),cash_flow:add(t.cash_flow),estimate:cents/100,
         monthly:[...months.values()].sort((a,b)=>a.month.localeCompare(b.month))};
}
function payEditor(plan,start){
 const key=start.slice(0,7),custom=plan.pay_months?.[key],amount=custom??plan.year_pay?.[key]??plan.amount;
 return `<details class="pay-edit"><summary title="Edit this pay cycle"><strong>${cash(amount)}</strong> Edit</summary>
 <form data-pay-month="${key}" data-pay-id="${esc(plan.id)}">
 <label>Pay for ${wealthDate(start,true)} (USD)<input class="private-input" name="amount" type="number" inputmode="decimal" min="0" step="0.01" required value="${esc(amount)}"></label>
 <div class="section-actions"><button class="primary" type="submit">Save</button>
 <button type="button" class="secondary" data-pay-cancel>Cancel</button>
 ${custom!=null?'<button type="submit" class="link-button" name="usePlan" formnovalidate>Use plan amount</button>':''}</div>
 <span role="alert"></span></form></details>`;
}
function payToggle(){
 return `<label class="inline-check"><input type="checkbox" data-include-pay ${includePay?'checked':''}>Include estimated pay</label>`;
}
function payControls(view){
 const cutoff=totals.end<localDate()?totals.end:localDate();
 const plans=(totals.planning?.plan_rows||[]).filter(r=>estimatedWorkPay(r)&&r.date<=cutoff);
 if(plans.length===1&&totals.start<=cutoff){
  const plan=plans[0],end=plan.until&&plan.until<cutoff?plan.until:cutoff;
  const due=payCycleStart(plan,end);
  if(due>=plan.date&&due>=totals.start)return `<section class="pay-funding">
   <div class="pay-heading"><h3>Estimated pay · ${wealthDate(due,true)}</h3>${payToggle()}</div>
   ${payEditor(plan,due)}</section>`;
 }
 return view.estimate?`<div class="pay-context">${payToggle()}<button class="link-button" data-page="planning">Edit plans</button></div>`:'';
}
document.addEventListener('click',e=>{
 const cancel=e.target.closest('[data-pay-cancel]');
 if(cancel){cancel.form.reset();cancel.closest('details').open=false;}
});
document.addEventListener('submit',async e=>{
 const form=e.target;
 if(!form.matches('form[data-pay-month]'))return;
 e.preventDefault();e.stopPropagation();
 const error=form.querySelector('[role=alert]');
 if(amountsHidden){error.textContent='Show amounts to edit pay.';return;}
 const values={month:form.dataset.payMonth,amount:form.elements.amount.value,reset:e.submitter?.name==='usePlan'};
 if(form.dataset.saving)return;
 form.dataset.saving='true';
 try{
  await api('/api/planning/'+encodeURIComponent(form.dataset.payId)+'/pay','POST',values);
  await refresh();announce('Pay estimate updated for '+values.month+'.');
 }catch(err){delete form.dataset.saving;error.textContent=err.message;}
},true);
document.addEventListener('change',e=>{
 if(e.target.hasAttribute?.('data-include-pay')){includePay=e.target.checked;render();}
});
