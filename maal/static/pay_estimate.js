'use strict';
// Estimated pay does not change ledger balances or net worth.
let includePay=true;
function estimatedWorkPay(r){
 return r.kind==='planned_income'&&r.recurring&&r.category==='Work income'&&r.currency==='USD'&&
  r.basis==='estimate'&&r.date_precision==='day';
}
function payView(t,today=localDate()){
 const posted={income:t.income,cash_flow:t.cash_flow,monthly:t.monthly||[],estimate:0};
 const cutoff=t.end<today?t.end:today;
 if(!t.start||!cutoff||t.start>cutoff)return posted;
 const months=new Map(posted.monthly.map(m=>[m.month,{...m}]));
 let cents=0;
 for(const r of t.planning?.plan_rows||[]){
  if(!estimatedWorkPay(r))continue;
  const amount=Math.round(Number(r.amount)*100);
  const start=r.date>t.start?r.date:t.start;
  let year=Number(start.slice(0,4)),month=Number(start.slice(5,7));
  while(year<=Number(cutoff.slice(0,4))){
   const key=String(year).padStart(4,'0')+'-'+String(month).padStart(2,'0');
   if(key>cutoff.slice(0,7)||r.until&&key>r.until.slice(0,7))break;
   const day=Math.min(Number(r.date.slice(8,10)),new Date(Date.UTC(year,month,0)).getUTCDate());
   const due=key+'-'+String(day).padStart(2,'0');
   if(due>=start&&due<=cutoff&&(!r.until||due<=r.until)){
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
function payControls(view){
 if(!view.estimate)return '';
 return `<div class="pay-context"><label class="inline-check"><input type="checkbox" data-include-pay ${includePay?'checked':''}>Include estimated pay · ${cash(view.estimate)}</label>
 <span>Posted income ${cash(totals.income)} · Through elapsed paydays only</span>
 <button class="link-button" data-page="planning">Edit plan</button></div>`;
}
document.addEventListener('change',e=>{
 if(e.target.hasAttribute?.('data-include-pay')){includePay=e.target.checked;render();}
});
