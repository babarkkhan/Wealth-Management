'use strict';
iconPaths.edit='M4 16l12-12 4 4-12 12H4zM14 6l4 4';
pageLabels.budget=['PLANNING','Monthly budget','Compare spending to your category limits.'];
let budgetMonth=localDate().slice(0,7),budgetCache=null,budgetPending='',budgetMode='month',budgetOver=false;
function budgetKey(){return [budgetMonth.slice(0,4),reportScope,state.revision,localDate()].join(':');}
async function loadBudget(){
 const key=budgetKey();
 if(budgetPending===key)return;
 budgetPending=key;
 try{
  const data=await api('/api/planning/year?month='+budgetMonth+'&scope='+reportScope);
  if(key===budgetKey()){
   if(data.revision!==state.revision){await refresh();if(key===budgetKey())throw new Error('Refresh the budget to see recent changes.');}
   else budgetCache={key,data};
  }
 }catch(error){if(key===budgetKey())budgetCache={key,error:error.message};}
 finally{if(budgetPending===key)budgetPending='';if(page==='budget'&&key===budgetKey())render();}
}
const budgetNames=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const budgetIndex=()=>Number(budgetMonth.slice(5))-1;
const budgetSelected=()=>budgetCache.data.months[budgetIndex()];
const wholeUSD=new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',maximumFractionDigits:0});
const budgetMoney=n=>n==null?'—':privateText(wholeUSD.format(Number(n)));
function budgetRange(){
 const y=budgetCache.data;
 if(budgetMode==='full')return y.year+' annual plan';
 if(budgetMode==='ytd')return 'Year to date · '+(y.through||y.year);
 return budgetNames[budgetIndex()]+' '+y.year;
}
function budgetMeter(r){
 if(r.budget==null||r.actual==null)return '';
 const spent=Number(r.actual),limit=Number(r.budget);
 const fraction=limit>0?spent/limit:spent>0?1:0;
 return '<progress aria-hidden="true" max="1" value="'+Math.max(0,Math.min(fraction,1))+'"></progress>';
}
function budgetSetMonth(key){
 if(!/^\d{4}-(0[1-9]|1[0-2])$/.test(key)||key<'1900-01'||key>'2100-12')return;
 budgetMonth=key;budgetMode='month';budgetOver=false;render();
}
function budgetCatalog(){
 return state.category_groups.filter(g=>g.type==='spending'&&g.id!=='business').flatMap(g=>g.children);
}
function budgetReviewLinks(){
 const rows=state.transactions.filter(t=>t.date.startsWith(budgetMonth)&&transactionInScope(t));
 return [['transactions','Everyday'],['investments','Investments']].map(([target,title])=>{
  const items=rows.filter(t=>investmentTransaction(t)===(target==='investments'));
  const link=(mode,count)=>count?`<button class="link-button" data-budget-review="${target}" data-mode="${mode}">${title} · ${count} ${mode==='review'?'to review':'pending'}</button>`:'';
  return link('review',items.filter(needsReview).length)+link('pending',items.filter(t=>t.status==='pending').length);
 }).join(' ');
}
function budgetCalendar(y){
 const current=localDate().slice(0,7);
 const controls=y.months.map((r,i)=>`<button class="bm-tile ${Number(r.remaining)<0?'bm-over':''}" data-bm-month="${r.month}" aria-pressed="${budgetMode==='month'&&budgetMonth===r.month}">${budgetNames[i]}${budgetMeter(r)}</button>`).join('');
 const rows=y.months.map((r,i)=>`<button class="bm-line ${Number(r.remaining)<0?'bm-over':''}" data-bm-month="${r.month}">
 <b>${budgetNames[i]}${r.partial?' *':''}</b><span>${budgetMoney(r.budget)}</span><span>${budgetMoney(r.actual)}</span><span class="bm-left">${budgetMoney(r.remaining)}</span></button>`).join('');
 return `<section class="card bm-calendar">
 <div class="bm-head"><div><strong>${y.year} plan</strong> · ${budgetMoney(y.full.budget)} ${y.full.unplanned?`<small>(${12-y.full.unplanned}/12 months)</small>`:''}</div>
 <div><button class="link-button" data-bm-month="${current}">Today</button>
 ${[...new Set(Object.keys(state.household_limits||{}).map(k=>k.slice(0,4)))].sort().filter(year=>year!==y.year&&reportScope==='household').map(year=>`<button class="link-button" data-bm-month="${esc(year)}-01">${esc(year)} plan</button>`).join('')}</div></div>
 <div class="bm-strip">${controls}</div>
 <details class="bm-year"><summary>Compare all 12 months</summary><div class="bm-line bm-labels"><span>Month</span><span>Budget</span><span>Actual</span><span>Left</span></div>${rows}
 ${y.full.partial?'<p class="warning">* Check missing rates or planning assumptions.</p>':''}</details></section>`;
}
function budgetByCategory(d){
 const household=reportScope==='household', catalog=budgetCatalog();
 const rows=d.rows.slice();
 if(household&&!budgetOver)for(const c of catalog)if(!rows.some(r=>r.category===c.id))rows.push({category:c.id,budget:null,actual:d.actual===null?null:'0.00',remaining:null});
 const groups=new Map();
 for(const r of rows){
  if(budgetOver&&!(Number(r.remaining)<0))continue;
  const group=categoryInfo(r.category).group?.name||'Review';
  if(!groups.has(group))groups.set(group,[]);
  groups.get(group).push(r);
 }
 const body=[...groups].map(([group,items])=>`<h3>${esc(group)}</h3>`+items.map(r=>{
  const c=esc(r.category),meta=categoryInfo(r.category);
  const edit=household&&catalog.some(item=>item.id===r.category);
  const link=edit?`<button class="link-button" data-bm-edit="${c}" aria-label="Edit ${c} budget">${r.budget==null?'Set limit':budgetMoney(r.budget)+' '+icon('edit')}</button>`:budgetMoney(r.budget);
  const records=budgetSelected().records.filter(b=>b.category===r.category);
  const legacy=!household&&budgetMode==='month'?(records.map(b=>`<button class="link-button" data-budget-edit="${esc(b.id)}">${esc(records.length>1?b.label:'Adjust')}</button>`).join('')||`<button class="link-button" data-budget-add data-category="${c}">Add</button>`):'';
  return `<div class="bm-category ${Number(r.remaining)<0?'bm-over':''}">
    <div class="bm-title">${categoryIcon(meta)}<span>${c}</span>${legacy}</div>
    <div data-label="Budget">${link}</div>
    <div data-label="Actual">${r.actual==null?'—':`<button class="link-button" data-bm-detail="${c}" aria-label="See ${c} activity">${budgetMoney(r.actual)}</button>`}</div>
    <div class="bm-left" data-label="Left">${budgetMoney(r.remaining)}${budgetMeter(r)}</div></div>`;
 }).join('')).join('');
 return `<section class="card bm-table"><div class="bm-head"><h2>Categories</h2>
 <button class="secondary" data-bm-filter aria-pressed="${budgetOver}">${budgetOver?'Show all':'Over budget'} · ${d.rows.filter(r=>Number(r.remaining)<0).length}</button></div>
 <div class="bm-category bm-labels"><span>Category</span><span>Budget</span><span>Actual</span><span>Left</span></div>
 ${body||'<p class="card-body">No matching categories.</p>'}</section>`;
}
function budgetView(){
 if(typeof simpleStart==='function')simpleStart();
 if(budgetCache?.key!==budgetKey()){Promise.resolve().then(loadBudget);return '<p role="status">Loading budget…</p>';}
 if(budgetCache.error)return `<p class="form-error">${esc(budgetCache.error)}</p><button class="secondary" data-budget-retry>Retry</button>`;
 const y=budgetCache.data,m=budgetSelected(),d=budgetMode==='month'?m:y[budgetMode],home=reportScope==='household';
 if(home&&y.simple)return simpleBudget(y,m);
 const over=Number(d.remaining)<0;
 const label=budgetMode==='full'?'Annual budget':budgetMode==='ytd'?'Budget to date':'Monthly budget';
 const status=budgetMode==='month'?m.as_of:y.through;
 const stat=(name,value)=>`<div><span>${name}</span><strong>${budgetMoney(value)}</strong></div>`;
 return `<div class="bm">
 <div class="budget-toolbar"><div class="section-actions"><button class="secondary" aria-label="Previous month" data-budget-step="-1">‹</button>
 <label>Budget month<input id="budget-month" type="month" min="1900-01" max="2100-12" value="${budgetMonth}"></label>
 <button class="secondary" aria-label="Next month" data-budget-step="1">›</button></div>
 ${home?'<div class="section-actions"><button class="secondary" data-bm-edit="">Edit limits</button><button class="primary" data-simple-edit>Use simple budget</button></div>':'<button class="primary" data-budget-add>Add monthly budget</button>'}</div>
 ${home&&y.group_history?planHistory(y):''}
 ${home&&y.emergency?fundCard(y.emergency):''}
 ${budgetCalendar(y)}
 <div class="bm-mode">${[['month',budgetNames[budgetIndex()]+' '+y.year],['ytd','Year to date'],['full','Full year']].map(([id,label])=>`<button data-bm-mode="${id}" aria-pressed="${budgetMode===id}" ${id==='ytd'&&!y.through?'disabled':''}>${label}</button>`).join('')}</div>
 <section class="card bm-summary ${over?'bm-over':''}" aria-label="Budget summary">
 <div class="bm-head"><strong>${home?'Household':esc(whoLabels[reportScope])}</strong><span>${status?'Posted through '+status:'Upcoming · no actuals yet'}</span></div>
 <div class="bm-stats">${stat(label,d.budget)}${stat('Actual spending',d.actual)}${stat(over?'Over budget':'Remaining',over?Math.abs(Number(d.remaining)):d.remaining)}</div>${budgetMeter(d)}
 </section>
 ${d.partial?'<p class="warning">Incomplete totals. Check conversion rates or missing plan values before relying on the difference.</p>':''}
 ${d.unplanned?'<p class="warning">Some months have no limits. All posted spending is included.</p>':''}
 ${d.review||d.pending?`<p class="warning">Outside actuals · ${d.review} unclassified · ${d.pending} pending</p>${budgetMode==='month'?budgetReviewLinks():''}`:''}
 ${home?'<p class="bm-note">Household expenses less category refunds. Business costs and general reimbursements are separate.</p>':''}
 ${budgetByCategory(d)}
 ${home&&status?`<section class="card"><div class="bm-head"><h2>Reconcile to Maal</h2></div><div class="bm-stats">${stat('Business costs',d.business)}${stat('Reimbursements',d.reimbursements)}${stat('Net spending',d.net)}</div></section>`:''}
 ${budgetMode==='month'?`<details class="card bm-more"><summary>Income & allocations · ${esc(budgetRange())}</summary>
 <div class="bm-stats">${stat('Planned income',m.plan.income)}${stat('Posted income',m.income)}${stat('Fixed allocations',m.plan.fixed_allocations)}</div>
 <button class="link-button" data-page="planning">Manage recurring plans</button></details>`:''}</div>`;
}
extraViews.budget=budgetView;
function budgetEdit(id){
 const r=budgetSelected().records.find(x=>x.id===id);
 modal(`Adjust ${r.label}`,`<form id="budget-adjust" data-id="${esc(id)}"><p>${budgetMonth} only · ${esc(whoLabels[r.ownership])} · ${esc(r.category)}</p><label>Budget for this month<input type="number" name="amount" step="0.01" min="0" required class="private-input" value="${esc(r.amount??'')}"></label><label>Note (optional)<textarea name="note" maxlength="1000">${esc(r.override?.note||'')}</textarea></label><p>Your other months and original recurring plan stay unchanged.</p>${formFooter('Save monthly adjustment')}${r.override?`<button class="secondary" type="button" data-budget-reset="${esc(id)}">Use recurring baseline</button>`:''}</form>`);
}
function budgetAdd(category='Groceries'){
 modal('Add monthly budget',`<form id="budget-add"><p>Spending budget for ${budgetMonth}. Existing budgets remain in place; this adds a separate budget line.</p>${wsField('label','Budget name','','text','required maxlength="200"')}${wsSelect('ownership','Reporting owner',whoLabels,reportScope)}${categoryFields(category,'expense')}${wsField('amount','Monthly budget','','number','min="0" step="0.01" required class="private-input"')}<label class="inline-check"><input type="checkbox" name="recurring">Repeat monthly from ${budgetMonth}</label>${formFooter('Save budget')}</form>`);
}
function budgetLimits(category){
 const m=budgetSelected(),year=budgetMonth.slice(0,4);
 const inputs=budgetCatalog().filter(c=>!category||c.id===category).map(c=>{
  const row=m.rows.find(r=>r.category===c.id),value=row?.budget??'';
  return `<label>${esc(c.name)}<input class="private-input" type="number" inputmode="decimal" step="0.01" min="0" data-bm-limit="${esc(c.id)}" placeholder="Not set" value="${esc(value)}"></label>`;
 }).join('');
 modal(category?'Edit '+category:'Edit category limits',`<form id="budget-limits" data-revision="${budgetCache.data.revision}">
 <label>Apply monthly amounts to<select name="span"><option value="month">${budgetMonth} only</option>
 <option value="forward">${budgetMonth} through December</option><option value="year" ${budgetMode==='full'?'selected':''}>All of ${year}</option></select></label>
 <p class="help">Values start from ${budgetMonth}. Only edited categories replace existing limits in the selected months. Use zero for no allowance. Clear a limit to restore any underlying plans.</p>
 <div class="bm-inputs">${inputs}</div>
 ${category?'<label class="inline-check"><input type="checkbox" name="repeat">Apply even if this amount is unchanged</label>':''}
 ${category?m.records.filter(r=>r.category===category).map(r=>`<button type="button" class="link-button" data-budget-edit="${esc(r.id)}">Adjust existing line · ${esc(r.label)} · ${budgetMoney(r.amount)}</button>`).join(''):''}
 <p class="bm-preview"></p>${formFooter('Save limits')}</form>`);
 const form=$('#budget-limits');
 function preview(){
  const changes=budgetChanges(form);
  const start=form.elements.span.value==='year'?0:budgetIndex();
  const end=form.elements.span.value==='month'?start:11;
  const months=budgetCache.data.months.slice(start,end+1);
  let delta=0;
  for(const entry of months)for(const [name,value] of Object.entries(changes)){
   delta+=Math.round(Number(value)*100)-Math.round(Number(entry.rows.find(r=>r.category===name)?.budget||0)*100);
  }
  form.querySelector('.bm-preview').innerHTML=Object.values(changes).includes(null)?'Cleared limits will use any underlying plans.':
   `Change across ${months.length} month${months.length===1?'':'s'} · ${cash(delta/100)}`;
 }
 form.addEventListener('input',preview);preview();
}
function budgetChanges(f){
 return Object.fromEntries([...f.querySelectorAll('[data-bm-limit]')].filter(e=>e.value!==e.defaultValue||f.elements.repeat?.checked)
  .map(e=>[e.dataset.bmLimit,e.value===''?null:e.value]));
}
function budgetDetail(category){
 const y=budgetCache.data;
 const from=budgetMode==='month'?budgetMonth+'-01':y.year+'-01';
 const end=budgetMode==='month'?budgetSelected().as_of:y.through;
 const txs=state.transactions.filter(t=>t.date>=from&&t.date<=end&&transactionInScope(t)&&t.status==='posted'&&['expense','refund'].includes(t.kind)&&t.category===category)
  .sort((a,b)=>b.date.localeCompare(a.date));
 const accounts=new Map(state.accounts.map(a=>[a.id,a]));
 modal(category,`<p>${esc(budgetRange())} · Posted activity in original currencies</p>`+txs.map(t=>{
  const a=accounts.get(t.account_id);
  return `<div class="row"><div><strong>${esc(t.description)}</strong><small>${esc(t.date)} · ${esc(a.name)}</small></div><strong>${cash(t.amount,a.currency)}</strong></div>`;
 }).join('')+(txs.length?'':'No posted activity.'));
}
document.addEventListener('click',async e=>{
 const el=e.target.closest('button');if(!el)return;
 const a=el.dataset;
 try{
  if(a.budgetStep){
   const d=new Date(budgetMonth+'-01T12:00:00Z');d.setUTCMonth(d.getUTCMonth()+Number(a.budgetStep));budgetSetMonth(d.toISOString().slice(0,7));
  }
  if(a.bmMonth)budgetSetMonth(a.bmMonth);
  if(a.bmMode){budgetMode=a.bmMode;budgetOver=false;render();}
  if('bmFilter' in a){budgetOver=!budgetOver;render();}
  if('bmEdit' in a)budgetLimits(a.bmEdit);
  if(a.bmDetail)budgetDetail(a.bmDetail);
  if('budgetRetry' in a){budgetCache=null;render();}
  if(a.budgetEdit){if($('#modal').open)closeModal();budgetEdit(a.budgetEdit);}
  if('budgetAdd' in a)budgetAdd(a.category||'Groceries');
  if(a.budgetReset){await api('/api/planning/'+a.budgetReset+'/month','POST',{month:budgetMonth,reset:true});closeModal();await refresh();}
  if(a.budgetReview)await openMonthActivity(budgetMonth,a.budgetReview,a.mode==='pending'?{mode:'pending'}:{review:true});
 }catch(error){if($('#modal').open)formError(error);else announce(error.message,true);}
});
document.addEventListener('change',e=>{if(e.target.id==='budget-month')budgetSetMonth(e.target.value);});
document.addEventListener('submit',async e=>{
 const f=e.target;if(!['budget-adjust','budget-add','budget-limits'].includes(f.id))return;
 e.preventDefault();e.stopImmediatePropagation();
 const b=f.querySelector('[type="submit"]');if(b.disabled)return;b.disabled=true;
 try{
  if(amountsHidden)throw new Error('Show amounts before saving limits.');
  const v=Object.fromEntries(new FormData(f));
  if(f.id==='budget-limits'){
   if(Number(f.dataset.revision)!==state.revision)throw new Error('Your budget changed. Reopen the editor.');
   const limits=budgetChanges(f);
   if(!Object.keys(limits).length)throw new Error('Edit at least one limit before saving.');
   await api('/api/planning/limits','POST',{month:budgetMonth,span:v.span,limits});
  }else if(f.id==='budget-adjust')await api('/api/planning/'+f.dataset.id+'/month','POST',{...v,month:budgetMonth});
  else await api('/api/planning','POST',{...v,date:budgetMonth+'-01',kind:'budget',currency:'USD',basis:'forecast',recurring:v.recurring==='on'});
  closeModal();budgetCache=null;await refresh();announce('Budget saved.');
 }catch(error){if($('#modal').open)formError(error);else announce(error.message,true);}finally{b.disabled=false;}
},true);

