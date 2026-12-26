'use strict';
pageLabels.budget=['ONE MONTH AT A TIME','Monthly budget','Plan your spending, see what is left, and adjust one month at a time.'];
let budgetMonth=localDate().slice(0,7),budgetCache=null,budgetPending='';
function budgetKey(){return `${budgetMonth}:${reportScope}:${state.revision}`;}
async function loadBudget(){
 const key=budgetKey();if(budgetPending===key)return;budgetPending=key;
 try{const data=await api(`/api/planning/monthly?month=${budgetMonth}&scope=${reportScope}`);if(key===budgetKey())budgetCache={key,data};}
 catch(error){if(key===budgetKey())budgetCache={key,error:error.message};}
 finally{if(budgetPending===key)budgetPending='';if(page==='budget'&&key===budgetKey())render();}
}
function budgetStat(name,value,detail){return `<div class="stat"><div class="stat-label">${name}</div><div class="stat-value">${cash(value,'USD')}</div><p class="stat-sub">${detail}</p></div>`;}
function budgetReviewLinks(){
 const rows=state.transactions.filter(t=>t.date.startsWith(budgetMonth)&&transactionInScope(t));
 return [['transactions','Everyday'],['investments','Investments']].map(([target,title])=>{
  const items=rows.filter(t=>investmentTransaction(t)===(target==='investments'));
  const link=(mode,count)=>count?`<button class="link-button" data-budget-review="${target}" data-mode="${mode}">${title} · ${count} ${mode==='review'?'to review':'pending'}</button>`:'';
  return link('review',items.filter(needsReview).length)+link('pending',items.filter(t=>t.status==='pending').length);
 }).join(' ');
}
function budgetView(){
 if(budgetCache?.key!==budgetKey()){Promise.resolve().then(loadBudget);return '<p role="status">Loading monthly budget…</p>';}
 if(budgetCache.error)return `<p class="form-error">${esc(budgetCache.error)}</p><button class="secondary" data-budget-retry>Retry</button>`;
 const d=budgetCache.data;
 return `<div class="budget-toolbar"><div class="section-actions"><button class="secondary" aria-label="Previous month" data-budget-step="-1">Previous month</button><label>Budget month<input id="budget-month" type="month" min="1900-01" max="2100-12" value="${budgetMonth}"></label><button class="secondary" aria-label="Next month" data-budget-step="1">Next month</button></div><button class="primary" data-budget-add>Add monthly budget</button></div>
 <p>${esc(reportScope==='household'?'Household':whoLabels[reportScope])} · ${d.as_of?`Posted actuals through ${d.as_of}`:'Future month; actuals have not started'}. </p>
 ${d.missing_conversions.length||d.partial?'<p class="warning">Some amounts are unavailable. Actuals and category totals may be incomplete.</p>':''}
 ${d.plan.issues.length?'<p class="warning">Some plan assumptions need attention. Check plan amounts and allocation percentages under Plans & history before relying on the planned surplus.</p>':''}
 ${d.review||d.pending?`<p class="warning">Excluded from actuals · ${d.review} unclassified · ${d.pending} pending</p><div class="budget-links">${budgetReviewLinks()}</div>`:''}
 <section class="stats" aria-label="Monthly budget summary">${budgetStat('Spending budget',d.plan.spending,'Whole month')}${budgetStat('Actual spending',d.spending,'Expenses less refunds')}${budgetStat('Budget remaining',d.remaining,d.unbudgeted?`${d.unbudgeted} categories have no recorded budget`:'Budget less all posted spending')}</section>
 <section class="card"><div class="card-head"><h2>Spending by group</h2><button class="link-button" data-page="coverage">Check history coverage</button></div><div class="card-body"><p class="help">Changes apply to ${budgetMonth} only.</p>
 ${d.groups.map(g=>`<details class="budget-group"><summary><strong>${esc(g.name)}</strong><span>${cash(g.actual,'USD')} spent / ${g.budget===null?'No budget':cash(g.budget,'USD')+' budget'}${g.unbudgeted?` · ${g.unbudgeted} unbudgeted`:''}</span></summary><div class="table-wrap"><table><thead><tr><th>Category</th><th class="right">Budget</th><th class="right">Actual</th><th class="right">Remaining</th><th>Adjust this month</th></tr></thead><tbody>${g.rows.map(r=>`<tr><td>${categoryDisplay(r.category)}</td><td class="right">${r.budget===null?'Not set':cash(r.budget,'USD')}</td><td class="right">${cash(r.actual,'USD')}</td><td class="right ${Number(r.remaining)<0?'budget-over':''}">${r.remaining===null?'—':cash(r.remaining,'USD')}</td><td>${r.records.map(b=>`<button class="link-button" data-budget-edit="${esc(b.id)}">${esc(r.records.length>1?b.label:'Adjust')}${b.override?' · adjusted':''}</button>`).join('<br>')||`<button class="link-button" data-budget-add data-category="${esc(r.category)}">Set budget</button>`}</td></tr>`).join('')}</tbody></table></div></details>`).join('')||'<p>No budgets or spending in this month yet. Add a monthly budget to get started.</p>'}</div></section>
 <section class="card"><div class="card-head"><h2>Income & allocations</h2><button class="link-button" data-page="planning">Manage recurring plans</button></div><div class="card-body budget-plan-grid"><div><span>Planned income</span><strong>${cash(d.plan.income,'USD')}</strong></div><div><span>Actual income</span><strong>${cash(d.income,'USD')}</strong></div><div><span>Fixed savings / deductions</span><strong>${cash(d.plan.fixed_allocations,'USD')}</strong></div><div><span>Planned surplus before percentage allocations</span><strong>${cash(d.plan.surplus,'USD')}</strong></div></div><p class="budget-plan-help">Actual income includes posted entries only. Overview and Reports can also include elapsed estimated paydays. Edit recurring assumptions under Plans & history. Monthly adjustments also flow through the existing planning reports.</p></section>`;
}
extraViews.budget=budgetView;
function budgetEdit(id){
 const r=budgetCache.data.records.find(x=>x.id===id);
 modal(`Adjust ${r.label}`,`<form id="budget-adjust" data-id="${esc(id)}"><p>${budgetMonth} only · ${esc(whoLabels[r.ownership])} · ${esc(r.category)}</p><label>Budget for this month<input type="number" name="amount" step="0.01" min="0" required class="private-input" value="${esc(r.amount??'')}"></label><label>Note (optional)<textarea name="note" maxlength="1000">${esc(r.override?.note||'')}</textarea></label><p>Your other months and original recurring plan stay unchanged.</p>${formFooter('Save monthly adjustment')}${r.override?`<button class="secondary" type="button" data-budget-reset="${esc(id)}">Use recurring baseline</button>`:''}</form>`);
}
function budgetAdd(category='Groceries'){
 modal('Add monthly budget',`<form id="budget-add"><p>Spending budget for ${budgetMonth}. Existing budgets remain in place; this adds a separate budget line.</p>${wsField('label','Budget name','','text','required maxlength="200"')}${wsSelect('ownership','Reporting owner',whoLabels,reportScope)}${categoryFields(category,'expense')}${wsField('amount','Monthly budget','','number','min="0" step="0.01" required class="private-input"')}<label class="inline-check"><input type="checkbox" name="recurring">Repeat monthly from ${budgetMonth}</label>${formFooter('Save budget')}</form>`);
}
document.addEventListener('click',async e=>{
 const step=e.target.closest('[data-budget-step]'),edit=e.target.closest('[data-budget-edit]'),add=e.target.closest('[data-budget-add]'),reset=e.target.closest('[data-budget-reset]');
 try{
  if(step){const d=new Date(`${budgetMonth}-01T12:00:00Z`);d.setUTCMonth(d.getUTCMonth()+Number(step.dataset.budgetStep));const next=d.toISOString().slice(0,7);if(next>='1900-01'&&next<='2100-12'){budgetMonth=next;render();}}
  if(e.target.closest('[data-budget-retry]')){budgetCache=null;render();}
  if(edit)budgetEdit(edit.dataset.budgetEdit);
  if(add)budgetAdd(add.dataset.category||'Groceries');
  if(reset){await api(`/api/planning/${reset.dataset.budgetReset}/month`,'POST',{month:budgetMonth,reset:true});closeModal();await refresh();}
  const review=e.target.closest('[data-budget-review]');
  if(review)await openMonthActivity(budgetMonth,review.dataset.budgetReview,review.dataset.mode==='pending'?{mode:'pending'}:{review:true});
 }catch(error){if($('#modal').open)formError(error);else announce(error.message,true);}
});
document.addEventListener('change',e=>{if(e.target.id==='budget-month'&&/^\d{4}-\d{2}$/.test(e.target.value)&&e.target.value>='1900-01'&&e.target.value<='2100-12'){budgetMonth=e.target.value;render();}});
document.addEventListener('submit',async e=>{
 const f=e.target;if(!['budget-adjust','budget-add'].includes(f.id))return;e.preventDefault();const b=f.querySelector('[type="submit"]');b.disabled=true;
 try{const v=Object.fromEntries(new FormData(f));if(f.id==='budget-adjust')await api(`/api/planning/${f.dataset.id}/month`,'POST',{...v,month:budgetMonth});else await api('/api/planning','POST',{...v,date:budgetMonth+'-01',kind:'budget',currency:'USD',basis:'forecast',recurring:v.recurring==='on'});closeModal();await refresh();}
 catch(error){formError(error);}finally{b.disabled=false;}
});
