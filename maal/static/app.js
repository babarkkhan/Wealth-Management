'use strict';
const $ = s => document.querySelector(s);
const esc = x => String(x ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const iconPaths={
 care:'M9 6a3 3 0 1 1-6 0 3 3 0 0 1 6 0M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0M8 8l13 13M8 16 21 3',
 membership:'M3 5h18v14H3zM10 11a2 2 0 1 1-4 0 2 2 0 0 1 4 0M5 16c0-3 6-3 6 0m3-6h4m-4 4h3',
 device:'M4 4h16v13H4zM2 20h20',
 overview:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 transactions:'M4 7h16m-4-4 4 4-4 4M20 17H4m4-4-4 4 4 4',
 investments:'M3 17 9 11l4 4 8-12m-6 0h6v6',accounts:'M3 9h18M5 9v11m7-11v11m7-11v11M3 21h18M2 6l10-4 10 4',
 imports:'M12 16V3m-5 5 5-5 5 5M4 14v7h16v-7',banks:'M20 8a8 8 0 0 0-14-2L3 9m0-6v6h6m-5 7a8 8 0 0 0 14 2l3-3m0 6v-6h-6',
 guide:'M9 8a3 3 0 1 1 5 2c-2 1-2 2-2 3m0 4h.01 M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20',
 settings:'M4 6h16M4 12h16M4 18h16M8 3v6m8 0v6m-6 0v6',
 home:'M3 10 12 3l9 7M5 9v12h14V9M9 21v-7h6v7',food:'M4 3v6a3 3 0 0 0 6 0V3M7 3v18m13 0V3c-4 2-5 8 0 9',
 travel:'M3 12 21 3l-6 18-4-8-8-1zM11 13l10-10',health:'M9 3h6v6h6v6h-6v6H9v-6H3V9h6z',
 education:'m2 9 10-5 10 5-10 5-10-5zm4 2v6c4 3 8 3 12 0v-6m4-2v8',family:'M9 21v-5H3v-4c0-4 8-4 8 0m5 9v-5h5v-4c0-4-5-5-7-2M7 3a3 3 0 1 0 0 6 3 3 0 0 0 0-6m10 0a3 3 0 1 0 0 6 3 3 0 0 0 0-6',
 shopping:'M4 7h16l1 14H3L4 7zm4 0V5a4 4 0 0 1 8 0v2',insurance:'m12 2 9 4v6c0 5-9 10-9 10S3 17 3 12V6l9-4zm-4 10 3 3 5-6',
 income:'M12 3v13m-5-5 5 5 5-5M4 18v3h16v-3',movement:'M4 7h16m-4-4 4 4-4 4M20 17H4m4-4-4 4 4 4',
 coffee:'M4 8h12v8a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4V8zm12 1h2a3 3 0 0 1 0 6h-2M7 2v3m5-3v3M2 22h18',atm:'M3 3h18v14h-5M8 17H3V3m4 5h10M9 11h6v11H9z',
 care:'M5 3a3 3 0 1 0 0 6 3 3 0 0 0 0-6m0 12a3 3 0 1 0 0 6 3 3 0 0 0 0-6M8 7l12 13M8 17 20 4',
 car:'M3 11h18v8H3zM5 11l2-7h10l2 7M6 19v2m12-2v2M6 15h1m10 0h1',hotel:'M3 21V3h18v18M8 7h1m6 0h1M8 11h1m6 0h1M9 21v-6h6v6',gift:'M3 8h18v5H3zM5 13v8h14v-8M12 8v13m0-13C3 8 5-1 12 8c7-9 9 0 0 0',
 fees:'M5 2h14v20l-3-2-4 2-4-2-3 2V2zm4 5h6m-6 5h6m-6 5h3',bolt:'m13 2-9 12h7l-1 8 10-13h-7l1-7',phone:'M7 2h10v20H7zM11 18h2',
 fitness:'M2 9v6m3-9v12M5 12h14m0-6v12m3-9v6',leisure:'M8 3h8l5 5v8l-5 5H8l-5-5V8l5-5zm2 5 6 4-6 4V8z'
};
function icon(name){return `<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="${iconPaths[({giving:'family',financial:'insurance'})[name]||name]||iconPaths.guide}"/></svg>`;}
function categoryIcon(c){const names={'Coffee & cafes':'coffee','ATM/Cash':'atm','Healthcare':'health','Personal care':'care','Memberships':'membership','Personal software & services':'device','Transportation':'car','Accommodation':'hotel','Gifts/Charity':'gift','Taxes':'fees','Bank fees':'fees','Utilities & communications':'bolt','Fitness':'fitness','Entertainment':'leisure','Software & services':'settings','Work income':'income','Other income':'income','Groceries':'shopping','Household purchases':'home','Personal shopping':'shopping','Housing':'home','Education':'education','Family support':'family','Shared expense repayments':'family','Expense reimbursements':'refund','Investments':'investments','Transfers':'movement'};return icon(names[c.id]||c.group?.id||c.id);}
iconPaths.refund='M4 8h10a6 6 0 0 1 0 12h-3M4 8l5-5M4 8l5 5';iconPaths.other=iconPaths.fees;iconPaths.business='M3 7h18v14H3V7zm5 0V3h8v4M3 12l9 3 9-3m-9 1v4';

const privacyMask='••••';
let amountsHidden=false;
try{amountsHidden=localStorage.getItem('maal.hideAmounts')==='true';}catch{}
function privateMarkup(html){return `<span class="private-number"><span class="private-value">${html}</span><span class="private-mask" aria-label="Amount hidden">${privacyMask}</span></span>`;}
function privateText(value){return privateMarkup(esc(value));}
function updateAmountPrivacy(){
 document.documentElement.classList.toggle('amounts-hidden',amountsHidden);
 document.querySelectorAll('[data-action="toggle-amounts"]').forEach(button=>{
  button.textContent=amountsHidden?'Show amounts':'Hide amounts';
  button.setAttribute('aria-pressed',String(amountsHidden));
  button.setAttribute('aria-label',amountsHidden?'Show financial amounts':'Hide financial amounts');
 });
}
function toggleAmountPrivacy(){amountsHidden=!amountsHidden;try{localStorage.setItem('maal.hideAmounts',String(amountsHidden));}catch{}updateAmountPrivacy();}
const cashFormats=new Map();
function cash(n,c='USD'){
 if(n==null)return 'Not recorded';
 if(!cashFormats.has(c))cashFormats.set(c,new Intl.NumberFormat('en-US',{style:'currency',currency:c,maximumFractionDigits:2}));
 return privateText(cashFormats.get(c).format(Number(n)));
}
const label = s => s==='unresolved'?'Needs review':s.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase());
const localDate = () => { const d=new Date(); return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`; };
const extraViews={};
let reportScope='household';
function accountOwner(a){return a?.ownership||({primary:'primary',partner:'partner',joint:'joint',household:'household'}[String(a?.owner||'').trim().toLowerCase()]||'unassigned');}
function inScope(a){return reportScope==='household'||accountOwner(a)===reportScope||(reportScope==='primary'&&accountOwner(a)==='joint');}
function transactionInScope(t){return reportAccount(state.accounts.find(a=>a.id===t.account_id));}
let state, totals, page='overview', pageNumber=0, search='', reviewOnly=false, showHiddenAccounts=false, accountFilter='', categoryFilter='', selected=new Set();
const pageLabels={overview:['THE BIG PICTURE','Overview','A clear view of what you have, and where it goes.'],transactions:['YOUR MONEY IN MOTION','Transactions','Review spending, separate transfers, and keep the record clear.'],investments:['YOUR INVESTMENT ACCOUNTS','Investments','Brokerage and IRA balances and activity, separate from everyday transactions.'],accounts:['WHAT YOU OWN & OWE','Accounts & assets','Dated balances across your banks, investments, assets and debts.'],imports:['BUILD YOUR HISTORY','Import history','Track uploaded statements, duplicate checks, and recorded history.'],settings:['YOUR WORKSPACE','Settings & backups','Manage your preferences, exports and backups.']};
function announce(message,error=false){$('#notice').textContent=message;$('#notice').className='notice'+(error?' error':'');}
async function api(path,method='GET',body){
 const options={method,headers:{}};
 if(body!==undefined){options.headers={'Content-Type':'application/json','X-CSRF-Token':state?.csrf||'','If-Match':String(state?.revision??0)};options.body=JSON.stringify(body);}
 if(method==='GET'&&(path.startsWith('/api/state')||path.startsWith('/api/summary?')))options.headers['X-Maal-View']='1';
 let response=await fetch(path,options);
 if(response.status===401){lockWorkspace();throw new Error("Sign in again.");}
 // Only retry sign-out after an idle tab loses its app session.
 if(path==='/api/logout'&&response.status===403){
  const auth=await api('/api/state?since='+encodeURIComponent(state.version));
  options.headers['X-CSRF-Token']=auth.csrf;
  response=await fetch(path,options);
 }
 const result=await response.json();
 if(!response.ok) throw new Error(result.error||'Request failed.');
 if(path.startsWith('/api/state'))appRelease=response.headers?.get?.('X-Maal-Release')||appRelease;
 const csrf=response.headers?.get?.('X-CSRF-Token');
 if(csrf)result.csrf=csrf;
 return result;
}
function isInvestmentAccount(a){return ['ira','brokerage'].includes(a?.bank_type);}
function investmentTransaction(t){return t.kind==='investment'||isInvestmentAccount(state.accounts.find(a=>a.id===t.account_id));}
function setPage(next){if(!state){announce('Your workspace is still loading. Please try again shortly.');return;}if(page!==next){settingsTab='preferences';clearTimeout(searchTimer);announce('');page=next;pageNumber=0;selected.clear();search='';accountFilter='';reviewOnly=false;}document.querySelector('.sidebar')?.classList.remove('expanded');$('#nav-toggle')?.setAttribute('aria-expanded','false');render();}
function inPeriod(t){return t.date>=$('#start').value&&t.date<=$('#end').value;}
function reviewCounts(periodOnly=false){const rows=state.transactions.filter(t=>transactionInScope(t)&&(!periodOnly||inPeriod(t))&&needsReview(t));return {everyday:rows.filter(t=>!investmentTransaction(t)).length,investments:rows.filter(investmentTransaction).length};}
function historyRange(data=state){const dates=[...(data?.transactions||[]).map(t=>t.date),...(data?.balances||[]).map(b=>b.date),...(data?.planning_records||[]).filter(r=>r.kind==="planned_income"&&r.recurring&&r.basis==="estimate"&&r.date<=localDate()).map(r=>r.date),localDate()].sort();return {start:dates[0],end:dates[dates.length-1]};}
function setPeriod(period){
 const now=localDate(),year=Number(now.slice(0,4)),month=Number(now.slice(5,7));let start=now.slice(0,7)+'-01',end=now;
 if(period==='last-30-days'){const d=new Date(year,month-1,Number(now.slice(8,10)));d.setDate(d.getDate()-29);start=`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;}
 if(period==='last-3-months'){const d=new Date(year,month-4,1),day=Math.min(Number(now.slice(8,10)),new Date(d.getFullYear(),d.getMonth()+1,0).getDate());start=`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(day).padStart(2,'0')}`;}
 if(period==='year')start=year+'-01-01';
 if(period==='last-year'){start=(year-1)+'-01-01';end=(year-1)+'-12-31';}
 if(period==='last-month'){const d=new Date(year,month-1,0);end=`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;start=end.slice(0,7)+'-01';}
 if(period==='all')({start,end}=historyRange());
 $('#start').value=start;$('#end').value=end;$('#period').value=period;pageNumber=0;selected.clear();
}
function reportAccount(a){return !!a&&!a.archived&&!a.hidden&&inScope(a);}
function visibleAccount(a){return !!a&&!a.archived&&inScope(a)&&(!a.hidden||(page==='accounts'&&showHiddenAccounts));}
function managementAccounts(){return totals.management_accounts||totals.accounts;}
function visibleBankQueue(){return state.simplefin?.visible_queued??state.simplefin?.queued??0;}
function accountHidden(id){return !!state.accounts.find(a=>a.id===id)?.hidden;}
function accountName(id){return state.accounts.find(a=>a.id===id)?.name||'Unknown account';}
function accountOptions(id){return state.accounts.filter(a=>reportAccount(a)||a.id===id).map(a=>`<option value="${a.id}" ${a.id===id?'selected':''}>${esc(a.name)}</option>`).join('');}
function options(list,selectedValue){return list.map(x=>`<option value="${esc(x)}" ${x===selectedValue?'selected':''}>${esc(label(x))}</option>`).join('');}
function categoryInfo(value){
 value=state.category_aliases?.[value]||value;
 for(const g of state.category_groups||[]){
  const child=g.children.find(c=>c.id===value);if(child)return {...child,group:g};
 }
 return {id:value,name:value,icon:'❔',group:null};
}
function needsCategoryReview(t){return !!state.category_groups&&!categoryInfo(t.category).group;}
function needsReview(t){return t.status!=='pending'&&(t.kind==='unresolved'||needsCategoryReview(t));}
function categoryDisplay(value){const c=categoryInfo(value);return `<span class="category-chip ${c.group?'':'category-unknown'}">${categoryIcon(c)} ${esc(c.name)}</span>${c.group&&c.name!==c.group.name?`<small>${esc(c.group.name)}</small>`:!c.group?'<small>Choose a category</small>':''}`;}
function categoryChoices(g,value){return (g.children.length>1?'<option value="" disabled '+(!g.children.some(c=>c.id===value)?'selected':'')+'>Choose a category</option>':'')+g.children.map(c=>`<option value="${esc(c.id)}" ${c.id===value||g.children.length===1?'selected':''}>${esc(c.name)}</option>`).join('');}
function categoryKindAllows(g,kind){return ['keep','unresolved','auto'].includes(kind)||g.type===(kind==='income'?'income':['transfer','investment','loan_principal'].includes(kind)?'movement':'spending')||(kind==='refund'&&g.type==='refund');}
function categoryFields(value='Uncategorized',kind='expense'){
 const info=categoryInfo(value),all=state.category_groups||[];
 const available=all.filter(g=>categoryKindAllows(g,kind)||g.id===info.group?.id);
 return `<div class="category-picker full"><label>Group<select data-category-group aria-label="Category group"><option value="">Choose a group</option>${available.map(g=>`<option value="${g.id}" ${g.id===info.group?.id?'selected':''}>${esc(g.name)}</option>`).join('')}</select></label><label>Category<select name="category" aria-label="Category" required>${info.group?categoryChoices(info.group,info.id):`<option value="Uncategorized">${esc(value==='Uncategorized'?'Choose a group first':'Previous category: '+value)}</option>`}</select></label></div>`;
}

function spendingView(currency){
 const rows=totals.category_groups||[];
 if(!rows.length)return empty('No classified spending yet','Import a statement, then review its transaction kinds and categories.','import','Import files');
 const max=Math.max(1,...rows.map(x=>Number(x.amount)));
 return rows.map(g=>{const meta=(state.category_groups||[]).find(x=>x.id===g.id);return `<details class="spending-group"><summary><span class="bar-title"><span>${icon(meta?.id)} ${esc(g.name)}</span><strong>${cash(g.amount,currency)}</strong></span>${privateMarkup(`<progress max="${max}" value="${Math.max(0,Number(g.amount))}" aria-label="${esc(g.name)} spending"></progress>`)}</summary><div class="spending-children">${g.children.map(c=>`<div class="row"><span>${categoryDisplay(c.name)}</span><strong>${cash(c.amount,currency)}</strong></div>`).join('')}</div></details>`;}).join('');
}
function empty(title,description,action,button){return `<div class="empty"><h2>${esc(title)}</h2><p>${esc(description)}</p>${action?`<button class="primary" data-action="${action}">${esc(button)}</button>`:''}</div>`;}
function modal(title,html){$('#modal-title').textContent=title;$('#modal-content').innerHTML=`<div id="form-error" role="alert" class="form-error hidden"></div>${html}`;$('#modal').showModal();}
function closeModal(){$('#modal').close();}
function formError(error){const e=$('#form-error');if(e&&$('#modal').open){e.textContent=error.message;e.classList.remove('hidden');e.scrollIntoView({block:'nearest'});}else announce(error.message,true);}
function formFooter(title){return `<div class="form-actions"><button type="button" class="secondary" data-action="close">Cancel</button><button class="primary" type="submit">${title}</button></div>`;}
let refreshGeneration=0;
async function refresh(){
 const generation=++refreshGeneration;
 const scope=reportScope,period=$('#period').value;
 let start=$('#start').value,end=$('#end').value;
 // Reuse only the last fully loaded state. A sync or edit can land between reads.
 let previous=state;
 const summary=()=>api(`/api/summary?start=${start}&end=${end}&scope=${scope}&trend=2y`);
 for(let attempt=0;attempt<3;attempt++){
  const stateRequest=api(previous?.version?`/api/state?since=${encodeURIComponent(previous.version)}`:'/api/state');
  const [reply,report]=await Promise.all([stateRequest,period==='all'?null:summary()]);
  if(generation!==refreshGeneration)return;
  const nextState=reply.unchanged?{...previous,csrf:reply.csrf}:reply;
  // Only All history depends on dates from the refreshed transaction list.
  if(period==='all')({start,end}=historyRange(nextState));
  const nextTotals=report??await summary();
  if(generation!==refreshGeneration)return;
  if(nextTotals.revision!=null&&nextState.revision!==nextTotals.revision){
   if(attempt===2)throw new Error('Records are changing. Refresh to load matching totals.');
   previous=nextState;
   continue;
  }
  state=nextState;totals=nextTotals;
  break;
 }
 if(accountFilter&&!reportAccount(state.accounts.find(a=>a.id===accountFilter)))accountFilter='';
 if(period==='all'&&$('#period').value==='all'){$('#start').value=start;$('#end').value=end;}
 if(selected.size){
  const selectable=new Set(state.transactions.filter(t=>selected.has(t.id)&&transactionInScope(t)).map(t=>t.id));
  selected=new Set([...selected].filter(id=>selectable.has(id)));
 }
 $('#demo-banner').classList.toggle('hidden',!state.demo);
 const exit=$('#rail-signout');if(exit)exit.hidden=state.demo;
 render();
}
function updateReportControls(){document.querySelectorAll('.custom-date').forEach(x=>x.classList.toggle('hidden',$('#period').value!=='custom'));}
function updateSelection(){
 const rows=[...document.querySelectorAll('.tx-select')],count=rows.filter(x=>x.checked).length;
 const all=$('#select-page');if(all){all.checked=rows.length>0&&count===rows.length;all.indeterminate=count>0&&count<rows.length;}
 const button=$('[data-action="bulk"]');if(button){button.textContent=`Classify selected (${selected.size})`;button.disabled=!selected.size;button.classList.toggle('hidden',!selected.size);}
}
function render(){
 if(accountFilter&&!reportAccount(state.accounts.find(a=>a.id===accountFilter)))accountFilter='';
 updateReportControls();
 const scopeControl=$('#owner-scope');if(scopeControl){const householdOnly=page==='zakat'||page==='tax';scopeControl.value=householdOnly?'household':reportScope;scopeControl.disabled=householdOnly;}
 $('#add-transaction').classList.toggle('hidden',!['transactions','investments'].includes(page));
 $('#open-import').classList.toggle('hidden',page==='imports'||page==='overview');
 $('#hidden-account-control').classList.toggle('hidden',page!=='accounts'||!state.accounts.some(a=>a.hidden));
 $('#show-hidden-accounts').checked=showHiddenAccounts;
 $('#report-filters').classList.toggle('hidden',!['overview','transactions','investments','accounts','planning'].includes(page));
 const l=pageLabels[page];$('#eyebrow').textContent=l[0];$('#page-title').textContent=l[1];$('#subtitle').textContent=l[2];
 document.querySelectorAll('.nav').forEach(x=>{x.classList.toggle('active',x.dataset.page===page);x.setAttribute('aria-current',x.dataset.page===page?'page':'false');const slot=x.querySelector('[data-nav-icon]');if(slot)slot.innerHTML=icon(x.dataset.page);});
 $('#content').innerHTML=({overview:overviewView,accounts:accountsView,transactions:transactionsView,investments:investmentsView,imports:importsView,settings:settingsView,banks:bankView,guide:guideView,...extraViews})[page]();
 updateSelection();
 if(page==='tax')void loadTaxPlan();
 if(page==='investments'&&typeof investmentMarket!=='undefined')void investmentMarket.update();
}
function balanceReview(includeReviewed=false){
 const issues=totals.balance_differences||[],open=issues.filter(r=>!r.reviewed);
 const rows=includeReviewed?[...open,...issues.filter(r=>r.reviewed)]:open;
 if(!rows.length)return '';
 return `<details class="report-attention balance-review"><summary>${open.length?open.length+' investment balance '+(open.length===1?'difference':'differences')+' to review':'Reviewed investment balances'}</summary>
  <div class="comparison-list"><p>Through ${esc(totals.end)} · Overnight updates use the preceding close. Alerts require both ${cash(100)} and 1% of the reference value.</p>
  ${rows.map(r=>`<article><strong>${esc(totals.accounts.find(a=>a.id===r.account_id)?.name||'Investment')}</strong>
   <div>${esc(r.origin||"SimpleFIN")} · ${esc(r.observed)}<span>${cash(r.feed)}</span></div>
   <div>${esc(r.source)} · ${esc(r.date)}<span>${cash(r.reference)}</span></div>
   <div>Difference<span>${cash(r.difference)}${r.percent==null?'':' · '+privateText(r.percent+'%')}</span></div>
   ${r.reconciled?'Reconciled':r.reviewed?'Reviewed':`<button class="secondary" data-action="review-balance" data-id="${esc(r.id)}">Mark reviewed</button>`}
   </article>`).join('')}</div></details>`;
}
function overviewView(){
 if(!state.accounts.length)return `<div class="card">${empty('Start with what you have','Add an account and a dated balance. Then import transactions to see where your money goes.','account','Add your first account')}</div>`;
 const c=totals.currency;
 const warnings=[],attention=[],counts=reviewCounts(true);
 if(totals.missing_balance_count){attention.push('missing balances');warnings.push(`${totals.missing_balance_count} account${totals.missing_balance_count===1?' needs':'s need'} a dated balance: ${(totals.missing_balance_accounts||[]).map(a=>esc(a.name)).join(', ')}. Net worth is partial. <button class="link-button" data-page="accounts">Review account balances</button>`);}
 if(totals.missing_rate_count){attention.push('incomplete totals');warnings.push('Some historical amounts could not be valued. Review the original records.');}
 if(counts.everyday||counts.investments){
  attention.push(`${counts.everyday+counts.investments} to review`);
  if(totals.review_count)warnings.push(`${totals.review_count} unclassified · ${cash(totals.unresolved,c)} in known value excluded from spending and income.`);
  if(counts.everyday)warnings.push(`<button class="link-button" data-action="review">Review transactions (${counts.everyday})</button>`);
  if(counts.investments)warnings.push(`<button class="link-button" data-action="review-investments">Review investments (${counts.investments})</button>`);
 }
 if(visibleBankQueue())attention.push(`${visibleBankQueue()} bank exceptions`);
 const alerts=`${balanceReview()}${warnings.length||visibleBankQueue()?`<details class="report-attention"><summary>${attention.join(' · ')}</summary>${visibleBankQueue()?`<div class="warning">${state.simplefin.unmapped?`${state.simplefin.unmapped} bank records need account mapping. `:''}${visibleBankQueue()>(state.simplefin.unmapped||0)?`${visibleBankQueue()-(state.simplefin.unmapped||0)} mapped bank records need duplicate or source review. `:''} New non-overlapping records import automatically when enabled. <button class="link-button" data-page="banks">Check bank issues</button></div>`:''}${warnings.length?`<div class="warning">${warnings.join('<br>')}</div>`:''}
</details>`:''}
`;
 if(typeof wealthOverview==='function')return wealthOverview(alerts);
 return alerts+(typeof exploreSpending==='function'?exploreSpending()+exploreAccountPanels():'');
}
function reviewQualityView(tools=''){
 const counts=reviewCounts(true);
 const review=(name,action,n)=>`<button type="button" class="quality-row" data-action="${action}">
  <span>${name}</span><strong>${n} to review</strong>${icon('arrow')}</button>`;
 const open=totals.balance_differences?.some(item=>!item.reviewed);
 return `<section class="card report-quality">
  <div class="card-head"><h2>Review & data quality</h2></div>
  ${review('Everyday transactions','review',counts.everyday)}
  ${review('Investment activity','review-investments',counts.investments)}
  <div class="quality-row"><span>Pending · excluded from totals</span><strong>${totals.pending_count}</strong></div>
  ${typeof receiptEntry==='function'?receiptEntry():''}
  <div class="quality-tools${open?' has-issues':''}">${balanceReview(true)}${tools}</div>
 </section>`;
}
function accountsView(){return `<div class="section-actions"><p class="section-note">Hide quiet accounts from the daily view. Hidden accounts stay out of dashboards, totals, activity and exports. Bank updates continue. Use Show hidden accounts to restore visibility.</p><button class="primary" data-action="account">Add account / asset</button></div><div class="account-grid">${managementAccounts().filter(visibleAccount).map(a=>`<article class="account-card"><div class="account-top"><div><h2>${esc(a.name)}</h2><div class="subtle">${esc(a.institution)} · ${esc(a.owner)}</div></div><span class="pill">${a.type==='liability'?'Liability':'Asset'}${a.hidden?' · Hidden':''}</span></div><div class="balance">${a.balance?cash(a.balance.amount,a.currency):'Not recorded'}</div><div class="subtle">${a.balance?`Observed ${esc(a.balance.date)} · ${esc(a.balance.source)}`:'Add a dated statement balance to include this account in net worth.'}</div>${a.stale?'<p class="subtle">Older than 31 days at the report date.</p>':''}${a.balance?.zakatable!==undefined?`<p class="subtle">Owner-entered zakatable value: ${cash(a.balance.zakatable,a.currency)}</p>`:''}<div class="account-actions"><button class="secondary" data-action="ws-owner" data-id="${a.id}">Ownership & transfers</button><button class="secondary" data-action="balance" data-id="${a.id}">Record balance</button><button class="link-button" data-action="visibility" data-id="${a.id}">${a.hidden?'Show in daily view':'Hide from daily view'}</button></div></article>`).join('')}</div>${!state.accounts.length?empty('No accounts yet','Start with one bank account or asset.','account','Add account'):!managementAccounts().length?empty('No accounts in this view','Choose Household above, or assign an account to this owner.'):!managementAccounts().some(visibleAccount)?empty('Your accounts are hidden','Select Show hidden accounts above to view or restore them.'):''}`;}
function transactionSummary(t){
 const note=t.note?`<small class="transaction-note">${esc(t.note)}</small>`:'';
 const payee=t.bank_payee&&t.bank_payee.trim().toLowerCase()!==t.description.trim().toLowerCase()?t.bank_payee:!t.bank_payee&&!t.note?t.bank_memo:'';
 return (t.sources?.some(s=>s.kind==='sms')?`<small class="bank-detail">SAB SMS · ${t.status==='pending'?'provisional; excluded from totals':'posted / confirmed'}</small>`:'')+brokerageDetails(t)+note+(payee?`<small class="bank-detail">${privateText(payee)}</small>`:'');
}
function brokerageDetails(t){
 const b=t.brokerage;if(!b)return '';
 return `<small class="bank-detail">${esc(b.action)}${b.activity_date&&b.activity_date!==t.date?' · Schwab date '+esc(b.activity_date):''}${b.effective_date?' · As of '+esc(b.effective_date):''}${b.symbol?' &middot; '+esc(b.symbol):''}${b.quantity!==''?' &middot; Quantity '+privateText(b.quantity):''}${b.price!==''?' &middot; Price '+privateText(b.price):''}${b.fees!==''?' &middot; Fees '+privateText(b.fees):''}</small>${t.classification_issue?`<small class="warning">${esc(t.classification_issue)}</small>`:''}`;
}
function transactionDetails(t){
 const details=[brokerageDetails(t)];
 if(t.sources?.some(s=>s.kind==='sms'))details.push(`<p class="help">SAB SMS · ${t.status==='pending'?'Provisional, excluded from totals. Confirm or match posting in Bank connections.':'Posting confirmed by you or a matched bank/statement source.'}</p>`);
 if(t.bank_payee&&t.bank_payee.trim().toLowerCase()!==t.description.trim().toLowerCase())details.push(`<small class="bank-detail">Bank payee: ${privateText(t.bank_payee)}</small>`);
 if(t.bank_memo)details.push(`<small class="bank-detail">Bank memo: ${privateText(t.bank_memo)}</small>`);
 if(t.note)details.push(`<small class="transaction-note">Note: ${esc(t.note)}</small>`);
 return details.join('');
}
function matchesActivity(t,investment){
 if(!transactionInScope(t)||investmentTransaction(t)!==investment||!inPeriod(t))return false;
 if(accountFilter&&t.account_id!==accountFilter)return false;
 if(categoryFilter&&!(state.receipt_lines?.[t.id]||[t]).some(row=>categoryInfo(row.category).id===categoryFilter))return false;
 if(!search.trim())return true;
 if(state.receipt_lines?.[t.id]?.some(r=>(r.title+' '+r.category).toLowerCase().includes(search.trim().toLowerCase())))return true;
 const meta=categoryInfo(t.category);
 return [t.description,t.bank_payee,t.bank_memo,t.note,t.brokerage?.symbol,t.brokerage?.action,accountName(t.account_id),t.category,meta.group?.name,meta.name].join(' ').toLowerCase().includes(search.trim().toLowerCase());
}
function filteredTransactions(){
 return state.transactions.filter(t=>matchesActivity(t,page==='investments')&&(!reviewOnly||needsReview(t))).sort((a,b)=>b.date.localeCompare(a.date));
}
function investmentsView(){
 const all=totals.accounts.filter(isInvestmentAccount),visible=all.filter(visibleAccount);
 return `<div class="section-actions"><p class="section-note">Visible investment balances are included in net worth. Trades, distributions and transfers stay in this section. ${all.length-visible.length} hidden account(s).</p></div><div class="account-grid investment-balances">${visible.map(a=>`<article class="account-card"><div class="account-top"><h2>${esc(a.name)}</h2><span class="pill">${a.bank_type==='ira'?'IRA':'Brokerage'}</span></div><div class="balance">${a.balance?cash(a.balance.amount,a.currency):'Not recorded'}</div><p class="subtle">${a.balance?'As of '+esc(a.balance.date):'Waiting for a balance'}${a.stale?' · Stale balance':''}</p><button class="link-button" data-action="balance" data-id="${a.id}">Record balance</button></article>`).join('')}</div><div class="section-heading"><h2>Investment activity</h2><p class="subtle">Account activity only; holdings, tax lots and investment returns are not calculated yet.</p></div>${transactionsView()}`;
}
function transactionsView(){
 const all=filteredTransactions(),maxPage=Math.max(0,Math.ceil(all.length/50)-1);pageNumber=Math.min(pageNumber,maxPage);const list=all.slice(pageNumber*50,pageNumber*50+50);
 const candidates=state.accounts.filter(a=>visibleAccount(a)&&(isInvestmentAccount(a)===(page==='investments')||(page==='investments'&&state.transactions.some(t=>t.account_id===a.id&&investmentTransaction(t)))));
 return `<div class="section-actions"><button class="secondary" data-page="review">Review merchant batches</button></div><div class="filters"><input id="search-transactions" type="search" value="${esc(search)}" placeholder="Search transactions" aria-label="Search transactions"><select id="transaction-account" aria-label="Filter by account"><option value="">All ${page==='investments'?'investment ':''}accounts</option>${candidates.map(a=>`<option value="${a.id}" ${accountFilter===a.id?'selected':''}>${esc(a.name)}</option>`).join('')}</select><select id="review-filter" aria-label="Review status"><option value="all">All activity</option><option value="review" ${reviewOnly?'selected':''}>Needs review</option></select><button class="primary ${selected.size?'':'hidden'}" data-action="bulk" ${selected.size?'':'disabled'}>Classify selected (${selected.size})</button></div><section id="quick-category-panel" aria-label="Assign categories"></section><details class="table-guidance"><summary>About amounts & exports</summary><p class="help">${page==='investments'?'Security purchases and sales use Investment; cash moved between your own accounts uses Transfer.':'Outflows and card charges are negative. Refunds are positive. Paying a card bill is a transfer, not another expense.'} <a href="/api/export?scope=${reportScope}">Export this ownership view (CSV)</a> <button class="link-button mobile-create" data-action="new-transaction">Add transaction manually</button></p></details><label class="inline-check"><input id="select-page" type="checkbox" ${list.length&&list.every(t=>selected.has(t.id))?'checked':''} ${!list.length?'disabled':''}>Select this page</label><section class="card"><div class="table-wrap"><table class="transaction-table"><thead><tr><th><span class="sr-only">Select</span></th><th>Date</th><th>Description / account</th><th>Category</th><th>Kind</th><th class="right">Amount</th><th></th></tr></thead><tbody>${list.map(t=>{const a=state.accounts.find(x=>x.id===t.account_id);return `<tr><td><input type="checkbox" class="tx-select" value="${t.id}" ${selected.has(t.id)?'checked':''} aria-label="Select ${esc(t.description)}"></td><td>${t.date}</td><td>${esc(t.description)}<small>${esc(a.name)}${a.hidden?' · Hidden account':''}${t.status==='pending'?' · Pending':''}${t.classification_issue?' · '+esc(t.classification_issue):''}${t.source_changed?' · Bank amount/date changed — review again':''}</small>${transactionSummary(t)}</td><td><button class="category-edit" data-action="quick-category" data-id="${t.id}" aria-label="Assign category for ${esc(t.description)}">${categoryDisplay(t.category)}</button></td><td><span class="pill ${t.kind==='unresolved'?'warn':''}">${t.kind==='unresolved'?'Needs review':esc(label(t.kind))}</span></td><td class="right amount">${cash(t.amount,a.currency)}</td><td><button class="link-button" data-action="edit" data-id="${t.id}">${needsReview(t)?'Review':'Edit'}</button></td></tr>`;}).join('')}</tbody></table></div>${!list.length?empty('No matching transactions','Try All history, another account, or clear your search and review filter.','all-history','Show all history'):''}<div class="pager"><span>${all.length} transactions · page ${pageNumber+1} of ${maxPage+1}</span><div><button class="link-button" data-action="previous" ${pageNumber===0?'disabled':''}>Previous</button><button class="link-button" data-action="next" ${pageNumber===maxPage?'disabled':''}>Next</button></div></div></section>`;
}
function importsView(){return `<section class="drop-zone import-landing" data-file-drop><div>${icon('imports')}<h2>Import statements</h2><p>Choose files or drop them here.</p><button class="primary" data-action="import">Choose files</button><p class="subtle">PDF, Excel, CSV or TSV · up to 48 files · 2 MiB each</p></div></section><div class="section-actions"><p class="section-note">Supported PDFs include HSBC Premier USA, Schwab checking and Schwab Roth statements. Files are checked for duplicates before saving.</p></div><section class="card"><div class="card-head"><h2>Import history</h2></div>${state.imports.some(b=>reportAccount(state.accounts.find(a=>a.id===b.account_id)))?`<div class="table-wrap"><table class="history-table"><thead><tr><th>Imported</th><th>Account</th><th>File / records</th><th>Status</th><th></th></tr></thead><tbody>${state.imports.filter(b=>reportAccount(state.accounts.find(a=>a.id===b.account_id))).slice().reverse().map(b=>`<tr><td>${esc(b.at.slice(0,16).replace('T',' '))} UTC</td><td>${esc(accountName(b.account_id))}</td><td><strong>${esc(b.filename||'Imported file')}</strong><small>${b.source_type==='schwab_checking_pdf'?'Schwab Checking PDF':b.source_type==='schwab_pdf'?'Schwab Roth PDF':b.source_type==='hsbc_pdf'?'HSBC PDF':esc((b.source_type||'csv').toUpperCase())} · ${b.count} new transaction${b.count===1?'':'s'}${b.excluded_count!==undefined?` / ${b.linked_count||0} linked / ${b.excluded_count} excluded`:''}</small>${b.statement?`<small>${esc(b.statement.start)} – ${esc(b.statement.end)}</small>`:''}</td><td><span class="pill ${b.undone?'warn':''}">${b.undone?'Undone':b.count===0?'Recorded · no new transactions':'Imported'}</span></td><td>${b.statement?`<button class="link-button" data-action="statement-details" data-id="${b.id}">Statement details</button>`:''}${b.undone?'':`<button class="link-button" data-action="undo" data-id="${b.id}">Undo import</button>`}</td></tr>`).join('')}</tbody></table></div>`:empty('Your history starts here','Bring up to 5,000 CSV rows per file. Preview dates, signs and overlaps before saving.','import','Import a statement')}</section>`;}
let settingsTab='preferences',logLimit=30,appRelease='';
function settingsView(){
 const logs=settingsTab==='logs',automatic=!!state.matching?.automatic_transfers;
 const tabs=`<div class="settings-top"><div class="settings-tabs" role="group" aria-label="Settings sections">
  <button data-settings-tab="preferences" aria-pressed="${!logs}">Preferences</button>
  <button data-settings-tab="logs" aria-pressed="${logs}">Logs</button></div>
  <span class="build-label">Maal · Version ${esc(appRelease||'local')}</span></div>`;
 if(logs)return tabs+settingsLogs();
 return tabs+`<div class="settings-grid"><div class="settings-group">
 <section class="card"><div class="card-head"><h2>Account</h2>
 ${state.demo?'<span>Demo</span>':'<button class="secondary" data-action="logout">Sign out</button>'}</div>
 <div class="card-body"><strong>${esc(state.owner)}</strong><p>${state.demo?'This is a local demo.':'Sign out when you finish using Maal.'}</p>
 <div class="settings-row"><span>Bank connections</span><button class="link-button" ${state.simplefin?.connected?'data-page="banks">Manage banks':'data-ui-connect>Connect bank'}</button></div>
 <div class="settings-row"><span>Automatic transfers · ${automatic?'On':'Off'}</span><button class="link-button" data-action="ws-automatic" data-id="">${automatic?'Pause pairing':'Enable pairing'}</button></div></div></section>
 ${typeof transactionTimeSettings==='function'?transactionTimeSettings():''}
 ${typeof budgetPreferences==='function'?budgetPreferences():''}
 <section class="card"><div class="card-head"><h2>Export & backup</h2></div><div class="card-body">
 <a class="secondary" href="/api/export?scope=${reportScope}">Export transactions (CSV)</a>
 <p>All dates, visible accounts only · ${esc(label(reportScope))}</p>
 <a class="secondary" href="/api/backup">Download encrypted backup</a>
 <p>Includes the entire household workspace and hidden accounts. Store the recovery key separately.</p>
 <details><summary>Restoring a backup</summary><p>Keep your recovery key separate from your backup. A server administrator needs both to restore your workspace.</p></details></div></section>
 </div><div class="settings-group">
 ${typeof receiptSettings==='function'?receiptSettings():''}
 ${typeof aiPanel==='function'?aiPanel():''}
 ${typeof metalsPanel==='function'?metalsPanel():''}
 </div></div>`;
}
function logTime(date){
 return date.toLocaleString('en-US',{timeZone:typeof uiTimeZone==='function'?uiTimeZone():'America/New_York',timeZoneName:'short'});
}
function settingsLogs(){
 const entries=[...(state.audit||[])].reverse();
 return `<div class="settings-row log-links"><strong>Activity logs</strong><div class="section-actions">
 <button class="secondary" data-page="imports">Import history</button>
 <button class="secondary" data-page="banks">Bank updates</button>
 <button class="secondary" data-ai-refresh>Refresh</button></div></div>
 ${typeof aiLog==='function'?aiLog(logLimit):''}
 <section class="card"><div class="card-head"><h2>Workspace changes</h2><small>All accounts</small></div>
 <div class="card-body">${entries.slice(0,logLimit).map(r=>`<div class="settings-row"><span>${esc(label(r.action))}</span><small>${esc(logTime(new Date(r.at)))}</small></div>`).join('')||'<p>No workspace changes yet.</p>'}
 ${entries.length>logLimit?'<button class="link-button" data-log-more>Show more changes</button>':''}</div></section>`;
}
document.addEventListener('click',e=>{
 const tab=e.target.closest('[data-settings-tab]');
 if(tab){settingsTab=tab.dataset.settingsTab;logLimit=30;render();$('[data-settings-tab][aria-pressed=true]')?.focus();}
 if(e.target.closest('[data-log-more]')){logLimit+=30;render();}
});

let signingOut=false;
function lockWorkspace(){
 signingOut=true;refreshGeneration++;
 document.body.replaceChildren();
 const message=document.createElement('main');
 message.textContent='Session ended. ';
 const back=document.createElement('a');
 back.href='/';back.textContent='Open Maal';
 message.append(back);document.body.append(message);
}
if(typeof window!=='undefined'&&window.addEventListener){
 window.addEventListener('storage',e=>{if(e.key==='maal.signout'&&e.newValue)lockWorkspace();});
 window.addEventListener('pageshow',e=>{if(e.persisted){lockWorkspace();window.location.reload();}});
}
async function signOut(){
 if(signingOut||!state)return;
 signingOut=true;
 try{
  const result=await api('/api/logout','POST',{});
  if(!['/','/oauth2/sign_out'].includes(result.url))throw new Error('Unexpected sign-out destination.');
  const expected=result.url;
  try{localStorage.setItem('maal.signout',String(Date.now()));}catch{}
  lockWorkspace();
  window.location.replace(expected);
 }catch(error){signingOut=false;throw error;}
}
const accountTypes={checking:'Account / Checking',savings:'Account / Savings',debit:'Card / Debit',credit:'Card / Credit',brokerage:'Investment / Brokerage',ira:'Investment / IRA'};
function manualAccountTypes(value=''){return `<option value="" ${value?'disabled':''}>${value?'Choose account type':'Other asset / debt'}</option>`+Object.entries(accountTypes).map(([id,name])=>`<option value="${id}" ${id===value?'selected':''}>${esc(name)}</option>`).join('');}
function accountModal(){modal('Add an account or asset',`<form id="account-form"><p class="help">Use names you recognize. No account numbers or bank credentials are needed.</p><div class="form-grid"><label>Account / asset name<input name="name" required maxlength="200" placeholder="HSBC Premier checking"></label><label>Institution / asset source<input name="institution" list="institutions" required maxlength="200" placeholder="HSBC Premier USA"><datalist id="institutions"><option>HSBC Premier USA</option><option>Chase</option><option>Charles Schwab</option><option>Manual asset</option></datalist></label><label>Account type<select name="bank_type">${manualAccountTypes()}</select></label><label>Accounting treatment<select name="type"><option value="asset">Asset — money or value you own</option><option value="liability">Liability — debt you owe</option></select></label><label class="full">Owner<select name="ownership"><option value="primary">Primary</option><option value="partner">Partner</option><option value="joint">Joint — Household + Primary</option><option value="household">Household only</option><option value="unassigned">Unassigned</option></select></label></div>${formFooter('Add account')}</form>`);}
function balanceModal(id){const a=state.accounts.find(x=>x.id===id);modal(`Record balance · ${a.name}`,`<form id="balance-form" data-id="${id}"><p class="help">This balance updates net worth without creating income or spending. ${a.type==='liability'?'Enter debt owed as a positive number.':''}</p><div class="form-grid"><label>Balance<input class="private-input" name="amount" type="number" step="0.01" required></label><label>As of<input name="date" type="date" value="${localDate()}" required></label><label class="full">Source / note<input name="source" value="Manual statement balance" required maxlength="200"></label><label class="full">Zakatable portion — optional<input class="private-input" name="zakatable" type="number" step="0.01" min="0" placeholder="Your current assessment; not a calculation"></label></div>${formFooter('Save observation')}</form>`);}
function transactionModal(id){if(!state.accounts.length){accountModal();return;}if(!accountOptions()){announce('No accounts in this view. Choose Household or add an account.',true);return;}const t=id?state.transactions.find(t=>t.id===id):null;modal(t?'Review transaction':'Add transaction',`<form id="transaction-form" data-id="${id||''}"><p class="help">${t?`${esc(t.description)} · ${cash(t.amount,state.accounts.find(a=>a.id===t.account_id).currency)}`:'Use negative amounts for outflows and positive for inflows. Record payments between your own accounts as transfers.'}</p>${t?transactionDetails({...t,note:''}):''}<div class="form-grid">${t?'':`<label>Account<select name="account_id">${accountOptions(accountFilter||(page==='investments'?state.accounts.find(a=>isInvestmentAccount(a)&&visibleAccount(a))?.id:undefined))}</select></label><label>Date<input name="date" type="date" value="${localDate()}" required></label><label class="full">Description<input name="description" required maxlength="500"></label><label class="full">Signed amount<input class="private-input" name="amount" type="number" step="0.01" required></label>`}<label>Kind<select name="kind">${options(state.kinds,t?.kind||(page==='investments'?'unresolved':'expense'))}</select></label>${categoryFields(t?.category||'Uncategorized',t?.kind||(page==='investments'?'unresolved':'expense'))}<label>Status<select name="status">${options(['posted','pending'],t?.status||'posted')}</select></label><label class="full">Your note / recipient<input name="note" maxlength="1000" value="${esc(t?.note||'')}" placeholder="e.g. Library membership"><small class="subtle">Your note stays separate from the bank description and survives future syncs.</small></label></div>${t&&!state.ai?.enabled?`<details class="rule-options"><summary>Apply this classification automatically</summary><label class="inline-check"><input name="remember" type="checkbox">Remember this classification for matching transactions on this account</label><label>Rule matching<select name="rule_match"><option value="exact">Exact description</option><option value="contains">Description contains</option></select></label><label>Text to match<input name="rule_pattern" value="${esc(t.description)}" maxlength="500"></label><p class="help">Rules match the same account and direction. They apply to future records and unresolved history. Contains rules should use a distinctive merchant/payee name; wires to other people are not automatically own-account transfers.</p></details>`:''}${formFooter(t?'Save classification':'Add transaction')}</form>`);}
function bulkModal(){if(!selected.size){announce('Select one or more transactions first.',true);return;}modal('Classify selected transactions',`<form id="bulk-form"><p class="help">Assign a category to ${selected.size} selected transactions. Keep existing kinds to preserve their accounting and review status.</p><div class="form-grid"><label>Kind<select name="kind"><option value="keep">Keep existing kinds</option>${options(state.kinds,'keep')}</select></label>${categoryFields('Uncategorized','keep')}</div>${formFooter('Apply to selected')}</form>`);}
let importModal;
document.addEventListener('click',async e=>{
 if(e.target.closest('#nav-toggle')){const side=document.querySelector('.sidebar');const expanded=side.classList.toggle('expanded');$('#nav-toggle').setAttribute('aria-expanded',String(expanded));return;}
 const nav=e.target.closest('[data-page]');if(nav){setPage(nav.dataset.page);return;}
 const el=e.target.closest('[data-action]');if(!el)return;
 const action=el.dataset.action,id=el.dataset.id;
 try{
  if(action==='toggle-amounts')toggleAmountPrivacy();
  else if(action==='review-balance'){
   el.disabled=true;
   try{await api('/api/balance-reviews/'+id,'POST',{});await refresh();announce('Marked reviewed. Both balances kept.');}
   finally{el.disabled=false;}
  }
  else if(action==='close'){if(typeof requestDialogClose==='function')requestDialogClose();else closeModal();}
  else if(action==='account')accountModal();
  else if(action==='balance')balanceModal(id);
  else if(action==='visibility'){const hidden=!accountHidden(id);el.disabled=true;try{await api(`/api/accounts/${id}/visibility`,'PATCH',{hidden});selected.clear();if($('#modal').open)closeModal();await refresh();announce(hidden?'Account hidden from daily views. Sync continues; dashboards, reports and activity exclude it.':'Account restored to daily views.');}finally{el.disabled=false;}}
  else if(action==='import')importModal();
  else if(action==='edit')transactionModal(id);
  else if(action==='new-transaction')transactionModal();
  else if(action==='bulk')openQuickCategory([...selected]);
  else if(action==='quick-category')openQuickCategory([id]);
  else if(action==='close-category'){if($('#modal').contains?.($('#quick-category-form')))closeModal();else $('#quick-category-panel').innerHTML='';}
  else if(action==='accounts'){setPage('accounts');}
  else if(action==='review'||action==='review-investments'){openActivity(action==='review'?'transactions':'investments',{review:true});}
  else if(action==='all-history'){resetActivity();setPeriod('all');await refresh();}
  else if(action==='next'){pageNumber++;render();focusActivityList();}
  else if(action==='previous'){pageNumber--;render();focusActivityList();}
  else if(action==='statement-details'){const b=state.imports.find(x=>x.id===id);if(b?.statement)modal('Statement details',statementDetails(b.statement));}
  else if(action==='undo'){modal('Undo this import?',`<p class="help">This removes this file’s source links and imported entries that have no other source, including their classifications. Entries supported by another source remain. A closing balance created by this file is removed; other balances and accounts remain. The previous encrypted vault revision is retained on the server.</p><div class="form-actions"><button class="secondary" data-action="close">Keep import</button><button class="danger" data-action="confirm-undo" data-id="${id}">Undo import</button></div>`);}
  else if(action==='confirm-undo'){await api(`/api/import/${id}/undo`,'POST',{});closeModal();await refresh();announce('Import undone.');}
  else if(action==='logout')await signOut();
 }catch(err){formError(err);}
});
document.addEventListener('change',e=>{
 if(e.target.name==='bank_type'&&e.target.closest('#account-form')&&e.target.value)e.target.form.elements.type.value=e.target.value==='credit'?'liability':'asset';
 if(e.target.matches?.('[data-category-group]')){const g=(state.category_groups||[]).find(g=>g.id===e.target.value);const picker=e.target.closest('.category-picker');picker.querySelector('[name="category"]').innerHTML=g?categoryChoices(g,''):'<option value="Uncategorized">Choose a group first</option>';}
 if(e.target.name==='kind'&&!e.target.closest('#ws-plan')){const f=e.target.closest('form'),picker=f?.querySelector('.category-picker');if(picker){let value=f.elements.category.value;const info=categoryInfo(value),kind=e.target.value;if(info.group&&!categoryKindAllows(info.group,kind))value=kind==='investment'?'Investments':['transfer','loan_principal'].includes(kind)?'Transfers':kind==='income'?'Other income':'Uncategorized';picker.outerHTML=categoryFields(value,kind);}}

 if(e.target.id==='show-hidden-accounts'){showHiddenAccounts=e.target.checked;pageNumber=0;selected.clear();render();}
 if(e.target.id==='review-filter'){activityMode=e.target.value==='pending'?'pending':'all';reviewOnly=e.target.value==='review';pageNumber=0;selected.clear();render();}
 if(e.target.id==='transaction-account'){accountFilter=e.target.value;pageNumber=0;selected.clear();render();}
 if(e.target.id==='start'||e.target.id==='end')$('#period').value='custom';
 if(e.target.classList.contains('tx-select')){e.target.checked?selected.add(e.target.value):selected.delete(e.target.value);const b=$('[data-action="bulk"]');if(b){b.textContent=`Classify selected (${selected.size})`;b.disabled=!selected.size;}updateSelection();}
 if(e.target.id==='select-page'){document.querySelectorAll('.tx-select').forEach(x=>{x.checked=e.target.checked;e.target.checked?selected.add(x.value):selected.delete(x.value);});const b=$('[data-action="bulk"]');if(b){b.textContent=`Classify selected (${selected.size})`;b.disabled=!selected.size;}updateSelection();}
});
let searchTimer;document.addEventListener('input',e=>{if(e.target.id==='search-transactions'){search=e.target.value;selected.clear();clearTimeout(searchTimer);searchTimer=setTimeout(()=>{if(!e.target.isConnected)return;const pos=e.target.selectionStart;pageNumber=0;render();const input=$('#search-transactions');if(!input)return;input.focus();try{input.setSelectionRange(pos,pos);}catch{}},300);}});
document.addEventListener('submit',async e=>{
 e.preventDefault();const f=e.target;if(f.id==='ai-setup'||f.id==='quick-category-form'||f.id.startsWith('sms-')||f.id.startsWith('ws-')||f.id.startsWith('bank-')||f.id.startsWith('upload-')||f.id.startsWith('rule-')||!f.closest('#modal'))return;if(amountsHidden&&f.querySelector('.private-input')){formError(new Error('Show amounts before saving this form.'));return;}const values=Object.fromEntries(new FormData(f));const button=f.querySelector('[type="submit"]');if(button)button.disabled=true;
 try{
  if(f.id==='account-form'){await api('/api/accounts','POST',values);page='accounts';announce('Account added. Record a dated balance next.');}
  else if(f.id==='balance-form'){await api('/api/balances','POST',{...values,account_id:f.dataset.id});announce('Balance observation saved.');}
  else if(f.id==='transaction-form'){await api(f.dataset.id?'/api/transactions/'+f.dataset.id:'/api/transactions',f.dataset.id?'PATCH':'POST',{...values,remember:values.remember==='on'});announce('Transaction saved.');}
  else if(f.id==='bulk-form'){await api('/api/transactions/bulk','POST',{ids:[...selected],...values,keep_kinds:values.kind==='keep'});selected.clear();announce('Selected transactions classified.');}
  closeModal();await refresh();
 }catch(err){formError(err);}finally{if(button)button.disabled=false;}
});
$('#close-modal').addEventListener('click',()=>typeof requestDialogClose==='function'?requestDialogClose():closeModal());$('#open-import').addEventListener('click',()=>importModal());$('#add-transaction').addEventListener('click',()=>transactionModal());
async function refreshPeriod(){
 const notice=$('#notice');
 const request=refresh(),generation=refreshGeneration;
 try{
  await request;
  if(generation===refreshGeneration&&notice.classList.contains('period-error'))announce('');
 }catch(error){
  if(generation!==refreshGeneration)return;
  announce(error.message,true);
  notice.classList.add('period-error');
 }
}
$('#period').addEventListener('change',e=>{updateReportControls();if(e.target.value==='custom')return;setPeriod(e.target.value);return refreshPeriod();});
$('#apply-period').addEventListener('click',()=>{pageNumber=0;selected.clear();return refreshPeriod();});
updateAmountPrivacy();
$('#end').value=localDate();$('#start').value=localDate().slice(0,7)+'-01';
document.addEventListener('DOMContentLoaded',()=>{if(typeof restoreViewPreferences==='function')restoreViewPreferences();return refresh().catch(e=>{$('#content').innerHTML=empty('Workspace unavailable',e.message);announce(e.message,true);});});

function openQuickCategory(ids){
 if(!ids.length){announce('Select one or more transactions first.',true);return;}
 const row=ids.length===1?state.transactions.find(t=>t.id===ids[0]):null;
 const panel=$('#quick-category-panel');if(!panel)return;
 panel.innerHTML=`<form id="quick-category-form" class="card quick-category" data-ids="${esc(JSON.stringify(ids))}"><div class="card-head"><h2>${row?'Assign category':'Categorize '+ids.length+' selected'}</h2><button type="button" class="link-button" data-action="close-category">Close</button></div><div class="card-body"><p>${row?esc(row.description):'Assign one category across your selection.'}</p><div class="form-grid">${categoryFields(row?.category||'Uncategorized','keep')}<label>Accounting kind<select name="kind"><option value="auto">Automatic from category & sign</option><option value="keep">Keep existing kinds</option>${options(state.kinds,'auto')}</select></label></div><p class="help">Spending categories: outflows become expenses; inflows become refunds. Income categories become income. Choose the kind explicitly for transfers and investments.</p><label class="inline-check"><input name="harmonize" type="checkbox" ${state.ai?.enabled?"":"checked"}>Also harmonize matching history on the same account</label><p class="help">Matches the full description (ignoring case and extra spaces), account and money direction across all dates, including hidden records. Replaces previous categories. Changed bank records and differently classified transfers/investments are held for review.</p>${state.ai?.enabled?'<p class="help">AI uses individual purchase corrections as examples. No new rules will be saved.</p>':`<label class="inline-check"><input name="remember" type="checkbox" checked>Remember for future matching transactions</label>`}<div class="category-preview" aria-live="polite"></div><div class="form-actions"><button type="submit" class="primary">Preview changes</button></div></div></form>`;
 panel.scrollIntoView({block:'nearest',behavior:'smooth'});panel.querySelector('select')?.focus();
}
function categoryPayload(form){const v=Object.fromEntries(new FormData(form));return {ids:JSON.parse(form.dataset.ids),category:v.category,kind:v.kind,harmonize:v.harmonize==='on',remember:v.remember==='on',...(form.dataset.groupKey?{group_key:form.dataset.groupKey}:{})};}
document.addEventListener('change',e=>{const f=e.target.closest?.('#quick-category-form');if(f){delete f.dataset.previewRevision;f.querySelector('.category-preview').textContent='';f.querySelector('[type="submit"]').textContent='Preview changes';}});
document.addEventListener('submit',async e=>{
 const f=e.target;if(f.id!=='quick-category-form')return;e.preventDefault();
 const button=f.querySelector('[type="submit"]'),output=f.querySelector('.category-preview');button.disabled=true;
 try{const values=categoryPayload(f);
  if(f.dataset.previewRevision===undefined){const p=await api('/api/transactions/categorize/preview','POST',values);if(JSON.stringify(categoryPayload(f))!==JSON.stringify(values)||!f.isConnected)return;f.dataset.previewRevision=String(p.revision);output.textContent=`${values.group_key?p.selected+' of '+f.dataset.batchTotal+' batch transactions; '+(Number(f.dataset.batchTotal)-p.selected)+' left unchanged. Classified history unchanged.':p.selected+' selected + '+p.historical+' matching historical transactions. '+p.skipped+' held for review.'} ${Object.entries(p.kinds).map(([k,n])=>n+' '+label(k)).join(', ')}. ${p.rules} future description rules. No changes saved yet.`;button.textContent='Apply category';}
  else{const result=await api('/api/transactions/categorize','POST',{...values,preview_revision:Number(f.dataset.previewRevision)});selected.clear();if(f.closest('#modal'))closeModal();await refresh();announce(values.group_key?`Category saved for ${result.result.selected} transactions; ${Number(f.dataset.batchTotal)-result.result.selected} batch entries left unchanged.`:`Category saved for ${result.result.selected+result.result.historical} transactions; ${result.result.skipped} held for review.`);}
 }catch(error){delete f.dataset.previewRevision;output.textContent=error.message;button.textContent='Preview changes';}finally{button.disabled=!!f.dataset.groupKey&&JSON.parse(f.dataset.ids).length===0;}
});
