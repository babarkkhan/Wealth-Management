'use strict';
pageLabels.tax=['PLANNING','Tax planning',''];
iconPaths.tax='M5 3h14v18l-3-2-4 2-4-2-3 2V3M9 7h6M9 15l6-5M9 10h.1M15 15h.1';
extraViews.tax=()=>'<div id="tax-workspace" aria-live="polite">Loading the 2026 projection…</div>';
const taxPath='/api/tax/2026';
let taxData=null;
const taxDate=s=>s?wealthDate(s.slice(0,10),true):'No date';
const taxMoney=n=>n==null?'Unknown':privateText(new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',maximumFractionDigits:0}).format(n));
const taxLine=(label,amount,exact=false)=>`<div class="tax-line"><span>${label}</span><strong>${exact?cash(amount):taxMoney(amount)}</strong></div>`;
const taxEdit=(key,text='Edit')=>`<button type="button" class="link-button" data-tax-edit="${key}">${text}</button>`;
function taxStatus(g){
 if(!g.record.updated)return 'Missing';
 if(g.changed)return 'Records changed';
 if(g.fields.some(f=>f.kind==='treatment'&&g.record.values[f.name]==='Hold'))return 'On hold';
 if(g.stale)return 'Check date';
 return g.record.confirmed?'Confirmed':'Review';
}
function taxPerson(p,i,d){
 const ok=p.potential!=null, risk=Number(p.potential)>0;
 const manual=Number(p.trad)!==Number(p.traditional)||Number(p.direct)!==Number(p.roth);
 const status=risk?'Check eligibility':!d.groups.family.record.updated?'Check age':!p.linked&&!manual?'No source':!ok?'Check inputs':Number(p.used)===Number(p.cap)?'Funded':'Tracked';
 const labels={traditional:'Traditional contribution',roth:'Direct Roth',conversion:'Roth conversion'};
 return `<section class="card tax-person">
 <div class="tax-title"><h3>${esc(p.name)}</h3><span class="tax-flag ${risk||!ok||!p.linked?'warn':''}">${status}</span></div>
 <div class="tax-sum">${cash(p.used)} <span>of ${taxMoney(p.cap)}</span></div>
 ${privateMarkup(`<progress value="${Math.max(0,Math.min(+p.used,+p.cap))}" max="${p.cap}" aria-label="Annual IRA contributions"></progress>`)}
 ${taxLine('Traditional',p.trad,true)}${taxLine('Direct Roth',p.direct,true)}${taxLine('Converted · counted separately',p.conversion,true)}
 ${ok?taxLine('Direct Roth limit after traditional',p.directCap,true):''}
 ${risk?`<div class="tax-alert">${taxLine('Possible excess',p.potential,true)}Confirm joint income and the contribution year before requesting a correction.</div>`:''}
 <details><summary>Contribution records (${p.events.length})</summary>
 ${p.events.map(e=>taxLine(`${labels[e.kind]}<small>${taxDate(e.date)} · ${esc(e.source)}${e.captured?' · imported '+taxDate(e.captured):''}${e.prior?' · prior year':''}</small>`,e.amount,true)).join('')||'<p>No recognized posted contributions in linked IRAs.</p>'}
 ${manual?'<p>Manual adjustments also affect the totals.</p>':''}
 ${taxEdit('accounts','Review sources')} · ${taxEdit('outside','Adjust totals')}</details></section>`;
}
function taxEntry(d,k){
 const g=d.groups[k],r=g.record,status=taxStatus(g);
 return `<section class="tax-input-row"><div class="tax-title"><h3>${esc(g.title)}</h3>${taxEdit(k,r.updated?'Review':'Set up')}</div>
 <div class="tax-meta"><span class="tax-flag ${status==='Confirmed'?'':'warn'}">${status}</span>
 ${r.updated?`${esc(r.source)} · as of ${taxDate(r.asof)} · saved ${taxDate(r.updated)}`:'No source yet'}</div>
 ${r.note?`<p class="tax-confidential">${esc(r.note)}</p>`:''}
 ${r.updated?`<details><summary>Values used</summary>${g.fields.map(f=>{
   const v=r.values[f.name];
   const value=f.kind==='check'?(v?'Yes':'No'):['role','treatment'].includes(f.kind)?esc(v||(f.kind==='treatment'?'Hold':'Unassigned')):!v?(f.name==='eligible'?'All foreign pay':f.name==='cap'?'General limit':k==='payments'&&f.name!=='additional'?'Unknown':'Assumed zero'):['count','days'].includes(f.kind)?privateText(v):cash(v);
   return `<div class="tax-line"><span>${f.kind==='treatment'?'<span class="tax-confidential">'+esc(f.label)+'</span> '+cash(f.amount):esc(f.label)}</span><strong>${value}</strong></div>`;
 }).join('')}</details>`:''}</section>`;
}
function renderTax(d){
 const c=d.estimate, values=k=>d.groups[k].record.values||{};
 const need=Object.keys(d.groups).filter(k=>taxStatus(d.groups[k])!=='Confirmed');
 const claims=d.people.some(p=>+p.potential>0);
 const ledgerLabels={work:'Selected earned income',misc:'Selected other income',ordinary:'Interest & ordinary distributions',qualified:'Qualified dividends',gains:'Long-term distributions'};
 const scenario=(name,s)=>s?`<div class="tax-line"><span>${name}<small>Roth MAGI ${taxMoney(s.magi)}</small></span><strong>${taxMoney(s.total)} tax</strong></div>`:'';
 const subtitle=d.sync?'Last bank fetch '+esc(bankTime(d.sync)):'Manual records';
 return `<div class="tax-layout"><div class="tax-title tax-top"><strong>2026 · Federal · Joint scenario${need.length?' · Draft':''}</strong><button class="secondary" data-tax-jump>Review inputs (${need.length})</button></div>
 ${d.issues.map(msg=>`<div class="tax-alert">${esc(msg)}</div>`).join('')}
 ${c?`<section class="tax-hero">
  <div><span>Estimated federal tax</span><strong>${taxMoney(c.total)}</strong><small>Before payments</small></div>
  <div><span>Roth modified AGI</span><strong>${taxMoney(c.magi)}</strong><small>${claims?'Check direct contribution':'Joint income test'}</small></div>
  <div><span>${c.balance==null?'Remaining tax':c.balance<0?'Estimated overpayment':'Estimated remaining'}</span><strong>${taxMoney(c.balance==null?null:Math.abs(c.balance))}</strong>${taxEdit('payments',c.balance==null?'Add federal payments':'Review payments')}</div>
 </section>`:`<section class="card tax-box"><h2>Start your projection</h2><p>Use full-year US dollar amounts for both spouses. Save a draft to check an assumption later.</p>${taxEdit(!values('family').joint?'family':!d.groups.earned.record.updated?'earned':'abroad','Continue setup →')}</section>`}
 <div class="tax-title"><h2>IRA contributions</h2>${taxEdit('accounts','Link IRAs')}</div>
 <div class="tax-pair">${d.people.map((p,i)=>taxPerson(p,i,d)).join('')}</div>
 <div class="tax-note">Direct Roth eligibility phases out from ${taxMoney(242000)} to ${taxMoney(252000)} of joint modified AGI. Conversions do not use contribution room. Check year-end traditional, SEP and SIMPLE IRA balances for each spouse.</div>
 ${c?`<div class="tax-pair"><section class="card tax-box"><h2>How the estimate works</h2>
 ${taxLine('Gross pay & earned income',c.pay)}${taxLine('Investment income',c.investment)}${taxLine('Other ordinary income',Number(values('other').misc||0)+Number(d.income.misc||0))}
 ${taxLine('Taxable conversions',values('other').taxableConversion||0)}${taxLine('Foreign earned income exclusion',-c.feie)}${taxLine('Housing exclusion',-c.housing)}
 ${taxLine('IRA & other deductions',-(Number(values('other').adjust||0)+Number(values('other').iraDeduction||0)))}
 ${taxLine('Adjusted gross income',c.agi)}${taxLine('Standard deduction',-32200)}${taxLine('Taxable income',c.taxable)}
 ${taxLine('Regular income tax',c.federal)}${taxLine('Child credit used',-c.child)}${taxLine('Net investment income tax',c.niit)}${taxLine('Additional tax entered',values('payments').additional||0)}
 ${taxLine('Projected tax',c.total)}${taxLine('Payments recorded',c.paid)}</section>
 <section class="card tax-box"><h2>What changes the result?</h2>
 ${scenario('Current estimate',c)}${scenario('Without other foreign allowances',d.withoutBenefits)}${scenario('Without foreign exclusions',d.withoutExclusion)}
 <p>Excluded pay still sets the tax rate on remaining income. For the Roth income test, Maal adds back foreign exclusions and the IRA deduction, and removes taxable conversions.</p>
 ${taxEdit('earned','Review earnings')} · ${taxEdit('abroad','Review exclusions')}
 <details><summary>Scope & IRS guidance</summary>
 <p>2026 married filing jointly, both under 65. Standard deduction and nonrefundable child credit only. One foreign employee. Uses federal rate brackets, preferential rates and an estimate of net investment income tax.</p>
 <p>Excludes state taxes, AMT, payroll taxes, automatic self-employment tax, refundable credits, foreign tax credits and other unentered items. Confirm final tax forms, loss carryovers and eligibility with your preparer.</p>
 <a href="https://www.irs.gov/irb/2025-45_IRB" target="_blank" rel="noreferrer">Rates</a> · <a href="https://www.irs.gov/instructions/i2555" target="_blank" rel="noreferrer">Foreign income</a> · <a href="https://www.irs.gov/instructions/i8606" target="_blank" rel="noreferrer">IRAs</a></details></section></div>`:''}
 <section class="card tax-box" id="tax-assumptions" tabindex="-1"><h2>Assumptions & sources</h2><p>Bank sync updates the ledger. You control these assumptions. Source dates over 60 days old are flagged.</p>
 ${d.order.map(k=>taxEntry(d,k)).join('')}</section>
 <section class="card tax-box"><h2>From the ledger</h2><p>${subtitle}. Only recognized posted USD records count. Brokerage sales, prior-year distributions, tax withheld and unclassified credits require separate review.</p>
 ${Object.keys(ledgerLabels).filter(k=>d.income[k]!=null).map(k=>taxLine(ledgerLabels[k],d.income[k],true)).join('')}
 <details><summary>Included income (${d.details.length})</summary>${d.details.map(t=>taxLine(`${esc(t.label)}<small>${taxDate(t.date)} · ${ledgerLabels[t.kind]}</small>`,t.amount,true)).join('')}</details>
 <details><summary>Check separately · excluded (${d.review.length})</summary><p>Check deposits against tax documents. Unrecognized IRA and brokerage entries need a separate review.</p>
 ${d.review.map(t=>taxLine(`<span class="tax-confidential">${esc(t.label)}</span><small>${taxDate(t.date)}</small>`,t.amount,true)).join('')}${taxEdit('credits','Review deposits')}</details></section></div>`;
}
async function loadTaxPlan(){
 const host=$('#tax-workspace');
 if(!host)return;
 try{
  const d=await api(taxPath);
  if(!host.isConnected)return;
  if(d.revision!==state.revision){host.innerHTML='<button class="secondary" data-tax-reload>Records changed · reload</button>';return;}
  taxData=d;
  host.innerHTML=renderTax(d);
 }catch(e){host.innerHTML=`<p role="alert">${esc(e.message)}</p><button class="secondary" data-tax-reload>Retry</button>`;}
}
function editTax(key){
 if(amountsHidden)return announce('Show amounts to review tax inputs.');
 const d=taxData,g=d.groups[key],r=g.record;
 const options=(items,v)=>items.map(i=>`<option value="${esc(i)}" ${v===i?'selected':''}>${esc(i)}</option>`).join('');
 const inputs=g.fields.map(f=>{
  const v=r.values?.[f.name],name=esc(f.name),title=esc(f.label);
  if(f.kind==='check')return `<label class="inline-check"><input name="${name}" type="checkbox" ${v?'checked':''}>${title}</label>`;
  if(f.kind==='treatment')return `<label>${title} · ${cash(f.amount)}<select name="${name}">${options(['Hold','Already included','Non-taxable','Earned income','Other income','Ordinary dividend','Qualified dividend','Long-term distribution'],v)}</select></label>`;
  if(f.kind==='role')return `<label>${title}<select name="${name}">${options(['exclude','traditional','roth'],v)}</select></label>`;
  const count=['days','count'].includes(f.kind);
  return `<label>${title}<input class="private-input" type="number" inputmode="${count?'numeric':'decimal'}" name="${name}" ${f.kind==='signed'?'':'min="0"'} ${count?'required step="1" max="'+(f.kind==='days'?365:20)+'"':'step="0.01"'} value="${esc(v??(count?'0':''))}"></label>`;
 }).join('');
 modal(g.title,`<form id="ws-tax-plan"><p>${esc(g.help)}</p><div class="tax-editor">${inputs||'<p>No eligible sources. Check the ledger and owner assignments.</p>'}
 <div class="form-grid"><label>Source<select name="source">${options(d.sources,r.source)}</select></label><label>Source as of<input required type="date" name="asof" value="${esc(r.asof||d.today)}" max="${d.today}"></label></div>
 <label>Evidence or assumption<textarea class="private-input" required name="note" rows="3" maxlength="460" placeholder="Record the source, period covered and anything outstanding">${esc(r.note||'')}</textarea></label>
 <label class="inline-check"><input type="checkbox" name="confirmed">I verified these values for 2026</label>
 <div role="status" data-tax-result></div></div><p class="tax-hidden-hint">Show amounts to continue.</p>${formFooter('Preview changes')}</form>`);
 const f=$('#ws-tax-plan'),btn=f.querySelector('[type=submit]'),out=f.querySelector('[data-tax-result]');
 let pending=null,version=0;
 const reset=()=>{version++;pending=null;btn.textContent='Preview changes';out.innerHTML='';};
 f.addEventListener('input',reset);
 f.addEventListener('change',reset);
 f.addEventListener('submit',async e=>{
  e.preventDefault();e.stopPropagation();
  if(amountsHidden)return formError(Error('Show amounts to edit.'));
  const v=version;
  btn.disabled=true;
  $('#form-error').classList.add('hidden');
  try{
   if(state.revision!==d.revision)throw Error('Records changed. Close and refresh before saving.');
   if(pending){
    await api(taxPath,'POST',pending);
    if(f.isConnected)closeModal();
    await refresh();announce('2026 assumptions saved.');return;
   }
   const values=Object.fromEntries(g.fields.map(field=>{
    const el=f.elements.namedItem(field.name);
    return [field.name,field.kind==='check'?el.checked:el.value];
   }));
   const record={values,source:f.elements.source.value,asof:f.elements.asof.value,note:f.elements.note.value,confirmed:f.elements.confirmed.checked};
   const payload={[key]:record};
   const data=await api(taxPath+'/preview','POST',payload);
   if(v!==version||!f.isConnected)return;
   if(data.revision!==d.revision)throw Error('Records changed. Refresh before saving.');
   out.innerHTML=`<div class="tax-alert"><strong>Preview · unsaved</strong>${data.estimate?taxLine('Estimated tax',data.estimate.total)+taxLine('Roth MAGI',data.estimate.magi):'<p>Projection needs more inputs.</p>'}${data.people.map(p=>taxLine(esc(p.name)+' · contributed',p.used,true)+(+p.potential?taxLine('Possible excess',p.potential,true):'')).join('')}${data.issues.map(i=>`<p>${esc(i)}</p>`).join('')}</div>`;
   btn.textContent='Save assumptions';pending=payload;
   out.scrollIntoView({block:'nearest'});
  }catch(err){reset();formError(err);}finally{btn.disabled=false;}
 });
}
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-tax-edit],[data-tax-jump],[data-tax-reload]');
 if(!b)return;
 if(b.hasAttribute('data-tax-edit'))editTax(b.dataset.taxEdit);
 else if(b.hasAttribute('data-tax-reload'))refresh().catch(formError);
 else {const section=$('#tax-assumptions');section?.focus({preventScroll:true});section?.scrollIntoView({block:'start'});}
});