// Emergency settings are household-wide, independent of the calendar being browsed.
function fundMonths(value){
 return value==null?'—':privateText(value)+' months';
}
function fundMonthLabel(month){
 return budgetNames[Number(month.slice(5))-1]+' '+month.slice(0,4);
}
function fundStatus(r){
 if(!Object.keys(r.config.essentials).length)return 'Choose essential categories';
 if(r.missing.length)return 'Missing limits · '+r.missing.map(esc).join(', ');
 if(!Number(r.monthly))return 'Select a positive monthly amount';
 if(r.available==null)return 'Add a current checking or savings balance';
 return fundMonths(r.months);
}
function fundSummary(r){
 const diff=Number(r.difference);
 return `<div class="ef-metrics">
 <div><small>Available cash</small><strong>${budgetMoney(r.available)}</strong></div>
 <div><small>Monthly essentials</small><strong>${budgetMoney(r.monthly)}</strong></div>
 <div><small>${r.config.target}-month goal</small><strong>${budgetMoney(r.goal)}</strong></div>
 <div><small>${diff<0?'Still needed':'Above goal'}</small><strong>${budgetMoney(r.difference==null?null:Math.abs(diff))}</strong></div>
 </div>${r.months==null?'':`<progress max="${r.config.target}" value="${Math.min(Number(r.months),r.config.target)}" aria-label="Months covered toward target"></progress>`}
 <div class="ef-context"><span>${fundMonthLabel(r.month)} budget · current cash less reserves</span>
 ${Number(r.earmarked)>0?`<span>Planned bills excluded · ${budgetMoney(r.earmarked)}</span>`:''}
 ${r.balances.some(a=>a.card)?`<span>After card balances · ${fundMonths(r.after_cards)}</span>`:''}</div>
 ${r.partial?'<p class="warning">Estimate only. Check stale or missing balances and exchange rates.</p>':''}`;
}
function fundCard(r){
 return `<section class="card ef-card" aria-label="Emergency fund">
 <div class="ef-heading"><div><h2>Emergency fund</h2><strong class="ef-coverage">${fundStatus(r)}</strong></div>
 <button class="secondary" data-fund-edit>Edit essentials</button></div>${fundSummary(r)}</section>`;
}
function fundValues(f){
 const essentials={};
 for(const row of f.querySelectorAll('[data-ef-row]')){
  if(row.querySelector('[type=checkbox]').checked)
   essentials[row.dataset.efRow]=row.querySelector('[type=number]').value||null;
 }
 return {essentials,target:Number(f.elements.target.value),reserved:f.elements.reserved.value||'0',month:f.elements.reference.value||null};
}
function fundEditor(r){
 const cfg=r.config;
 const liquid=r.balances.map(a=>`<div class="ef-account">
 <div>${esc(a.name)}<small>${a.card?'Credit card':'Liquid'} · ${esc(a.date||'No balance')}${a.stale?' · Stale':''}</small></div>
 <strong>${budgetMoney(a.amount)}</strong></div>`).join('');
 const choices=budgetCatalog().map(c=>{
  const selected=Object.hasOwn(cfg.essentials,c.id);
  return `<div data-ef-row="${esc(c.id)}">
   <label class="ef-choice"><input type="checkbox" ${selected?'checked':''}><span>${esc(c.name)}
    <small data-ef-price>${r.limits[c.id]==null?'No limit':budgetMoney(r.limits[c.id])}</small></span></label>
   <label><input aria-label="${esc(c.name)} emergency amount" type="number" min="0" step="0.01" inputmode="decimal" class="private-input" value="${esc(cfg.essentials[c.id]??'')}" placeholder="Use budget" ${selected?'':'disabled'}></label></div>`;
 }).join('');
 modal('Emergency fund',`<form id="ef-settings">
 <div class="ef-preview">${fundSummary(r)}</div>
 <details class="ef-sources"><summary>Balances · ${budgetMoney(r.liquid)} liquid</summary>
 ${liquid||'<p>No visible bank balances.</p>'}
 <p class="help">Checking, savings and debit balances count. The second estimate subtracts positive card debt. Hidden, archived and investment accounts are excluded.</p></details>
 <div class="ef-controls">
 <label>Target in months<input type="number" name="target" min="1" max="36" step="1" required value="${cfg.target}"></label>
 <label>Cash reserved elsewhere<input type="number" class="private-input" min="0" step="0.01" name="reserved" inputmode="decimal" value="${esc(cfg.reserved)}"></label>
 <label>Budget month<input name="reference" type="month" min="1900-01" max="2100-12" value="${esc(cfg.month||'')}"></label></div>
 <p class="help">Leave the month blank to follow the current or next saved budget. Cash always uses the latest balances.</p>
 <h3>Essential categories</h3>
 <p class="help">Check what you would keep paying. Leave each amount blank to follow the budget, or enter an emergency amount. Your regular limits stay unchanged.</p>
 <div class="ef-options">${choices}</div>
 <div class="form-actions"><strong class="ef-live" role="status">${fundStatus(r)}</strong>
 <button type="button" class="secondary" data-action="close">Cancel</button><button class="primary" type="submit">Save</button></div></form>`);
 const f=$('#ef-settings'),live=f.querySelector('.ef-live'),preview=f.querySelector('.ef-preview');
 const submit=f.querySelector('[type=submit]');
 let timer,sequence=0;
 function closePreview(){clearTimeout(timer);sequence++;}
 $('#modal').addEventListener('close',closePreview,{once:true});
 f.addEventListener('input',e=>{
  const row=e.target.closest('[data-ef-row]');
  if(row)row.querySelector('[type=number]').disabled=!row.querySelector('[type=checkbox]').checked;
  closePreview();
  const version=sequence;
  live.textContent='Updating…';
  preview.hidden=true;
  if(!f.checkValidity()){live.textContent='Check inputs';return;}
  timer=setTimeout(async()=>{
   try{
    const result=await api('/api/planning/emergency/preview','POST',fundValues(f));
    if(version!==sequence)return;
    if(result.revision!==r.revision)throw new Error('Refresh for new balances.');
    for(const item of f.querySelectorAll('[data-ef-row]')){
     const price=result.limits[item.dataset.efRow];
     item.querySelector('[data-ef-price]').innerHTML=price==null?'No limit':budgetMoney(price);
    }
    live.innerHTML=fundStatus(result);preview.innerHTML=fundSummary(result);preview.hidden=false;
   }catch(err){if(version===sequence)live.textContent=err.message;}
  },180);
 });
 f.addEventListener('submit',async e=>{
  e.stopPropagation();e.preventDefault();if(submit.disabled)return;
  if(amountsHidden)return formError(new Error('Show amounts before saving.'));
  if(state.revision!==r.revision)return formError(new Error('Refresh before editing your emergency fund.'));
  closePreview();submit.disabled=true;
  try{
   await api('/api/planning/emergency','POST',fundValues(f));
   closeModal();budgetCache=null;await refresh();announce('Emergency fund settings saved.');
  }catch(err){formError(err);}finally{submit.disabled=false;}
 });
}
document.addEventListener('click',e=>{
 if(e.target.closest('[data-fund-edit]'))fundEditor(budgetCache.data.emergency);
});
