'use strict';
const simpleFields={
 income:'Take-home income',everyday:'Everyday spending',travel:'Travel',retirement:'Retirement',
 education:'Education',annual:'Other annual bills',support:'Family support',allowance:'Personal allowance',
 home:'Home & utilities',extra:'Additional costs'
};
const simpleFunds=['education','travel','annual'];
const simpleIcons={
 education:'M2 9l10-5 10 5-10 5L2 9Zm4 2v6q6 5 12 0v-6m4-2v7',
 travel:'M10 9 2 14v2l8-2v4l-3 2v1l5-1 5 1v-1l-3-2v-4l8 2v-2l-8-5V4a2 2 0 0 0-4 0Z',
 annual:'M4 4h16v17H4zM8 2v5m8-5v5M4 10h16m-12 5h3m3 0h2'
};
let simpleStarted=false,showEmergency=false;
function simpleStart(){
 if(simpleStarted||reportScope!=='household')return;
 simpleStarted=true;
 const current=localDate().slice(0,7),years=Object.keys(state.flex_plans||{}).sort();
 const next=years.find(y=>y>current.slice(0,4));
 if(!years.includes(current.slice(0,4))&&next&&budgetMonth===current)budgetMonth=next+'-01';
}
function simplePlanSummary(p){
 const v=p.plan;
 return `<section class="card"><div class="card-head"><h2>Household plan</h2><button class="secondary" data-simple-month="${p.simple_months.at(-1)}">Open budget</button></div>
 <div class="card-body"><div class="stats">${[['Income',v.income],['Spending',v.spending],['Allocations',v.fixed_allocations],['Unassigned',v.surplus]].map(([name,n])=>`<div class="stat"><span>${name}</span><strong>${budgetMoney(n)}</strong></div>`).join('')}</div>
 <p class="help">The simple budget replaces older household limits and allocations in its plan year. Older records remain below.</p>
 ${wsButton('plan','','Add plan / history',true)}</div></section>`;
}
function simpleLine(label,value,key){
 return `<button class="sf-line" data-simple-edit="${key}"><span>${label}</span><b>${budgetMoney(value)}</b>${icon('arrow')}</button>`;
}
function simpleBalance(value){
 return `<div class="sf-total ${Number(value)<0?'deficit':''}"><span>${Number(value)<0?'Monthly shortfall':'Unassigned this month'}</span><b>${budgetMoney(Math.abs(Number(value)))}</b></div>`;
}
function simpleBudget(y,month){
 if(showEmergency)requestAnimationFrame(()=>document.querySelector('.sf-emergency')?.scrollIntoView({block:'start'}));
 const s=y.simple,c=s.config,r=s.months[month.month],a=c.months[month.month],p=r.plan;
 const future=month.month>s.as_of.slice(0,7),posted=Number(r.spent.everyday||0),pending=Number(r.pending.everyday||0);
 const fixed=['support','allowance','home'].reduce((v,k)=>v+Number(a[k]),0);
 const next=Object.entries(c.bills).filter(([k,b])=>b.date>=s.as_of).sort((a,b)=>a[1].date.localeCompare(b[1].date))[0];
 const tabs=Object.keys(s.months).map((key,i)=>{
  const m=s.months[key];
  return `<button class="bm-line" data-bm-month="${key}"><b>${budgetNames[i]}</b><span>${budgetMoney(c.months[key].everyday)}</span><span>${budgetMoney(key>s.as_of.slice(0,7)?null:Number(m.spent.everyday||0)+Number(m.pending.everyday||0))}</span><span>${budgetMoney(key>s.as_of.slice(0,7)?null:m.left)}</span></button>`;
 }).join('');
 const fund=(f)=>{
  const info=r.funds[f],bill=c.bills[f];
  return `<button class="sf-fund" data-simple-activity="${f}">
   <span class="sf-symbol ${f}"><svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"><path d="${simpleIcons[f]}"/></svg></span>
   <span class="sf-fund-name">${simpleFields[f]}</span>${icon('arrow')}
   <strong>${budgetMoney(a[f])}<small> / mo</small></strong>
   <span>Year target <b>${budgetMoney(s.annual[f])}</b></span>
   <span>${future?'January opening':'Fund balance'} <b>${budgetMoney(future?c.opening[f]||0:info.balance)}</b></span>
   ${bill?`<small>${wealthDate(bill.date,true)} · ${budgetMoney(bill.amount)}</small>`:''}</button>`;
 };
 return `<div class="bm sf">
 <div class="budget-toolbar"><div class="section-actions"><button class="secondary" aria-label="Previous month" data-budget-step="-1">‹</button>
 <input aria-label="Budget month" id="budget-month" type="month" min="1900-01" max="2100-12" value="${month.month}">
 <button class="secondary" aria-label="Next month" data-budget-step="1">›</button></div>
 <button class="primary" data-simple-edit>${icon('edit')} Edit plan</button></div>
 <div class="sf-top">
 <section class="card sf-pool">
 <h2>${future?'Everyday spending limit':Number(r.left)<0?'Over everyday limit':'Everyday money left'}</h2>
 <button class="sf-value" data-simple-activity="everyday">${budgetMoney(Math.abs(Number(r.left)))} ${icon('arrow')}</button>
 <div class="sf-meter">${future?'':budgetMeter({budget:a.everyday,actual:posted+pending})}</div>
 <div class="sf-stats">${(future?[['Weekly pace',Number(a.everyday)*12/52],['Year limit',s.annual.everyday]]:[['Spent',posted],['Pending',pending],['Limit',a.everyday]]).map(([name,v])=>`<div><span>${name}</span><b>${budgetMoney(v)}</b></div>`).join('')}</div>
 <button class="link-button" data-simple-activity="everyday">${future?'What counts as everyday?':'View spending'} ${icon('arrow')}</button>
 </section>
 <section class="card sf-plan"><h2>Monthly plan</h2>
 ${simpleLine('Take-home income',p.income,'income')}
 ${simpleLine('Everyday',a.everyday,'everyday')}
 ${simpleLine('Commitments',fixed,'support')}
 ${simpleLine('Annual funds',simpleFunds.reduce((v,k)=>v+Number(a[k]),0),'education')}
 ${simpleLine('Retirement',a.retirement,'retirement')}
 ${Number(a.extra)?simpleLine('Additional costs',a.extra,'extra'):''}
 ${simpleBalance(p.left)}</section></div>
 ${r.unknown||r.partial||s.account_missing?`<div class="warning">${r.partial?'Missing conversions. ':''}${s.account_missing?'Check the allowance account. ':''}${r.unknown?`<button class="link-button" data-budget-review="transactions" data-mode="review">Review unclassified activity (${r.unknown})</button>`:''}</div>`:''}
 <div class="bm-head"><h2>Annual funds</h2><button class="link-button" data-simple-edit="funds">Balances & dates</button></div>
 ${next?`<div class="sf-next">Next · ${simpleFields[next[0]]} · ${wealthDate(next[1].date,true)} · ${Number(s.gaps[next[0]])>0?budgetMoney(s.gaps[next[0]])+' needed':'Covered on schedule'}</div>`:''}
 <div class="sf-funds">${simpleFunds.map(fund).join('')}</div>
 <details class="card bm-more"><summary>Commitments</summary>
 ${['support','allowance','home'].map(k=>`<button class="sf-line" data-simple-activity="${k}"><span>${simpleFields[k]}</span><b>${future?budgetMoney(a[k]):budgetMoney(r.spent[k]||0)+' of '+budgetMoney(a[k])}</b>${icon('arrow')}</button>`).join('')}</details>
 <details class="card bm-more"><summary>${y.year} at a glance</summary>
 <div class="bm-stats">${[['Income',s.totals.income],['Spending',s.totals.spending],['Retirement',s.totals.retirement],['Unassigned',s.totals.left]].map(([name,v])=>`<div><span>${name}</span><strong>${budgetMoney(v)}</strong></div>`).join('')}</div>
 <div class="bm-line bm-labels"><span>Everyday</span><span>Limit</span><span>Used</span><span>Left</span></div>${tabs}</details>
 <details class="card bm-more sf-emergency" ${showEmergency?'open':''}><summary>Emergency fund</summary>${fundCard(y.emergency)}</details></div>`;
}
function simpleActivity(key){
 const s=budgetCache.data.simple,annual=simpleFunds.includes(key),mc=s.months[budgetMonth];
 const ids=new Set(Object.entries(s.months).filter(([k])=>annual?k<=budgetMonth:k===budgetMonth).flatMap(([,r])=>r.entries[key]||[]));
 const txs=state.transactions.filter(t=>ids.has(t.id)).sort((a,b)=>b.date.localeCompare(a.date));
 const notes={
  everyday:'Food, household purchases, personal shopping and care, local transport, healthcare, fitness, leisure and shared purchases. Merchant refunds reduce spending. General reimbursements stay separate.',
  travel:'Flights and accommodation share one fund. Local transport stays in everyday spending.',
  education:'Education payments use the school fund.',
  annual:'Insurance, giving, taxes and bank fees share one fund.',
  support:'External family support payments.',
  allowance:'Transfers between your accounts are excluded. Purchases from the designated allowance account count here once.',
  home:'Housing, household help and utilities.'
 };
 modal(simpleFields[key],`<p>${notes[key]}</p><p class="help">${annual?'Year to date through ':''}${fundMonthLabel(budgetMonth)}</p>
 ${annual?`<div class="sf-total">Posted spending <b>${budgetMoney(mc.funds[key].spent)}</b></div>
 <p class="help">Planned balance includes the opening amount and contributions on each funding day, less posted costs.</p>
 <button class="link-button" data-simple-edit="${key}">Edit contribution</button>`:''}
 <div class="sf-detail">${txs.map(t=>`<div class="row"><div><strong>${esc(t.description)}</strong><small>${esc(t.date)} · ${esc(t.category)}${t.status==='pending'?' · Pending':''}</small></div><strong>${cash(t.amount,state.accounts.find(a=>a.id===t.account_id)?.currency)}</strong></div>`).join('')||'<p class="subtle">No activity yet.</p>'}</div>`);
}
function simpleEditor(focus){
 const data=budgetCache.data,s=data.simple,c=s?.config,year=data.year;
 const vals=c?.months[budgetMonth]||{},future=budgetMonth>localDate().slice(0,7);
 const input=(id,label,v)=>`<label>${label}<input class="private-input" type="number" inputmode="decimal" name="${id}" step="0.01" min="0" required value="${esc(v??'0')}"></label>`;
 const field=k=>input(k,simpleFields[k],k==='income'?vals.cycle??vals.income:vals[k]);
 const accounts=state.accounts.filter(a=>visibleAccount(a)&&['checking','savings','debit'].includes(a.bank_type));
 const secondary=['support','allowance','home','education','annual','extra'];
 if($('#modal').open)closeModal();
 modal(c?'Edit monthly plan':'Simple budget · '+year,`<form id="simple-editor">
 ${c?`<label>Apply edited amounts to<select name="span">
 <option value="month">${fundMonthLabel(budgetMonth)} only</option>
 <option value="forward" ${budgetIndex()>0?'selected':''}>${fundMonthLabel(budgetMonth)} through December</option>
 <option value="year" ${budgetIndex()===0&&future?'selected':''}>All of ${year}</option></select></label>`:
 `<p>Set monthly amounts for ${year}. This replaces the household plan for this year. Older limits and transaction categories are preserved.</p>`}
 <div class="sf-edit">${['income','everyday','travel','retirement'].map(field).join('')}</div>
 <div id="sf-preview" aria-live="polite"></div>
 <p class="help">Use take-home pay after payroll deductions. Include only retirement funded from that pay.</p>
 <details ${!c||secondary.includes(focus)?'open':''}><summary>Commitments & other costs</summary>
 <div class="sf-edit">${secondary.map(field).join('')}</div>
  <p class="help">Other annual bills cover insurance, giving, taxes and fees. Use additional costs for reserves or living costs outside Maal.</p>
 <label>Allowance account for ${year}<select name="account"><option value="">No separate account</option>
 ${accounts.map(a=>`<option value="${esc(a.id)}" ${a.id===c?.account?'selected':''}>${esc(a.name)}</option>`).join('')}</select></label>
 <p class="help">Personal purchases on this account use the allowance only. Funding transfers stay excluded.</p></details>
 <details ${focus==='funds'?'open':''}><summary>Opening balances & bill dates · ${year}</summary>
 <label>Monthly funding day<input name="payday" type="number" required min="1" max="31" value="${c?.payday||1}"></label>
 ${simpleFunds.map(k=>`<h3>${simpleFields[k]}</h3><div class="sf-edit">
 ${input('open_'+k,'January opening balance',c?.opening[k])}
 ${input('bill_'+k,'Next bill',c?.bills[k]?.amount)}</div>
 <label>Due date<input type="date" min="${year}-01-01" max="${year}-12-31" name="due_${k}" value="${c?.bills[k]?.date||''}"></label>`).join('')}
 <label class="inline-check"><input type="checkbox" name="reserve" ${c?.reserve?'checked':''}>Exclude these funds from emergency cash during ${year}</label>
 <p class="help">Use only for funds held in liquid accounts. Exclude them from the separate manual reserve to avoid counting twice.</p>
 </details>
 ${formFooter('Save plan')}</form>`);
 const f=$('#simple-editor'),item=k=>f.elements.namedItem(k),read=k=>item(k).value;
 const initial=new FormData(f),rev=data.revision,month=budgetMonth;
 function preview(){
  const n=k=>Math.round(Number(read(k))*100);
  const left=n('income')-Object.keys(simpleFields).filter(k=>k!=='income').reduce((sum,k)=>sum+n(k),0);
  const sum=k=>Array.from({length:12},(_,i)=>{
   const key=year+'-'+String(i+1).padStart(2,'0');
   if(!c||read(k)!==initial.get(k)&&(read('span')==='year'||key===month||read('span')==='forward'&&key>month))return n(k);
   const saved=c.months[key];
   return Math.round(Number(k==='income'?saved.cycle??saved.income:saved[k])*100);
  }).reduce((a,b)=>a+b,0)/100;
  $('#sf-preview').innerHTML=simpleBalance(left/100)+`<div class="sf-edit-note"><span>${year} income · ${budgetMoney(sum('income'))}</span><span>Travel · ${budgetMoney(sum('travel'))}</span><span>Retirement · ${budgetMoney(sum('retirement'))}</span></div>`;
 }
 f.addEventListener('input',preview);preview();
 if(focus==='funds')item('payday').focus();
 else if(focus&&simpleFields[focus])item(focus).select();
 f.addEventListener('submit',async e=>{
  e.preventDefault();e.stopPropagation();
  const button=f.querySelector('[type=submit]');
  if(button.disabled)return;
  button.disabled=true;
  try{
   if(amountsHidden)throw Error('Show amounts before saving.');
   if(rev!==state.revision)throw Error('The plan changed. Reopen the editor.');
   const changed=k=>!c||read(k)!==initial.get(k);
   const amounts=Object.fromEntries(Object.keys(simpleFields).filter(changed).map(k=>[k,read(k)]));
   const payload={month,span:c?read('span'):'year',amounts,opening:{},bills:{},payday:Number(read('payday')),reserve:item('reserve').checked};
   if(changed('account'))payload.account=read('account')||null;
   for(const k of simpleFunds){
    const date=read('due_'+k),amount=read('bill_'+k);
    if(Boolean(date)!==(Number(amount)>0))throw Error('For '+simpleFields[k]+', enter both the next bill and its date, or clear the date and set the bill to zero.');
    payload.opening[k]=read('open_'+k);
    payload.bills[k]=date?{date,amount}:null;
   }
   await api('/api/planning/simple','POST',payload);
   closeModal();budgetCache=null;await refresh();announce('Budget saved.');
  }catch(error){formError(error);}finally{button.disabled=false;}
 });
}
document.addEventListener('click',e=>{
 const button=e.target.closest?.('button');if(!button)return;
 if(button.dataset.page==='budget')showEmergency=button.classList.contains('home-fund');
 if('simpleEdit' in button.dataset)simpleEditor(button.dataset.simpleEdit);
 if(button.dataset.simpleActivity)simpleActivity(button.dataset.simpleActivity);
 if(button.dataset.simpleMonth){budgetMonth=button.dataset.simpleMonth;simpleStarted=true;setPage('budget');}
},true);
