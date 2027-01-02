'use strict';
pageLabels.matching=['RECONCILE YOUR RECORDS','Transfers & duplicates','Keep both sides of a transfer. Count each real transaction once.'];
pageLabels.zakat=['HOUSEHOLD ASSESSMENTS','Zakat','Inventory, annual assessments and payments for the whole household.'];
pageLabels.planning=['LOOK AHEAD, KEEP THE HISTORY','Planning & history','Plans and historical estimates stay separate from bank activity.'];
Object.assign(extraViews,{matching:matchingView,zakat:zakatView,planning:planningView});
let historyBundle=null, historyPreview=null, planningPage=0;
const whoLabels={primary:'Primary',partner:'Partner',joint:'Joint — Household + Primary',household:'Household only',unassigned:'Unassigned'};
const planKinds={budget:'Monthly spending budget',planned_income:'Planned income',allocation:'Savings / investment allocation',earnings:'Earnings history',bonus:'Bonus history',contribution:'Contribution history',cash_flow:'Historical cash flow',modeled_balance:'Historical modeled balance',reference:'Reference value'};
const wsButton=(action,id,text,primary=false)=>`<button type="button" class="${primary?'primary':'secondary'}" data-action="ws-${action}" data-id="${esc(id)}">${esc(text)}</button>`;
const wsOptions=(map,value)=>Object.entries(map).map(([k,v])=>`<option value="${esc(k)}" ${k===value?'selected':''}>${esc(v)}</option>`).join('');
const wsField=(name,title,value='',type='text',extra='')=>`<label>${esc(title)}<input name="${name}" type="${type}" value="${esc(value)}" ${extra}></label>`;
const wsSelect=(name,title,choices,value)=>`<label>${esc(title)}<select name="${name}">${wsOptions(choices,value)}</select></label>`;
function wsTransaction(id){
 const t=state.transactions.find(t=>t.id===id);if(!t)return '<p>Entry no longer available</p>';
 const a=state.accounts.find(a=>a.id===t.account_id);
 const sources=t.sources||[...(t.import_id?[{kind:'file',import_id:t.import_id,row:t.source_row}]:[]),...(t.simplefin_id?[{kind:'bank'}]:[])];
 const provenance=sources.length?`<details><summary>${sources.length} linked source(s)</summary>${sources.map(s=>`<p>${esc(s.kind==='file'?((state.imports||[]).find(b=>b.id===s.import_id)?.filename||'Statement')+' · row '+(s.row??'unknown'):s.kind==='bank'?'Bank feed':'Manual entry')}${s.snapshot?`<br>${esc(s.snapshot.date)} · ${esc(s.snapshot.description)} · ${cash(s.snapshot.amount,a.currency)}`:''}</p>`).join('')}</details>`:'<small>Manual entry</small>';
 return `<div class="ws-entry"><strong>${cash(t.amount,a.currency)}</strong><span>${esc(t.description)}</span><small>${esc(t.date)} · ${esc(a.name)} · ${esc(label(t.kind))}</small>${t.note?`<small>${esc(t.note)}</small>`:''}${provenance}</div>`;
}
function wsPairVisible(p){return p.ids.every(id=>!accountHidden(state.transactions.find(t=>t.id===id)?.account_id))&&p.ids.some(id=>{const t=state.transactions.find(t=>t.id===id);return t&&transactionInScope(t);});}
function matchingView(){
 const w=state.workspace||{},trans=w.transfers||{candidates:[]},dupes=w.duplicates||{candidates:[]};
 const pairs=(state.transfer_pairs||[]).filter(p=>p.status==='paired'&&wsPairVisible(p));
 return `<section class="card"><div class="card-head"><h2>Approved household accounts</h2>${wsButton('automatic','',state.matching?.automatic_transfers?'Pause automatic pairing':'Enable automatic pairing',true)}</div><details class="account-approvals"><summary>Assign / review accounts · Automatic pairing ${state.matching?.automatic_transfers?'on':'off'}</summary><div class="card-body"><p>Automatic pairing requires a unique counterpart, opposite amounts, close posting dates and transfer evidence on both entries. Approve each account below. Joint accounts appear in Household and Primary.</p>${state.accounts.filter(reportAccount).map(a=>`<div class="row"><div><strong>${esc(a.name)}</strong><small>${esc(whoLabels[accountOwner(a)])} · ${a.transfer_eligible?'Approved for transfers':'Not approved for transfers'}</small></div>${wsButton('owner',a.id,'Assign / review')}</div>`).join('')}<p class="subtle">${w.unassigned||0} unassigned household account(s). Unassigned accounts appear only in Household. Counterpart details may appear from another owner when reviewing a cross-owner transfer.</p></div></details></section>
 <section class="card"><div class="card-head"><h2>Transfer suggestions</h2>${wsButton('manual-pair','','Pair entries manually')}</div><div class="card-body">${trans.truncated?'<p class="warning">Showing a bounded set of suggestions. Review these, then refresh for more.</p>':''}${trans.candidates.filter(wsPairVisible).map(p=>`<article class="ws-candidate">${p.ids.map(wsTransaction).join('')}<p>${esc(p.reason)} · ${p.days} day gap</p><div class="section-actions">${wsButton('pair',p.ids.join(','),'Review pair',true)}${wsButton('reject-pair',p.ids.join(','),'Not a transfer')}</div></article>`).join('')||'<p>No matching suggestions. Unmatched entries remain in Transactions and Investments. Fees and split payments need manual review.</p>'}</div></section>
 <section class="card"><div class="card-head"><h2>Paired transfers (${pairs.length})</h2></div><div class="card-body">${pairs.slice(-100).reverse().map(p=>`<article class="ws-candidate">${p.ids.map(wsTransaction).join('')}<p>${p.automatic?'Automatically paired':'Manually paired'}</p>${wsButton('unpair',p.id,'Unpair')}</article>`).join('')||'<p>No paired transfers yet.</p>'}${(state.transfer_pairs||[]).filter(p=>p.status==='needs_review'&&wsPairVisible(p)).map(p=>`<p class="warning">A previous pair needs review after an entry changed or was removed. ${p.ids.map(id=>esc(state.transactions.find(t=>t.id===id)?.description||'Removed entry')).join(' / ')}</p>`).join('')}</div></section>
 <section class="card"><div class="card-head"><h2>Possible duplicate ledger entries</h2>${wsButton("find-duplicate","","Find a matching transaction")}</div><div class="card-body"><p>Nothing here is removed automatically. Matching amounts alone do not establish a duplicate.</p>${dupes.truncated?'<p class="warning">More candidates exist. Resolve this set and refresh.</p>':''}${dupes.candidates.filter(wsPairVisible).map(p=>`<article class="ws-candidate">${p.ids.map(wsTransaction).join('')}<p>${esc(p.reason)}</p><div class="section-actions">${wsButton('merge',p.ids.join(','),'Review duplicate')}${wsButton('distinct',p.ids.join(','),'Keep both — distinct')}</div></article>`).join('')||'<p>No unresolved duplicate candidates.</p>'}</div></section>
 <details class="card"><summary>Recent duplicate resolutions</summary><div class="card-body">${(state.duplicate_archive||[]).filter(a=>a.status==='merged'&&reportAccount(state.accounts.find(x=>x.id===a.before.account_id))).slice(-30).reverse().map(a=>`<div class="row"><span>${esc(a.before.description)} · sources combined</span>${wsButton('undo-merge',a.id,'Undo merge')}</div>`).join('')||'<p>No merged duplicates.</p>'}</div></details>`;
}
function ownerModal(id){const a=state.accounts.find(a=>a.id===id);modal('Edit account',`<form id="ws-owner" data-id="${id}">${wsField('name','Account name',a.name,'text','required maxlength="200"')}${wsSelect('ownership','Reporting owner',whoLabels,accountOwner(a))}<label>Account type<select name="bank_type">${manualAccountTypes(a.bank_type)}</select></label><p class="help">Brokerage and IRA types keep activity in Investments. Changing the name or account type keeps balances, transaction history and the existing bank connection.</p><p>Household counts every account once. Joint accounts are also included fully in Primary, and excluded from Partner.</p><label class="inline-check"><input name="transfer_eligible" type="checkbox" ${a.transfer_eligible?'checked':''}>This is a household account eligible for transfer pairing</label>${formFooter('Save account')}</form>`);}
function pairModal(ids){modal('Confirm transfer pair',`<form id="ws-pair"><input type="hidden" name="ids" value="${esc(ids.join(','))}">${ids.map(wsTransaction).join('')}<p>Both entries remain. Their kinds become Transfer, excluded from income and spending. Existing classifications must be unresolved or transfer.</p>${formFooter('Pair these entries')}</form>`);}
function manualPairModal(){const rows=state.transactions.filter(t=>!accountHidden(t.account_id)&&t.status==='posted'&&['unresolved','transfer'].includes(t.kind)&&state.accounts.find(a=>a.id===t.account_id)?.transfer_eligible&&!t.source_changed&&!((state.transfer_pairs||[]).some(p=>p.status==='paired'&&p.ids.includes(t.id)))).sort((a,b)=>b.date.localeCompare(a.date)).slice(0,1000);const choices=Object.fromEntries(rows.map(t=>[t.id,`${t.date} · ${accountName(t.account_id)} · ${t.description} · ${t.amount<0?"Outflow":"Inflow"}`]));modal('Choose transfer entries',`<form id="ws-choose-pair"><p>Most recent 1,000 eligible unpaired entries across the household. Separate fees need their own record.</p>${wsSelect('left','Outflow',choices,'')}${wsSelect('right','Inflow',choices,'')}${formFooter('Review pair')}</form>`);}
function mergeModal(ids){const rows=ids.map(id=>state.transactions.find(t=>t.id===id));modal('Confirm duplicate resolution',`<form id="ws-merge"><input type="hidden" name="ids" value="${esc(ids.join(','))}">${ids.map(wsTransaction).join('')}${wsSelect('keep_id','Keep this entry as the main record',Object.fromEntries(rows.map(t=>[t.id,`${t.date} · ${t.description}`])),ids[0])}<p>Only proceed if these describe one real transaction. The other ledger entry moves into recoverable merge history; its sources remain linked. Recorded account balances do not change. Classified spending/income may change because the duplicate stops counting.</p><label class="inline-check"><input required type="checkbox">I compared the records and confirm they represent one transaction</label>${formFooter('Merge duplicate sources')}</form>`);}
function zakatView(){
 const z=state.workspace?.zakat||{items:[],assessments:[]};
 return `<p class="scope-banner">Household only · This section always includes household inventory, regardless of the personal dashboard view.</p><section class="card"><div class="card-head"><h2>Gold, silver & other items</h2>${wsButton('zakat-item','','Add item',true)}</div><div class="card-body"><p>Choose the inclusion percentage for each asset. Standalone gold and silver count toward net worth at full value. Items with unknown purity keep their manual values. Refresh drafts to use updated prices.</p><div class="account-grid">${z.items.filter(i=>!i.archived&&!accountHidden(i.account_id)).map(i=>`<article class="account-card"><h3>${esc(i.name)}</h3><p>${esc(label(i.kind))} · ${esc(i.owner)} · ${privateText(i.percent)}% included</p>${i.valuation==='weight'?metalItem(i):`<p>${i.account_id?'Linked to '+esc(accountName(i.account_id)):cash(i.value,i.currency)}</p>${i.purchase_cost?'<p>Purchase cost '+cash(i.purchase_cost)+'</p>':''}<small>Valuation dated ${esc(i.as_of)}</small>`}<div class="section-actions">${wsButton('zakat-item',i.id,'Edit')}${wsButton('archive-item',i.id,'Archive')}</div></article>`).join('')||'<p>Add metals or link existing financial accounts to begin.</p>'}</div></div></section>
 <section class="card"><div class="card-head"><h2>Annual assessments</h2>${wsButton('assessment','','New assessment',true)}</div><div class="card-body">${z.assessments.slice().reverse().map(a=>`<article class="ws-assessment"><div class="row"><div><h3>${esc(a.label)}</h3><small>${esc(a.date||String(a.year)+' (date not recorded)')} · ${esc(a.status)}</small></div>${wsButton('assessment-detail',a.id,'View assessment')}</div><div class="stats"><div class="stat"><span>Calculated Zakat</span><strong>${cash(a.due,a.currency)}</strong></div><div class="stat"><span>Paid</span><strong>${cash(a.paid,a.currency)}</strong></div><div class="stat"><span>${a.settled?'Outstanding':a.status==='historical'?'Recorded difference':Number(a.remaining)<0?'Overpayment':'Remaining'}</span><strong>${a.remaining===null?(a.payment_history==='unknown'?'Not recorded':'Incomplete'):cash(a.status==='historical'?Number(a.remaining):Math.abs(Number(a.remaining)),a.currency)}</strong></div></div>${a.settled?'<p class="scope-banner">Settled by your confirmation. Original payment records are preserved.</p>':''}${a.status==='historical'?'<p class="subtle">'+(a.payment_history==='unknown'?'Payment history is unknown; this is not a statement of unpaid Zakat.':'Historical payments are unverified. The difference uses only recorded payments; negative means recorded overpayment.')+'</p>':''}${a.payment_review?'<p class="warning">Payment links need review. Paid and remaining retain the recorded allocations until corrected.</p>':''}${a.issues?.length?`<p class="warning">Incomplete: ${a.issues.map(i=>esc((i.name?i.name+': ':'')+i.error)).join('; ')}</p>`:''}<div class="section-actions">${a.status==='historical'?wsButton('settlement',a.id,'Settlement status'):''}${a.status==='draft'?wsButton('assessment',a.id,'Refresh draft')+wsButton('finalize',a.id,'Finalize snapshot'):wsButton('payment',a.id,'Record payment',true)}</div></article>`).join('')||'<p>No assessments yet. Finalized assessments preserve their values and method.</p>'}</div></section>`;
}
function metalsPanel(){
 const p=state.metals;
 if(!p||state.demo)return '';
 const when=seconds=>new Date(seconds*1000).toLocaleString('en-US',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
 return `<section class="card" id="metal-settings"><div class="card-head"><h2>Gold &amp; silver prices</h2>
 <button type="button" class="secondary" id="metal-refresh">Update now</button></div>
 <div class="card-body">
 <div class="metal-quotes">${['gold','silver'].map(kind=>{
  const q=p.latest[kind];
  return `<div><span>${label(kind)} · pure gram</span><strong>${q?privateText('$'+q.usd_g):'No quote yet'}</strong>
  <small>${q?esc(q.date)+' UTC':'Gold API'}</small></div>`;
 }).join('')}</div>
 <div class="settings-row"><label class="inline-check"><input id="metal-enabled" type="checkbox" ${p.enabled?'checked':''}>Automatic updates</label>
 <select id="metal-hours" aria-label="Price update frequency">${wsOptions({6:'Every 6 hours',24:'Daily',168:'Weekly'},String(p.hours))}</select></div>
 <small>${p.last?'Last update '+when(p.last)+' · ':''}${p.enabled?(p.next>Date.now()/1000?'Next check '+when(p.next):'Checking within a minute'):'Paused'}</small>
 ${p.error?`<p class="warning">${esc(p.error)}</p>`:''}
 <p class="subtle">Gold API spot prices apply to items with a known purity and weight. Pausing keeps the last prices. Purchase costs stay separate.</p>
 </div></section>`;
}
async function updateMetalPrices(manual){
 const panel=$('#metal-settings');
 if(!panel)return;
 const values={enabled:$('#metal-enabled').checked,hours:Number($('#metal-hours').value)};
 panel.querySelectorAll('input,button,select').forEach(el=>el.disabled=true);
 try{
  if(manual)$('#metal-refresh').textContent='Checking…';
  const response=await api('/api/metals/'+(manual?'refresh':'settings'),'POST',manual?{}:values);
  await refresh();
  if(manual&&!response.result)announce('Price check failed. Previous valuations are unchanged.',true);
  else announce(manual?'Gold and silver prices checked.':'Price schedule saved.');
 }catch(error){render();announce(error.message,true);}
}
document.addEventListener('change',e=>{
 if(['metal-enabled','metal-hours'].includes(e.target.id))updateMetalPrices(false);
 if(['kind','valuation','account_id'].includes(e.target.name)&&e.target.form?.id==='ws-zakat-item'){
  const form=e.target.form;
  if(e.target.name==='kind'&&!form.dataset.id&&['gold','silver'].includes(e.target.value))form.elements.valuation.value='weight';
  itemFields(form);
 }
});
document.addEventListener('click',e=>{if(e.target.id==='metal-refresh')updateMetalPrices(true);});

function metalItem(i){
 const r=state.metals?.items?.[i.id];
 const purity=i.fineness?privateText(i.fineness)+' fine':i.purity?privateText(i.purity)+'K':'Purity unknown';
 return `<p>${privateText(i.quantity)} ${i.unit==='tola10'?'tola (10 g each)':'g'} · ${purity}</p>
 <div class="metal-line"><span>Market value</span><strong>${cash(r?.value)}</strong></div>
 <div class="metal-line"><span>Purchase cost</span><span>${cash(i.purchase_cost)}</span></div>
 <small>${r?.spot?'Gold API spot':r?.issue?'No price available':!r?'Starts':'Manual value'} · ${esc(r?.as_of||i.as_of)}${r?.stale?' · Older valuation':''}</small>`;
}
function itemFields(f){
 const el=f.elements,metal=['gold','silver'].includes(el.kind.value),standalone=!el.account_id.value;
 if(!metal)el.valuation.value='value';
 const weight=standalone&&metal&&el.valuation.value==='weight';
 for(const [key,visible] of Object.entries({valuation:standalone&&metal,value:standalone&&!weight,purchase_cost:standalone&&metal,
  quantity:weight,unit:weight,price_per_gram:weight,purity:weight&&el.kind.value==='gold',fineness:weight})){
  el[key].disabled=!visible;
  el[key].closest('label').hidden=!visible;
 }
 el.quantity.required=weight;
 f.querySelector('.help').textContent=weight?'Enter fineness in parts per thousand, such as 999.9 for gold or 925 for silver. Fineness takes priority over gold karats. Without purity or a dated quote, Maal uses your manual price as entered.':'Linked accounts use their recorded balances. Purchase cost is for reference only.';
}
function itemModal(id){
 const i=state.workspace.zakat.items.find(i=>i.id===id)||{};
 const numeric='step="any" min="0" class="private-input"';
 modal(id?'Edit Zakat item':'Add Zakat item',`<form id="ws-zakat-item" data-id="${id||''}"><div class="form-grid">
 ${wsField('name','Item name',i.name,'text','required maxlength="200"')}
 ${wsSelect('kind','Asset type',Object.fromEntries(['gold','silver','cash','brokerage','retirement','crypto','other'].map(k=>[k,label(k)])),i.kind||'gold')}
 ${wsField('owner','Owner / custodian',i.owner||'Household','text','required maxlength="200"')}
 ${wsField('as_of','Item or manual valuation date',i.as_of||localDate(),'date','required')}
 ${wsSelect('account_id','Link an existing asset account',{'':'Standalone item',...Object.fromEntries(state.accounts.filter(a=>reportAccount(a)&&a.type==='asset').map(a=>[a.id,a.name]))},i.account_id||'')}
 ${wsSelect('valuation','Valuation method',{weight:'Weight & spot price',value:'Manual market value'},i.valuation||'weight')}
 ${wsField('value','Market value ($)',i.value||'0','number','step="0.01" min="0" class="private-input"')}
 ${wsField('quantity','Weight',i.quantity||'','number',numeric)}
 ${wsSelect('unit','Weight unit',{gram:'Grams',tola10:'Tola (10 grams)'},i.unit||'gram')}
 ${wsField('purity','Gold karats',i.purity||'','number',numeric+' max="24"')}
 ${wsField('fineness','Fineness (‰)',i.fineness||'','number',numeric+' max="1000"')}
 ${wsField('price_per_gram','Manual fallback ($ per gram)',i.price_per_gram||'','number',numeric)}
 ${wsField('purchase_cost','Original purchase cost ($ total)',i.purchase_cost||'','number','step="0.01" min="0" class="private-input"')}
 ${wsField('percent','Zakat inclusion %',i.percent||'100','number','step="any" min="0" max="100" required')}
 ${wsField('note','Valuation source / notes',i.note||'','text','maxlength="1000"')}</div>
 <p class="help"></p>${formFooter('Save item')}</form>`);
 itemFields($('#ws-zakat-item'));
}
function assessmentModal(id){const a=state.workspace.zakat.assessments.find(a=>a.id===id)||{};modal(id?'Refresh assessment draft':'New household assessment',`<form id="ws-assessment" data-id="${id||''}"><div class="form-grid">${wsField('label','Assessment label',a.label||'','text','required maxlength="200" placeholder="1448 / 2027"')}${wsField('date','Assessment date',a.date||localDate(),'date','required')}${wsField('rate','Assessment rate %',a.rate||'2.5','number','step="any" min="0" max="100" required')}${wsField('deduction','Debt / liability deduction',a.deduction||'0','number','step="0.01" min="0" class="private-input" required')}${wsField('deduction_note','Deduction basis / notes',a.deduction_note||'','text','maxlength="1000"')}</div><p>Save a draft to inspect the household calculation. Refresh replaces a draft with current eligible observations. Finalization freezes the assessment. There is no payment target or conservative buffer.</p>${formFooter('Calculate draft')}</form>`);}
function assessmentDetail(id){const a=state.workspace.zakat.assessments.find(a=>a.id===id);modal(a.label,`<p>${esc(a.date||String(a.year)+' (date not recorded)')} · Household · ${esc(a.status)}</p><p>Eligible value ${cash(a.eligible,a.currency)} − deductions ${cash(a.deduction,a.currency)} = base ${cash(a.base,a.currency)}. Rate ${privateText(a.rate)}%.</p>${a.lines.filter(l=>!accountHidden(l.item?.account_id)).map(l=>`<div class="row"><div><strong>${esc(l.item.name)}</strong><small>${esc(l.as_of||'Valuation date not recorded')}${l.spot?' · Gold API spot':''}${l.stale?' · older than 31 days':''}</small></div><div>${cash(l.market_value,a.currency)} × ${privateText(l.item.percent)}% = ${cash(l.eligible,a.currency)}</div></div>`).join('')}<p>${esc(a.deduction_note||'')}</p>${a.settled?`<p class="scope-banner">Settled by owner confirmation on ${esc(a.settlement.confirmed_on)}. ${esc(a.settlement.note)}</p>`:''}<p>Difference from recorded payments: ${cash(a.recorded_difference,a.currency)}. Historical payment records can be incomplete even when the year is settled.</p><h3>Payments</h3>${a.payments.map(p=>`<div class="row"><span>${esc(p.date||String(p.year)+' (payment date not recorded)')} · ${esc(p.recipient)} · ${cash(p.amount,p.currency)}${p.transaction_id?' · linked bank entry':''}${p.review_issue?`<small class="warning">${esc(p.review_issue)}</small>`:''}</span>${wsButton('void-payment',p.id,'Void')}</div>`).join('')||'<p>No payments recorded.</p>'}${a.provenance?'<p class="subtle">Historical workbook snapshot; original method and source references retained.</p>':''}`);}
function paymentModal(id){const a=state.workspace.zakat.assessments.find(a=>a.id===id);const txs=state.transactions.filter(t=>!accountHidden(t.account_id)&&t.kind==='expense'&&t.status==='posted'&&state.accounts.find(x=>x.id===t.account_id)?.currency===a.currency).sort((a,b)=>b.date.localeCompare(a.date)).slice(0,500);modal('Record household Zakat payment',`<form id="ws-payment" data-id="${id}"><p>${esc(a.label)}. Recording a payment allocates it to this assessment; it does not create another bank expense.</p>${wsField('date','Payment date',localDate(),'date','required')}${wsField('amount','Amount',Math.max(0,Number(a.remaining)).toFixed(2),'number','step="0.01" min="0.01" required class="private-input"')}${wsField('recipient','Recipient', '', 'text','required maxlength="200"')}${wsSelect('transaction_id','Optional existing bank expense',{'':'Unlinked historical / external payment',...Object.fromEntries(txs.map(t=>[t.id,`${t.date} · ${t.description} · ${t.amount<0?"Outflow":"Inflow"}`]))},'')}${formFooter('Record payment')}</form>`);}
function planningView(){const p=totals.planning||{rows:[],comparisons:[]};planningPage=Math.min(planningPage,Math.max(0,Math.ceil(p.rows.length/100)-1));return `<p class="scope-banner">${esc(whoLabels[reportScope]||'Household')} planning · Historical estimates and forecasts never contribute to bank income, spending or net worth.</p>${p.simple_months?.length?simplePlanSummary(p):`${currentPlanView(p)}<section class="card"><div class="card-head"><h2>Budget versus actual</h2>${wsButton('plan','','Add plan / history',true)}</div><div class="card-body"><p>${esc(p.budget_period||'Whole monthly budgets; actuals use selected dates')}. Missing budgets are shown as not recorded.</p>${p.missing_conversions?.length?'<p class="warning">Some amounts are unavailable. Comparisons are incomplete.</p>':''}<div class="table-wrap"><table><thead><tr><th>Category</th><th>Budget</th><th>Actual spending</th><th>Budget remaining</th></tr></thead><tbody>${p.comparisons.map(r=>`<tr><td>${esc(r.category)}</td><td>${cash(r.budget,totals.currency)}</td><td>${cash(r.actual,totals.currency)}</td><td>${cash(r.remaining,totals.currency)}</td></tr>`).join('')}</tbody></table></div></div></section>`}<section class="card"><div class="card-head"><h2>Plans & historical records</h2>${wsButton('history','','Preview workbook history')}</div><div class="card-body"><p>Contributions are recorded separately from account values. Modeled balances are planning history, not net worth. Imported history retains its source references.</p>${p.rows.slice().sort((a,b)=>b.date.localeCompare(a.date)).slice(planningPage*100,(planningPage+1)*100).map(r=>`<div class="row"><div><strong>${esc(r.label)}</strong><small>${esc(r.date_precision==='year'?r.date.slice(0,4):r.date_precision==='month'?r.date.slice(0,7):r.date)} · ${esc(planKinds[r.kind])} · ${esc(r.basis)} · ${esc(whoLabels[r.ownership])}</small>${r.provenance?`<small>${esc(r.provenance.sheet)}!${esc(r.provenance.cell)}</small>`:''}</div><div>${r.percent_of_surplus!==undefined?privateText(r.percent_of_surplus)+'% of surplus':cash(r.amount,r.currency)} ${wsButton('plan',r.id,'Edit')}</div></div>`).join('')||'<p>No planning records yet.</p>'}${p.rows.length>100?`<div class="section-actions">${planningPage?wsButton('plan-prev','','Previous records'):''}<span>Page ${planningPage+1} of ${Math.ceil(p.rows.length/100)}</span>${(planningPage+1)*100<p.rows.length?wsButton('plan-next','','Next records'):''}</div>`:''}</div></section>`;}
function planCategoryKind(kind){return kind==='budget'?'expense':['planned_income','earnings','bonus'].includes(kind)?'income':['allocation','contribution'].includes(kind)?'investment':'keep';}
function planModal(id){const r=(state.planning_records||[]).find(r=>r.id===id)||{};modal('Planning or historical record',`<form id="ws-plan" data-id="${id||''}"><div class="form-grid">${wsField('label','Label',r.label||'','text','required maxlength="200"')}${wsSelect('kind','Record type',planKinds,r.kind||'budget')}${wsField('date','Date / budget month',r.date||localDate().slice(0,7)+'-01','date','required')}${wsSelect('ownership','Reporting owner',whoLabels,r.ownership||reportScope)}${wsField('amount','Amount',r.amount||'','number',`step="0.01" ${r.percent_of_surplus===undefined?'required':''} class="private-input"`)}${wsSelect('basis','Evidence',{estimate:'Historical estimate',forecast:'Plan / forecast',verified:'Verified historical summary'},r.basis||'forecast')}${categoryFields(r.category||'Uncategorized',planCategoryKind(r.kind||'budget'))}${wsField('percent_of_surplus','Surplus share % (allocation only; blank for fixed amount)',r.percent_of_surplus??'','number','min="0" max="100" step="any"')}${wsField('until','Last recurring month (optional)',r.until||'','date')}${wsField('note','Notes',r.note||'','text','maxlength="1000"')}</div><label class="inline-check"><input name="recurring" type="checkbox" ${r.recurring?'checked':''}>Repeat monthly from this date until the optional end month</label><p class="help">Budget comparisons use the exact selected category. Group headings organize categories and are not assignable budgets.</p><p>Surplus shares use positive planned income minus spending and fixed allocations. Percentage allocations ignore the fixed amount field.</p><p>Even verified historical summaries stay outside the transaction ledger, avoiding overlap with bank imports. Monthly budgets cover the full month.</p>${formFooter('Save record')}${id?wsButton('delete-plan',id,'Delete record'):''}</form>`);}
function updatePlanAmount(form){if(form?.id==='ws-plan')form.elements.amount.required=!(form.elements.kind.value==='allocation'&&form.elements.percent_of_surplus.value!=='');}
document.addEventListener('input',e=>{if(e.target.name==='percent_of_surplus')updatePlanAmount(e.target.form);});
$('#owner-scope')?.addEventListener('change',async e=>{reportScope=e.target.value;planningPage=0;selected.clear();accountFilter='';pageNumber=0;try{await refresh();}catch(error){announce(error.message,true);}});
document.addEventListener('change',e=>{
 if(e.target.name==='kind'&&e.target.closest('#ws-plan')){updatePlanAmount(e.target.form);const f=e.target.form,kind=planCategoryKind(e.target.value),value=f.elements.category.value;f.querySelector('.category-picker').outerHTML=categoryFields(value,kind);}
 if(e.target.name==='kind'&&e.target.closest('#ws-zakat-item')&&!e.target.closest('form').dataset.id){e.target.form.elements.percent.value='100';}});
document.addEventListener('click',async e=>{
 const b=e.target.closest('[data-action^="ws-"]');if(!b)return;const action=b.dataset.action.slice(3),id=b.dataset.id;
 try{
  if(action==='plan-next'||action==='plan-prev'){planningPage=Math.max(0,planningPage+(action==='plan-next'?1:-1));return render();}
  if(action==='history')return modal('Preview historical migration',`<form id="ws-history"><p>Choose the private history bundle prepared from your reviewed spreadsheet. The preview lists records and assessments before anything is saved. Historical summaries do not become bank transactions.</p><label>History bundle<input name="bundle" type="file" accept=".json" required></label>${formFooter('Preview migration')}</form>`);
  if(action==='owner')return ownerModal(id);
  if(action==='pair')return pairModal(id.split(','));
  if(action==='manual-pair')return manualPairModal();
  if(action==='find-duplicate')return manualDuplicateModal();
  if(action==='merge')return mergeModal(id.split(','));
  if(action==='zakat-item')return itemModal(id);
  if(action==='assessment')return assessmentModal(id);
  if(action==='settlement'){const a=state.workspace.zakat.assessments.find(a=>a.id===id);return modal('Historical settlement',`<form id="ws-settlement" data-id="${id}"><p>${esc(a.label)}. This records your confirmation; it does not invent payments or change the original assessment.</p><label class="inline-check"><input name="settled" type="checkbox" ${a.settled?'checked':''}>This historical assessment is settled</label>${wsField('confirmed_on','Confirmation date',localDate(),'date','required')}${wsField('note','Note',a.settlement?.note||'','text','maxlength="1000"')}${formFooter('Save status')}</form>`);}
  if(action==='assessment-detail')return assessmentDetail(id);
  if(action==='payment')return paymentModal(id);
  if(action==='plan')return planModal(id);
  if(action==='automatic')return modal('Automatic transfer pairing',`<form id="ws-automatic"><p>${state.matching?.automatic_transfers?'Pause new automatic pairing. Existing links remain.':`Enable matching for explicitly approved accounts. ${state.workspace.transfers.candidates.filter(c=>c.automatic).length} clear candidate(s) in the current review set will be paired. Ambiguous entries stay for review.`}</p>${formFooter(state.matching?.automatic_transfers?'Pause automation':'Enable automation')}</form>`);
  const operations={'reject-pair':['/api/transfers/reject',{ids:id.split(',')}],distinct:['/api/duplicates/distinct',{ids:id.split(',')}],unpair:[`/api/transfers/${id}/unpair`,{}],'undo-merge':[`/api/duplicates/${id}/undo`,{}],'archive-item':[`/api/zakat/items/${id}/archive`,{}],finalize:[`/api/zakat/assessments/${id}/finalize`,{}],'void-payment':[`/api/zakat/payments/${id}/void`,{}],'delete-plan':[`/api/planning/${id}/delete`,{}]};
  if(operations[action]){b.disabled=true;await api(operations[action][0],'POST',operations[action][1]);if($('#modal').open)closeModal();await refresh();announce('Saved.');}
 }catch(error){formError(error);}finally{b.disabled=false;}
});
document.addEventListener('submit',async e=>{
 const f=e.target;if(!f.id.startsWith('ws-'))return;e.preventDefault();const v=Object.fromEntries(new FormData(f)),id=f.dataset.id;const button=f.querySelector('[type="submit"]');
 if(amountsHidden&&f.querySelector('.private-input'))return formError(new Error('Show amounts before saving this form.'));
 try{
  if(f.id==='ws-history'){const file=f.elements.bundle.files[0];if(!file||file.size>2*1024*1024)throw new Error('Choose a history bundle no larger than 2 MiB.');historyBundle=JSON.parse(await file.text());historyPreview=await api('/api/history/preview','POST',{bundle:historyBundle});return modal('Review historical migration',`<form id="ws-history-commit"><p>${historyPreview.counts.records} planning/history records, ${historyPreview.counts.assessments} household assessments, ${historyPreview.counts.items} inventory items.</p><p>${esc(historyPreview.note)}</p><ul>${historyPreview.warnings.map(w=>`<li>${esc(w)}</li>`).join('')}</ul>${historyPreview.assessments.map(a=>`<p>${esc(a.label)} · ${esc(a.date||'Exact date not recorded')} · ${cash(a.due,a.currency)} calculated${a.settled?' · Settled by owner confirmation':''} · ${a.payment_history==='unknown'?'Payments not recorded':cash(a.paid,a.currency)+' recorded paid (unverified)'}</p>`).join('')}<label class="inline-check"><input type="checkbox" required>I reviewed this migration and want to save these historical records</label>${formFooter('Import reviewed history')}</form>`);}
  if(f.id==='ws-choose-pair')return pairModal([v.left,v.right]);
  button.disabled=true;
  if(f.id==='ws-history-commit'){await api('/api/history/import','POST',{bundle:historyBundle,confirmed_digest:historyPreview.digest});historyBundle=null;historyPreview=null;}
  if(f.id==='ws-owner')await api(`/api/accounts/${id}/ownership`,'PATCH',{...v,transfer_eligible:v.transfer_eligible==='on'});
  if(f.id==='ws-pair')await api('/api/transfers/pair','POST',{ids:v.ids.split(',')});
  if(f.id==='ws-merge'){const ids=v.ids.split(',');await api('/api/duplicates/merge','POST',{keep_id:v.keep_id,remove_id:ids.find(i=>i!==v.keep_id)});}
  if(f.id==='ws-automatic')await api('/api/transfers/settings','POST',{automatic_transfers:!state.matching?.automatic_transfers});
  if(f.id==='ws-zakat-item')await api('/api/zakat/items'+(id?'/'+id:''),id?'PATCH':'POST',v);
  if(f.id==='ws-assessment')await api('/api/zakat/assessments'+(id?'/'+id:''),id?'PATCH':'POST',v);
  if(f.id==='ws-payment')await api('/api/zakat/payments','POST',{...v,assessment_id:id});
  if(f.id==='ws-plan')await api('/api/planning'+(id?'/'+id:''),id?'PATCH':'POST',{...v,recurring:v.recurring==='on'});
  if(f.id==='ws-settlement')await api(`/api/zakat/assessments/${id}/settlement`,'POST',{...v,settled:v.settled==='on'});
  closeModal();await refresh();announce('Saved.');
 }catch(error){formError(error);}finally{button.disabled=false;}
});

function currentPlanView(p){
 const rows=p.plan_rows||[],plan=p.plan||{};if(!rows.length)return '';
 return `<section class="card current-plan"><div class="card-head"><h2>Editable monthly plan</h2></div><div class="card-body"><p>Amounts below cover the selected whole months. Recurring estimated Work income appears on its payday in Overview and Reports. Fixed payroll deductions and contributions are kept separate from spending.</p>${plan.issues?.length?'<p class="warning">Check plan values and make sure surplus shares total at most 100%.</p>':''}<div class="stats"><div class="stat"><span>Planned income</span><strong>${cash(plan.income,totals.currency)}</strong></div><div class="stat"><span>Spending plan</span><strong>${cash(plan.spending,totals.currency)}</strong></div><div class="stat"><span>Fixed deductions / allocations</span><strong>${cash(plan.fixed_allocations,totals.currency)}</strong></div><div class="stat"><span>Surplus before percentage allocation</span><strong>${cash(plan.surplus,totals.currency)}</strong></div></div>${rows.map(r=>`<div class="row"><div><strong>${esc(r.label)}</strong><small>${esc(planKinds[r.kind])} · ${esc(whoLabels[r.ownership])} · ${r.recurring?(r.kind==='planned_income'&&r.date_precision==='day'?'Monthly on day '+r.date.slice(8,10)+' from '+r.date.slice(0,7):'Repeats monthly'):'Single month'}${r.until?' through '+esc(r.until.slice(0,7)):''}</small></div><div>${r.percent_of_surplus!==undefined?privateText(r.percent_of_surplus)+'% · '+cash(plan.distributions?.[r.id],totals.currency):cash(r.amount,r.currency)} ${wsButton('plan',r.id,'Edit')}</div></div>`).join('')}</div></section>`;
}

function manualDuplicateModal(){
 modal('Find a matching transaction',`<p>Search by description, date or account, then choose a transaction. This deliberate search checks the same account and signed amount within seven days, including different descriptions. Nothing changes until you review and confirm a merge.</p><label>Search transactions<input id="duplicate-search" type="search" placeholder="Description, date or account"></label><label>Transaction<select id="duplicate-source"></select></label><div id="duplicate-results" aria-live="polite"></div>`);
 updateDuplicateSources();
}
function updateDuplicateSources(){
 const query=$('#duplicate-search').value.trim().toLocaleLowerCase();
 const rows=state.transactions.filter(t=>transactionInScope(t)&&`${t.date} ${t.description} ${accountName(t.account_id)}`.toLocaleLowerCase().includes(query)).sort((a,b)=>b.date.localeCompare(a.date));
 $('#duplicate-source').innerHTML='<option value="">Choose a transaction'+(rows.length>200?' (first 200; narrow your search)':'')+'</option>'+rows.slice(0,200).map(t=>`<option value="${esc(t.id)}">${esc(t.date)} · ${esc(accountName(t.account_id))} · ${esc(t.description)}</option>`).join('');
 $('#duplicate-results').innerHTML=rows.length?'':'<p>No transactions match this search.</p>';
}
function manualDuplicateMatches(source,rows){return rows.filter(t=>t.id!==source.id&&t.account_id===source.account_id&&Number(t.amount)===Number(source.amount)&&Math.abs(Date.parse(t.date)-Date.parse(source.date))<=7*86400000);}
document.addEventListener('input',e=>{if(e.target.id==='duplicate-search')updateDuplicateSources();});
document.addEventListener('change',e=>{
 if(e.target.id!=='duplicate-source')return;
 const source=state.transactions.find(t=>t.id===e.target.value);
 if(!source){$('#duplicate-results').innerHTML='';return;}
 const matches=manualDuplicateMatches(source,state.transactions);
 $('#duplicate-results').innerHTML=wsTransaction(source.id)+(matches.map(t=>`<article class="ws-candidate">${wsTransaction(t.id)}${wsButton('merge',[source.id,t.id].join(','),'Review match')}</article>`).join('')||'<p>No same-account, same-amount matches within seven days.</p>');
});
