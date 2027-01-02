'use strict';
// Shared presentation layer. Financial mutations retain the existing preview,
// revision, ownership, sign and reconciliation checks on the server.
Object.assign(iconPaths,{
 reports:'M4 20V10m8 10V4m8 16V7M2 22h20',
 search:'M21 21l-6-6M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14',
 check:'m5 12 4 4L19 6',arrow:'m9 5 7 7-7 7',close:'m6 6 12 12M6 18 18 6',
 review:'M9 3h6l1 3h4v15H4V6h4l1-3Zm-1 9 3 3 5-6',
 more:'M5 12h.01M12 12h.01M19 12h.01'
});
Object.assign(pageLabels,{
 overview:['YOUR EVERYDAY OVERVIEW','Overview','Your money, with a little more clarity.'],
 transactions:['YOUR ACTIVITY','Transactions','Find, categorize and understand your everyday activity.'],
 review:['YOUR ACTIVITY','Transactions','Resolve familiar descriptions together.'],
 matching:['YOUR ACTIVITY','Transactions','Connect transfers and resolve possible duplicates.'],
 accounts:['YOUR ACCOUNTS','Accounts','Balances, connections and history in one place.'],
 banks:['YOUR ACCOUNTS','Accounts','Connected accounts update automatically. Only exceptions need attention.'],
 imports:['YOUR ACCOUNTS','Accounts','Bring your history together, without counting it twice.'],
 reports:['YOUR MONEY IN CONTEXT','Reports','Follow the numbers back to the transactions.'],
 planning:['LOOKING AHEAD','Plans & history','Your plans and household assessments.'],
 settings:['YOUR WORKSPACE','Settings','Preferences, backups and access.']
});
let activityMode='all',groupIncludeInvestments=false;
const uiViews=new Map();
const uiPageFamily=p=>['transactions','review','matching'].includes(p)?'transactions':['accounts','banks','imports'].includes(p)?'accounts':['historyReview','statements'].includes(p)?'reports':['zakat','budget','tax'].includes(p)?'planning':p;
const uiStatus=t=>t.source_changed?'Bank correction':t.status==='pending'?'Pending':needsReview(t)?'Needs category':t.kind==='transfer'?'Transfer':t.kind==='investment'?'Investment':t.kind==='loan_principal'?'Loan principal':'Posted';
const uiReviewReason=t=>t.source_changed?'The bank changed this record. Check the date and amount.':t.status==='pending'?'Awaiting posting; excluded from reports.':t.kind==='unresolved'?'Choose what this payment was for.':needsCategoryReview(t)?'Choose a current category.':'';
function uiSaveView(){
 uiViews.set(page,{search,accountFilter,categoryFilter,reviewOnly,pageNumber,activityMode,showHiddenAccounts,scroll:window.scrollY});
}
function closeNavigation(restoreFocus=false){
 document.querySelector('.sidebar')?.classList.remove('expanded');
 $('#nav-toggle')?.setAttribute('aria-expanded','false');
 const button=$('[data-ui-more]');
 button?.setAttribute('aria-expanded','false');
 if(restoreFocus)button?.focus();
}
function resetActivity(){
 clearTimeout(searchTimer);
 search='';accountFilter='';categoryFilter='';reviewOnly=false;activityMode='all';
 pageNumber=0;selected.clear();
}
function focusActivityList(){
 const list=$('.activity-workspace');
 list?.focus({preventScroll:true});
 list?.scrollIntoView({block:'start'});
}
function openActivity(target,{review=false,account='',category='',mode='all'}={}){
 setPage(target);
 resetActivity();
 reviewOnly=review;accountFilter=account;categoryFilter=category;activityMode=mode;
 render();
 if(target==='investments')focusActivityList();
 else window.scrollTo({top:0,behavior:'instant'});
}
function categoryOptions(){
 const option=c=>`<option value="${esc(c.id)}" ${categoryFilter===c.id?'selected':''}>${esc(c.name)}</option>`;
 return `<option value="">All categories</option>${option({id:'Uncategorized',name:'Uncategorized'})}${(state.category_groups||[]).map(g=>`<optgroup label="${esc(g.name)}">${g.children.map(option).join('')}</optgroup>`).join('')}`;
}
async function openMonthActivity(month,target,filters){
 const end=new Date(Date.UTC(Number(month.slice(0,4)),Number(month.slice(5)),0));
 $('#period').value='custom';$('#start').value=month+'-01';$('#end').value=end.toISOString().slice(0,10);
 updateReportControls();openActivity(target,filters);
 await refresh();
 if(page===target&&target==='investments')focusActivityList();
}
const uiBaseSetPage=setPage;
setPage=function(next){
 if(!state)return uiBaseSetPage(next);
 closeNavigation();
 if(next==='settings'){
  settingsTab='preferences';logLimit=30;uiViews.delete(next);
  if(page===next){render();window.scrollTo({top:0,behavior:'instant'});return;}
 }
 if(page===next)return;
 uiSaveView();clearTimeout(searchTimer);
 const saved=uiViews.get(next);
 page=next;selected.clear();search=saved?.search||'';accountFilter=saved?.accountFilter||'';categoryFilter=saved?.categoryFilter||'';
 reviewOnly=saved?.reviewOnly||false;pageNumber=saved?.pageNumber||0;
 activityMode=saved?.activityMode||'all';
 announce('');render();window.scrollTo({top:saved?.scroll||0,behavior:'instant'});
};
const uiBaseFilteredTransactions=filteredTransactions;
filteredTransactions=function(){
 return uiBaseFilteredTransactions().filter(t=>reviewOnly||activityMode!=='pending'||t.status==='pending');
};
// Bank corrections must be surfaced even when their previous category is valid.
const uiBaseNeedsReview=needsReview;
needsReview=t=>!!t.source_changed||uiBaseNeedsReview(t);
function uiTabs(items,current,labelText){
 return `<nav class="section-tabs" aria-label="${esc(labelText)}">${items.map(([id,title,count])=>`<button type="button" class="section-tab ${current===id?'is-active':''}" data-ui-tab="${id}" aria-current="${current===id?'page':'false'}">${title}${count===undefined?'':`<span class="tab-count">${count}</span>`}</button>`).join('')}</nav>`;
}
function uiActivityTabs(){
 const rows=state.transactions.filter(t=>page==='transactions'?matchesActivity(t,false):transactionInScope(t)&&inPeriod(t)&&!investmentTransaction(t));
 const current=page==='review'?'merchants':page==='matching'?'transfers':reviewOnly?'attention':activityMode;
 return uiTabs([['all','All activity'],['attention','Needs review',rows.filter(needsReview).length],['pending','Pending',rows.filter(t=>t.status==='pending').length],['merchants','By merchant'],['transfers','Transfers & duplicates']],current,'Transaction views');
}
function uiAccountTabs(){return uiTabs([['accounts','Balances'],['banks','Connections'],['imports','Import history']],page,'Account views');}
const uiBaseRender=render;
render=function(){
 uiBaseRender();document.body.dataset.view=page;
 const family=uiPageFamily(page);
 document.querySelectorAll('.sidebar .nav').forEach(b=>{const active=b.dataset.page===(['review','matching','banks','imports','historyReview','statements'].includes(page)?family:page);b.classList.toggle('active',active);b.setAttribute('aria-current',active?'page':'false');});
 $('#report-filters').classList.toggle('hidden',!['overview','transactions','investments','accounts','planning','reports'].includes(page));
 document.querySelector('#report-range')?.remove();
 document.querySelector('#account-create')?.remove();
 document.querySelector('#report-filters [data-invest-file]')?.remove();
 const lots=page==='investments'&&document.querySelector('#content .section-actions>[data-invest-file]');
 if(lots?.parentElement){
  const actions=lots.parentElement;
  $('#report-filters').append(lots);
  if(!actions.childElementCount)actions.remove();
 }
 if(page==='accounts')$('#report-filters').insertAdjacentHTML('beforeend',`<button id="account-create" class="primary" data-ui-add-account>${icon('accounts')} Add account</button>`);
 if(['reports','transactions','investments'].includes(page)&&totals.start&&totals.end&&$('#period').value!=='custom'){
  const range=wealthDate(totals.start,totals.start.slice(0,4)!==totals.end.slice(0,4))+' – '+wealthDate(totals.end,true);
  $('#report-filters').insertAdjacentHTML('beforeend',`<span id="report-range">${esc(range)}</span>`);
 }
 const syncStatus=$('#home-sync-status');
 if(syncStatus){syncStatus.classList.toggle('hidden',page!=='overview');syncStatus.textContent=uiHomeSyncStatus();syncStatus.title='Last successful fetch into Maal. Bank data may update less frequently.';}
 $('#subtitle').classList.add('hidden');$('#eyebrow').classList.add('hidden');
 const tabs=family==='transactions'?uiActivityTabs():family==='accounts'?uiAccountTabs():family==='planning'?uiTabs([['budget','Monthly budget'],['planning','Plans & history'],['tax','Tax planning'],['zakat','Zakat']],page,'Planning views'):family==='reports'&&page!=='reports'?'<button class="link-button" data-page="reports">← Reports</button>':'';
 document.querySelector('#section-navigation')?.remove();
 if(tabs)$('#report-filters').insertAdjacentHTML('beforebegin',`<div id="section-navigation">${tabs}</div>`);
 $('#mobile-nav')?.remove();
 document.body.insertAdjacentHTML('beforeend',`<nav id="mobile-nav" aria-label="Mobile navigation">${[['overview','Home'],['transactions','Activity'],['accounts','Accounts'],['budget','Budget']].map(([p,l])=>`<button data-page="${p}" aria-current="${(page==='budget'?page:family)===p?'page':'false'}">${icon(p)}<span>${l}</span></button>`).join('')}<button data-ui-more aria-controls="main-nav" aria-current="${['overview','transactions','accounts'].includes(family)||page==='budget'?'false':'page'}" aria-label="More navigation"  aria-expanded="false">${icon('more')}<span>More</span></button></nav>`);
 if(page==='settings'&&settingsTab==='preferences'){
  if(state.sms?.enabled||state.sms?.total)$('#content').insertAdjacentHTML('beforeend',`<details class="card legacy-integration" ><summary>Archived integrations</summary><div class="card-body"><p>Retained alerts keep their original source.</p>${state.sms?.enabled?'<p>The phone connection is still active.</p><button class="secondary" data-action="sms-revoke">Disconnect SAB phone</button>':'<p class="subtle">SAB phone is disconnected.</p>'}${state.sms?.total?'<button class="link-button" data-ui-sms>Inspect retained SMS records</button>':''}</div></details>`);
 }
};
function uiSignedCash(t){if(t.brokerage?.noncash&&Number(t.amount)===0)return 'Noncash';const a=state.accounts.find(a=>a.id===t.account_id);return `${Number(t.amount)>0?'<span class="amount-sign">+</span>':''}${cash(t.amount,a?.currency||'USD')}`;}
function uiTransactionRow(t){
 const a=state.accounts.find(a=>a.id===t.account_id),status=uiStatus(t),attention=needsReview(t),c=categoryInfo(t.category);
 return `<article class="activity-row ${selected.has(t.id)?'is-selected':''}" data-tx-row="${t.id}">
 <label class="row-check"><input type="checkbox" class="tx-select" value="${t.id}" ${selected.has(t.id)?'checked':''} aria-label="Select ${esc(t.description)}"></label>
 <button class="merchant-cell" data-action="edit" data-id="${t.id}" aria-label="Open transaction: ${esc(t.description)}"><span class="merchant-icon category-${esc(c.group?.id||'review')}">${categoryIcon(c)}</span><span><strong>${esc(t.description)}</strong>${t.brokerage?`<small>${esc([t.brokerage.symbol,t.brokerage.action].filter(Boolean).join(' · '))}</small>`:''}${t.note||t.bank_payee?`<small>${esc(t.note||t.bank_payee)}</small>`:''}<small class="compact-account">${esc(a?.name||'Unknown account')}</small>${t.source_changed?'<small class="correction-label">Bank correction · check updated details</small>':''}</span></button>
 ${state.receipt_lines?.[t.id]?`<button class="category-edit" data-rc="list" data-for="${esc(t.id)}">Receipt · ${state.receipt_lines[t.id].length===1?esc(state.receipt_lines[t.id][0].category):'Split'}</button>`:`<button class="category-edit" data-action="quick-category" data-id="${t.id}" aria-label="Assign category for ${esc(t.description)}">${categoryDisplay(t.category)}</button>`}
 <span class="activity-account">${bankBadge(a||{})}<span>${esc(a?.name)}${a?.hidden?'<small>Hidden account</small>':''}</span></span>
 <span class="activity-status ${attention?'needs-attention':t.status==='pending'?'is-pending':''}">${attention?icon('review'):t.status==='posted'?icon('check'):''}${esc(status)}</span>
 <button class="activity-amount ${Number(t.amount)>0?'positive':''}" data-action="edit" data-id="${t.id}" aria-label="Open amount and details for ${esc(t.description)}">${uiSignedCash(t)}${icon('arrow')}</button></article>`;
}
const activityCount=n=>`${n} transaction${n===1?'':'s'}`;
function emptyActivity(){
 if(search||categoryFilter||accountFilter)return '<div class="empty"><h2>No matches in this period</h2><p>Clear filters above or choose a different period.</p></div>';
 if(reviewOnly||activityMode==='pending')return `<div class="empty"><h2>${reviewOnly?'Nothing to review':'No pending transactions'}</h2><button class="secondary" data-ui-all>Show all activity</button></div>`;
 return $('#period').value==='all'?empty('No activity yet','Import a statement or add a transaction.','new-transaction','Add transaction'):empty('No activity in this period','Try a wider date range.','all-history','Show all history');
}
const openFilters=new Set();
const activitySizes=['100','200','300','all'];
let activitySize='100';
try{
 const saved=localStorage.getItem('maal.activitySize');
 if(activitySizes.includes(saved))activitySize=saved;
}catch{}
document.addEventListener('change',e=>{
 if(e.target.id!=='activity-page-size'||!activitySizes.includes(e.target.value))return;
 activitySize=e.target.value;
 try{localStorage.setItem('maal.activitySize',activitySize);}catch{}
 pageNumber=0;selected.clear();render();$('#activity-page-size')?.focus({preventScroll:true});
});
transactionsView=function(){
 const all=filteredTransactions(),size=activitySize==='all'?Math.max(1,all.length):Number(activitySize),maxPage=Math.max(0,Math.ceil(all.length/size)-1);pageNumber=Math.max(0,Math.min(pageNumber,maxPage));
 const list=all.slice(pageNumber*size,(pageNumber+1)*size),investment=page==='investments';
 const candidates=state.accounts.filter(a=>visibleAccount(a)&&(isInvestmentAccount(a)===investment||(investment&&state.transactions.some(t=>t.account_id===a.id&&investmentTransaction(t)))));
 let lastDate='',rows='';
 for(const t of list){if(lastDate!==t.date){lastDate=t.date;rows+=`<div class="activity-date">${new Intl.DateTimeFormat('en-US',{month:'long',day:'numeric',year:'numeric',timeZone:'UTC'}).format(new Date(t.date+'T12:00:00Z'))}</div>`;}rows+=uiTransactionRow(t);}
 const issueCount=visibleBankQueue();
 const filterCount=[accountFilter,categoryFilter,investment&&(reviewOnly||activityMode==='pending')].filter(Boolean).length;
 return `${!investment&&reviewOnly&&issueCount?`<div class="attention-strip">${icon('banks')}<span>${issueCount} bank records also need mapping or duplicate review.</span><button class="link-button" data-page="banks">Review bank issues ${icon('arrow')}</button></div>`:''}
 <section class="activity-workspace" tabindex="-1" aria-label="${investment?'Investment':'Everyday'} transactions"><div class="activity-tools">
 <label class="search-field">${icon('search')}<input id="search-transactions" type="search" value="${esc(search)}" placeholder="Search transactions" aria-label="Search transactions"></label>
 <button type="button" class="secondary filter-switch" aria-controls="activity-filters" aria-expanded="${openFilters.has(page)}" data-filter-switch>Filters${filterCount?' · '+filterCount:''}</button>
 <div id="activity-filters" class="activity-filters">
 <select id="transaction-account" aria-label="Filter by account"><option value="">All ${investment?'investment ':''}accounts</option>${candidates.map(a=>`<option value="${a.id}" ${accountFilter===a.id?'selected':''}>${esc(a.name)}</option>`).join('')}</select>
 <select id="transaction-category" aria-label="Filter by category">${categoryOptions()}</select>
 ${investment?`<select id="review-filter" aria-label="Review status"><option value="all">All activity</option><option value="review" ${reviewOnly?'selected':''}>Needs review</option><option value="pending" ${activityMode==='pending'?'selected':''}>Pending</option></select>`:''}
 </div>
 <details class="activity-options"><summary aria-label="Transaction options">Options</summary><div><a href="/api/export?scope=${reportScope}">Export ownership view (all dates)</a><button class="link-button" data-action="new-transaction">Add transaction manually</button><p>Charges and outflows are negative. Refunds are positive. Card payments are transfers, not additional spending.</p></div></details></div>
 <div class="selection-bar">${search||categoryFilter||accountFilter?'<button class="link-button reset-filters" data-ui-reset>Clear filters</button>':''}<label class="inline-check"><input id="select-page" type="checkbox" ${list.length&&list.every(t=>selected.has(t.id))?'checked':''} ${!list.length?'disabled':''}>Select page</label><span id="selection-count">${selected.size?selected.size+' selected':activityCount(all.length)}</span><button class="primary ${selected.size?'':'hidden'}" data-action="bulk" ${selected.size?'':'disabled'}>Assign category (${selected.size})</button><button class="link-button ${selected.size?'':'hidden'}" data-ui-clear-selection>Clear selection</button>
 <label class="activity-size">Rows<select id="activity-page-size" aria-label="Transactions per page">${activitySizes.map(v=>`<option value="${v}" ${activitySize===v?'selected':''}>${v==='all'?'All':v}</option>`).join('')}</select></label></div>
 <section id="quick-category-panel" aria-label="Assign categories"></section>
 <div class="activity-columns" aria-hidden="true"><span></span><span>Merchant / description</span><span>Category</span><span>Account</span><span>Status</span><span>Amount</span></div>
 <div class="activity-list">${rows||emptyActivity()}</div>
 <div class="pager ${maxPage?'':'hidden'}"><span>${all.length?`${pageNumber*size+1}–${Math.min((pageNumber+1)*size,all.length)} of ${all.length}`:'0'} transactions</span><div><button class="secondary" data-action="previous" ${pageNumber===0?'disabled':''}>Previous</button><span class="page-index">${pageNumber+1} / ${maxPage+1}</span><button class="secondary" data-action="next" ${pageNumber===maxPage?'disabled':''}>Next</button></div></div></section>`;
};
const uiBaseUpdateSelection=updateSelection;
updateSelection=function(){uiBaseUpdateSelection();const b=$('[data-action="bulk"]');if(b)b.textContent=`Assign category (${selected.size})`;const n=$('#selection-count');if(n)n.textContent=selected.size?`${selected.size} selected`:activityCount(filteredTransactions().length);document.querySelector('[data-ui-clear-selection]')?.classList.toggle('hidden',!selected.size);document.querySelectorAll('[data-tx-row]').forEach(r=>r.classList.toggle('is-selected',selected.has(r.dataset.txRow)));};

function uiAccountRow(a){
 const debt=a.type==='liability',balance=a.balance;
 const amount=balance?cash(debt?-Number(balance.amount):balance.amount,a.currency):'Add a balance';
 const date=balance?.date?'As of '+wealthDate(balance.date,true):'No balance recorded';
 const meta=[a.institution,label(a.bank_type||a.type),a.hidden?'Hidden':''].filter(Boolean).join(' · ');
 return `<button type="button" class="account-line" data-ui-account="${esc(a.id)}">
  <span class="account-identity">${bankBadge(a)}<span><strong>${esc(a.name)}</strong><small>${esc(meta)}</small></span></span>
  <span class="account-line-balance ${debt&&Number(balance?.amount)>0?'debt':''}"><strong>${amount}</strong>
   <small>${esc(date)}${balance&&a.stale?' · <b>Update needed</b>':''}</small></span>
  ${icon('arrow')}</button>`;
}
accountsView=function(){
 const managed=managementAccounts(),accounts=managed.filter(visibleAccount),archived=managed.filter(a=>a.archived&&inScope(a));
 const group=a=>isInvestmentAccount(a)?'Investments':a.bank_type==='credit'?'Credit cards':['checking','savings','debit'].includes(a.bank_type)?'Bank accounts':'Other assets & debts';
 const sections=['Bank accounts','Credit cards','Investments','Other assets & debts'].map(title=>{
  const list=accounts.filter(a=>group(a)===title);
  return list.length?`<section class="card account-section"><div class="card-head"><h2>${title}</h2><span class="account-count">${list.length} account${list.length===1?'':'s'}</span></div>${list.map(uiAccountRow).join('')}</section>`:'';
 }).join('');
 return `<div class="account-list">

 ${sections||empty('No visible accounts',managed.length?'Check your filters or restore an archived account.':'Connect a bank or add an account manually.')}
 ${archived.length?`<details class="card archived-setup"><summary>Archived setup accounts</summary><div class="card-body">
 ${archived.map(a=>`<div class="archive-line"><span>${esc(a.name)}</span><button class="secondary" data-ui-archive="${a.id}" data-archived="false">Restore</button><button class="link-button remove-setup" data-ui-delete="${a.id}">Delete</button></div>`).join('')}</div></details>`:''}</div>`;
};
function uiAccountDetail(id){
 const a=managementAccounts().find(a=>a.id===id);if(!a)return;
 const feed=state.simplefin?.accounts?.find(f=>state.simplefin.mapping?.[f.key]?.account_id===id);
 modal(a.name,`<div class="drawer-account-heading">${bankBadge(a)}<div><span>${esc(label(a.bank_type||a.type))}${a.type==='liability'&&a.balance?' · Liability balance':''}</span><strong>${a.balance?cash(a.balance.amount,a.currency):'Balance not recorded'}</strong><small>${a.balance?'As of '+wealthDate(a.balance.date,true)+' · '+esc(a.balance.simplefin_id&&['ira','brokerage'].includes(a.bank_type)?'SimpleFIN (provisional)':a.balance.source||'Recorded balance'):'Add a dated balance to include this account in net worth.'}</small></div></div><div class="detail-facts"><div><span>Institution</span><strong>${esc(a.institution)}</strong></div><div><span>Owner</span><strong>${esc(whoLabels[accountOwner(a)])}</strong></div><div><span>Connection</span><strong>${feed?'SimpleFIN · syncing':'Manual / statement history'}</strong></div><div><span>Daily visibility</span><strong>${a.hidden?'Hidden · excluded from views and totals':'Visible'}</strong></div></div><div class="account-detail-actions">${a.hidden?'<p class="help">Unhide this account to view its activity in other tabs. Syncing continues.</p>':`<button class="primary" data-ui-account-activity="${id}">View activity ${icon('arrow')}</button>`}<button class="secondary" data-action="balance" data-id="${id}">Record balance</button><button class="secondary" data-action="ws-owner" data-id="${id}">Edit account</button><button class="secondary" data-action="visibility" data-id="${id}">${a.hidden?'Show in daily views':'Hide from daily views'}</button>${!feed&&!state.transactions.some(t=>t.account_id===id)&&!(state.balances||[]).some(b=>b.account_id===id)?`<button class="secondary" data-ui-archive="${id}" data-archived="true">Archive unused account</button>`:''}${feed?`<button class="link-button" data-action="bank-map" data-id="${feed.key}">Review bank mapping</button>`:''}</div>`);
 $('#modal').classList.add('detail-drawer');
}
function uiAddAccount(){modal('Add an account',`<p class="help">Choose how you want to bring this account into Maal.</p><div class="setup-choices"><button class="setup-choice" data-ui-connect>${icon('banks')}<span><strong>Connect a bank</strong><small>Check SimpleFIN automatically about every 2 hours.</small></span>${icon('arrow')}</button><button class="setup-choice" data-action="account">${icon('accounts')}<span><strong>Add manually</strong><small>Bank account, credit card, investment or other asset.</small></span>${icon('arrow')}</button><button class="setup-choice" data-action="import">${icon('imports')}<span><strong>Import statements</strong><small>Bring in PDFs, spreadsheets or CSV history.</small></span>${icon('arrow')}</button></div>`);}
const uiBaseAccountModal=accountModal;
accountModal=function(){uiBaseAccountModal();const f=$('#account-form');f.elements.institution.placeholder='HSBC, Chase, Charles Schwab';f.querySelector('option[value=""]')?.setAttribute('selected','');};

// Keep the SimpleFIN implementation, moving legacy SMS out of the daily flow.
bankView=function(){return smsBaseBankView();};
const uiBaseBankMap=bankMapModal;
bankMapModal=function(key){
 uiBaseBankMap(key);const f=$('#bank-map-form'),feed=state.simplefin.accounts.find(a=>a.key===key),mapping=state.simplefin.mapping[key];
 if(!mapping){f.elements.account_id.insertAdjacentHTML('afterbegin','<option value="" selected disabled>Choose an existing account or create one</option>');f.elements.account_id.required=true;}
 f.elements.account_id.addEventListener('change',()=>uiBankDestination(f));
 f.elements.bank_type.addEventListener('change',()=>uiBankDestination(f));
 f.insertAdjacentHTML('afterbegin',`<div class="mapping-context">${bankBadge(feed)}<div><strong>${esc(feed.name)}</strong><small>${esc(feed.institution)} · ${mapping?'Already linked':'Choose where these records belong'}</small></div></div>`);
 uiBankDestination(f);
};
function uiBankDestination(f){
 const creating=f.elements.account_id.value==='__new__',name=f.elements.name;
 if(name){name.closest('.form-grid').classList.toggle('hidden',!creating);name.required=creating;name.disabled=!creating;}
 const a=state.accounts.find(a=>a.id===f.elements.account_id.value);
 if(a?.bank_type&&f.dataset.destination!==a.id)f.elements.bank_type.value=a.bank_type;
 f.dataset.destination=f.elements.account_id.value;
}
const uiBaseReviewGroups=reviewGroups;
reviewGroups=function(){return uiBaseReviewGroups().map(g=>({...g,rows:g.rows.filter(t=>groupIncludeInvestments||!investmentTransaction(t))})).filter(g=>g.rows.length);};
const uiBaseGroupedView=extraViews.review;
extraViews.review=function(){return `<div class="review-intro"><div class="review-intro-icon">${icon('review')}</div><div><h2>Review by merchant</h2><p>All dates · Preview each batch before saving.</p></div><label class="inline-check"><input type="checkbox" id="include-investment-groups" ${groupIncludeInvestments?'checked':''}>Include investments</label></div>`+uiBaseGroupedView().replace('All accounts, including investments',groupIncludeInvestments?'All accounts':'Everyday accounts');};
const uiBaseOpenReviewBatch=openReviewBatch;
openReviewBatch=function(key){uiBaseOpenReviewBatch(key);const f=$('#quick-category-form');if(!f)return;modal('Review merchant batch',f.outerHTML);$('#quick-category-panel').innerHTML='';$('#modal').classList.add('batch-drawer');renderBatchItems();uiEnhanceCategoryForm($('#quick-category-form'));};

function uiEnhanceCategoryForm(f){
 const picker=f.querySelector('.category-picker');if(!picker)return;
 picker.insertAdjacentHTML('beforebegin',`<label class="category-search-label">Find a category<input type="search" data-ui-category-search placeholder="Try coffee, groceries, education…" autocomplete="off"></label><div class="category-search-results" aria-live="polite"></div>`);
}
openQuickCategory=function(ids){
 if(!ids.length)return announce('Select a transaction first.',true);
 if(ids.length>500)return announce('Select up to 500 transactions at a time. Narrow your filters or choose fewer rows.',true);
 const t=ids.length===1?state.transactions.find(t=>t.id===ids[0]):null;
 modal(t?'Assign category':`Categorize ${ids.length} transactions`,`<form id="quick-category-form" data-ids="${esc(JSON.stringify(ids))}"><p class="category-context">${t?esc(t.description):'Choose one category for this selection.'}</p><div class="form-grid">${categoryFields(t?.category||'Uncategorized','keep')}</div><details class="classification-options"><summary>Accounting treatment & matching history</summary><label>Accounting kind<select name="kind"><option value="auto">Automatic from category & sign</option><option value="keep">Keep existing kinds</option>${options(state.kinds,'auto')}</select></label><p class="help">Expenses and refunds follow the sign. Choose Transfer, Investment or Loan principal explicitly for money movements.</p><label class="inline-check"><input name="harmonize" type="checkbox">Also apply to matching historical transactions</label><p class="help">Matches the full description, account and direction. Preview shows the affected count and any held records.</p>${state.ai?.enabled?'<p class="help">AI uses individual purchase corrections as examples. No new rules will be saved.</p>':`<label class="inline-check"><input name="remember" type="checkbox">Remember for future matching transactions</label>`}</details><div class="category-preview" aria-live="polite"></div><div class="form-actions"><button type="button" class="secondary" data-action="close">Cancel</button><button type="submit" class="primary">Preview changes</button></div></form>`);
 $('#modal').classList.add('category-dialog');uiEnhanceCategoryForm($('#quick-category-form'));
};

const uiBaseModal=modal;
modal=function(title,html){$('#modal').classList.remove('detail-drawer','batch-drawer','category-dialog');uiDiscardAction=null;uiBaseModal(title,html);$('#modal').scrollTop=0;};
const uiBaseTransactionModal=transactionModal;
let uiDrawerIds=[],uiDrawerSnapshot='',uiDiscardAction=null;
const uiFormSnapshot=f=>JSON.stringify([...new FormData(f)].filter(([k])=>!k.startsWith('ui_')));
transactionModal=function(id){
 uiBaseTransactionModal(id);if(!id)return;
 const t=state.transactions.find(t=>t.id===id),f=$('#transaction-form');if(!f||!t)return;
 const a=state.accounts.find(a=>a.id===t.account_id);
 $('#modal').classList.add('detail-drawer');$('#modal-title').textContent='Transaction details';
 uiDrawerIds=(page==='review'?reviewGroups().flatMap(g=>g.rows):['transactions','investments'].includes(page)?filteredTransactions():[t]).map(t=>t.id);
 if(!uiDrawerIds.includes(id))uiDrawerIds=[id];
 const at=uiDrawerIds.indexOf(id);
 f.querySelector(':scope > .help')?.remove();
 if(typeof receiptDrawer==='function')f.insertAdjacentHTML('afterbegin',receiptDrawer(t));
 f.insertAdjacentHTML('afterbegin',`<div class="transaction-hero"><span class="merchant-icon">${categoryIcon(categoryInfo(t.category))}</span><strong>${uiSignedCash(t)}</strong><h2>${esc(t.description)}</h2><p>${esc(a.name)} · ${wealthDate(t.date,true)}</p><span class="activity-status ${needsReview(t)?'needs-attention':''}">${esc(uiStatus(t))}</span></div>${uiTransactionTimes(t,true)}${uiReviewReason(t)?`<p class="attention-strip">${esc(uiReviewReason(t))}</p>`:''}<div class="drawer-navigation"><button type="button" class="secondary" data-ui-tx-step="-1" ${at<=0?'disabled':''}>← Previous</button><span>${at+1} of ${uiDrawerIds.length}</span><button type="button" class="secondary" data-ui-tx-step="1" ${at>=uiDrawerIds.length-1?'disabled':''}>Next →</button></div>`);
 const sources=t.sources||[],sourceNames=sources.map(s=>s.kind==='file'?((state.imports||[]).find(b=>b.id===s.import_id)?.filename||'Statement import'):s.kind==='bank'?'Bank connection':s.kind==='sms'?'Legacy SAB SMS':'Manual');
 f.querySelector('.form-actions').insertAdjacentHTML('beforebegin',`<details class="source-details"><summary>Original record & source</summary><p><strong>Original description</strong><br>${privateText(t.description)}</p><p>${esc([...new Set(sourceNames)].join(' · ')|| (t.simplefin_id?'Bank connection':t.import_id?'Statement import':'Manual entry'))}</p>${t.classification_source?`<p>Classification: ${esc(t.classification_source)}</p>`:''}${(state.audit||[]).filter(e=>e.id===id).slice(-5).reverse().map(e=>`<small>${esc(e.at)} · ${esc(label(e.action))}</small>`).join('')}</details>`);
 uiEnhanceCategoryForm(f);uiDrawerSnapshot=uiFormSnapshot(f);
};
function uiGuardDiscard(action){
 const f=$('#transaction-form');
 if(!f||!f.dataset.id||uiFormSnapshot(f)===uiDrawerSnapshot)return action();
 uiDiscardAction=action;
 if(!$('#discard-changes'))$('#modal-content').insertAdjacentHTML('afterbegin',`<div id="discard-changes" role="alert" class="warning"><strong>You have unsaved changes.</strong><p>Keep editing, or discard these changes before leaving.</p><div class="section-actions"><button class="secondary" data-ui-keep>Keep editing</button><button class="danger" data-ui-discard>Discard changes</button></div></div>`);
 $('#modal').scrollTop=0;document.querySelector('[data-ui-keep]')?.focus();
}
function requestDialogClose(){uiGuardDiscard(closeModal);}
$('#modal').addEventListener('cancel',e=>{e.preventDefault();requestDialogClose();});
$('#modal').addEventListener('close',()=>{uiDiscardAction=null;});

function monthlyCashFlow(){
 const view=payView(totals);
 const rows=view.monthly.slice().reverse();
 const fmt=new Intl.DateTimeFormat('en-US',{month:'short',year:'numeric',timeZone:'UTC'});
 const monthRow=m=>{
  const net=(Math.round(Number(m.income)*100)-Math.round(Number(m.spending)*100))/100;
  return `<div class="flow-row"><strong>${fmt.format(new Date(m.month+'-01T12:00:00Z'))}</strong><span>${cash(m.income)}</span><span>${cash(m.spending)}</span><strong class="${net<0?'outflow':'positive'}">${cash(net)}</strong></div>`;
 };
 const estimated=view.estimate&&includePay;
 const large=[view.cash_flow,view.income,totals.spending].some(n=>Math.abs(Number(n))>=1e6);
 return `<section class="card report-cash"><div class="card-head"><h2>Monthly cash flow</h2></div>
  <dl class="flow-metrics${large?' large-values':''}">
   <div class="flow-net"><dt>${estimated?'Estimated cash flow':'Net cash flow'}</dt>
    <dd class="${Number(view.cash_flow)<0?'outflow':'positive'}">${cash(view.cash_flow)}</dd></div>
   <div><dt>${estimated?'Estimated income':'Income'}</dt><dd>${cash(view.income)}</dd></div>
   <div><dt>Net spending</dt><dd>${cash(totals.spending)}</dd></div>
  </dl>
  <div class="card-body">${payControls(view)}
  ${rows.length?'<div class="flow-row subtle"><span>Month</span><span>Income</span><span>Net spending</span><span>Cash flow</span></div>':''}
  ${rows.slice(0,6).map(monthRow).join('')||'<p>No classified activity in this period.</p>'}
  ${rows.length>6?`<details class="older-months"><summary>Earlier months (${rows.length-6})</summary>${rows.slice(6).map(monthRow).join('')}</details>`:''}
 </div></section>`;
}
extraViews.reports=()=>{
 const tools=`<details class="report-tools"><summary>Review tools</summary><div class="section-actions">
  <button class="secondary" data-page="statements">Statements &amp; benefits</button>
  <button class="secondary" data-page="historyReview">History review</button></div></details>`;
 return `${totals.spending_partial?'<p class="warning">Some historical amounts are unavailable. Reported totals are partial.</p>':''}
  <div class="report-lead">
   <div class="report-column">${monthlyCashFlow()}${exploreSpending()}</div>
   <div class="report-column">${reviewQualityView(tools)}${exploreAccountPanels()}</div>
  </div>`;
};

document.addEventListener('click',async e=>{
 const detail=e.target.closest('[data-view-category]');
 if(detail){openActivity('transactions',{category:detail.dataset.viewCategory});return;}
 const filterSwitch=e.target.closest('[data-filter-switch]');
 if(filterSwitch){
  if(openFilters.has(page))openFilters.delete(page);else openFilters.add(page);
  filterSwitch.setAttribute('aria-expanded',String(openFilters.has(page)));
  return;
 }
 const menu=$('.activity-options[open]');
 if(menu?.open&&!menu.contains(e.target))menu.open=false;
 const tab=e.target.closest('[data-ui-tab]');
 if(tab){const id=tab.dataset.uiTab;if(['all','attention','pending'].includes(id)){if(page!=='transactions'){openActivity('transactions',{review:id==='attention',mode:id==='pending'?'pending':'all'});return;}activityMode=id==='pending'?'pending':'all';reviewOnly=id==='attention';pageNumber=0;selected.clear();clearTimeout(searchTimer);render();}else setPage(id==='merchants'?'review':id==='transfers'?'matching':id);return;}
 if(e.target.closest('[data-ui-reset]')){
  clearTimeout(searchTimer);search='';accountFilter='';categoryFilter='';pageNumber=0;selected.clear();render();$('#search-transactions')?.focus();return;
 }
 if(e.target.closest('[data-ui-all]')){resetActivity();render();return;}
 if(e.target.closest('[data-ui-clear-selection]')){selected.clear();render();}
 if(e.target.closest('[data-ui-more]')){const side=document.querySelector('.sidebar'),expanded=side.classList.toggle('expanded');$('#nav-toggle').setAttribute('aria-expanded',String(expanded));e.target.closest('button').setAttribute('aria-expanded',String(expanded));if(expanded){side.scrollTop=0;$('#main-nav [data-page=settings]')?.focus({preventScroll:true});}}
 if(e.target.closest('[data-ui-add-account]'))uiAddAccount();
 if(e.target.closest('[data-ui-connect]')){closeModal();setPage('banks');if(!state.simplefin?.connected)bankConnectModal();}
 const remove=e.target.closest('[data-ui-delete]');
 if(remove){
  const account=managementAccounts().find(a=>a.archived&&a.id===remove.dataset.uiDelete);
  if(account)modal('Delete archived account?',`<p>Permanently remove <strong>${esc(account.name)}</strong> and any disconnected phone mapping? This cannot be undone.</p>
   <div class="form-actions"><button class="secondary" data-action="close">Cancel</button><button class="primary remove-confirm" data-ui-delete-confirm="${esc(account.id)}">Delete account</button></div>`);
  return;
 }
 const confirmed=e.target.closest('[data-ui-delete-confirm]');
 if(confirmed){
  confirmed.disabled=true;
  try{await api('/api/accounts/'+confirmed.dataset.uiDeleteConfirm+'/delete','POST',{confirm:true});closeModal();await refresh();announce('Archived account deleted.');}
  catch(error){confirmed.disabled=false;formError(error);}
  return;
 }
 const archived=e.target.closest('[data-ui-archive]');if(archived){try{await api('/api/accounts/'+archived.dataset.uiArchive+'/archive','PATCH',{archived:archived.dataset.archived==='true'});closeModal();await refresh();announce(archived.dataset.archived==='true'?'Unused account archived; no financial records removed.':'Account restored. Add a dated balance to include it in net worth.');}catch(error){formError(error);}return;}
 const account=e.target.closest('[data-ui-account]');if(account)uiAccountDetail(account.dataset.uiAccount);
 const activity=e.target.closest('[data-ui-account-activity]');if(activity){const a=state.accounts.find(a=>a.id===activity.dataset.uiAccountActivity);if(!reportAccount(a))return;closeModal();openActivity(isInvestmentAccount(a)?'investments':'transactions',{account:a.id});}
 const step=e.target.closest('[data-ui-tx-step]');if(step){const id=$('#transaction-form')?.dataset.id,next=uiDrawerIds[uiDrawerIds.indexOf(id)+Number(step.dataset.uiTxStep)];if(next)uiGuardDiscard(()=>transactionModal(next));}
 if(e.target.closest('[data-ui-keep]')){$('#discard-changes')?.remove();uiDiscardAction=null;}
 if(e.target.closest('[data-ui-discard]')){const action=uiDiscardAction;uiDiscardAction=null;$('#discard-changes')?.remove();action?.();}
 const cat=e.target.closest('[data-ui-category]');if(cat){const f=cat.closest('form'),c=categoryInfo(cat.dataset.uiCategory),group=f.querySelector('[data-category-group]');if(!group)return;group.value=c.group.id;group.dispatchEvent(new Event('change',{bubbles:true}));f.elements.category.value=c.id;f.elements.category.dispatchEvent(new Event('change',{bubbles:true}));const input=f.querySelector('[data-ui-category-search]');input.value='';f.querySelector('.category-search-results').innerHTML='';f.elements.category.focus();}
 if(e.target.closest('[data-ui-sms]')){modal('Retained SAB records',smsView());$('#modal').classList.add('batch-drawer');}
});
document.addEventListener('input',e=>{
 if(!e.target.matches('[data-ui-category-search]'))return;
 const f=e.target.closest('form'),query=e.target.value.trim().toLowerCase(),allowed=new Set([...f.querySelector('[data-category-group]').options].map(o=>o.value));
 f.querySelector('.category-search-results').innerHTML=!query?'':(state.category_groups||[]).filter(g=>allowed.has(g.id)).flatMap(g=>g.children.map(c=>({...c,group:g}))).filter(c=>(c.name+' '+c.group.name).toLowerCase().includes(query)).slice(0,15).map(c=>`<button type="button" data-ui-category="${esc(c.id)}">${categoryIcon(c)}<span>${esc(c.name)}${c.name===c.group.name?'':`<small>${esc(c.group.name)}</small>`}</span></button>`).join('')||'<p class="help">No matching categories. Try another name or choose a group below.</p>';
});
document.addEventListener('change',e=>{if(e.target.id==='include-investment-groups'){groupIncludeInvestments=e.target.checked;accountFilter='';pageNumber=0;render();}});

document.addEventListener('change',e=>{
 if(e.target.id!=='transaction-category')return;
 clearTimeout(searchTimer);categoryFilter=e.target.value;pageNumber=0;selected.clear();render();
 $('#transaction-category')?.focus({preventScroll:true});
});
document.addEventListener('click',e=>{
 if(!e.target.closest('.sidebar,[data-ui-more]')&&$('.sidebar.expanded'))closeNavigation(true);
 if(!e.target.closest('.activity-options'))document.querySelectorAll('.activity-options[open]').forEach(d=>d.open=false);
});
document.addEventListener('keydown',e=>{
 if(e.isComposing)return;
 if(e.target.matches?.('[data-ui-category-search]')){
  const results=e.target.closest('form').querySelector('.category-search-results');
  if(e.key==='Enter'||e.key==='ArrowDown'){
   e.preventDefault();
   const first=results.querySelector('button');
   if(e.key==='Enter'&&first&&!first.nextElementSibling)first.click();
   else first?.focus();
   return;
  }
  if(e.key==='Escape'&&e.target.value){e.preventDefault();e.target.value='';results.innerHTML='';return;}
 }
 if(e.key!=='Escape'||$('#modal').open)return;
 if($('.sidebar.expanded'))closeNavigation(true);
 const options=$('.activity-options[open]');
 if(options){options.open=false;options.querySelector('summary').focus();}
});

function uiHomeSyncStatus(){
 const sf=state?.simplefin;
 if(!sf?.connected)return 'SimpleFIN not connected';
 if(!sf.last_success)return sf.last_error?'SimpleFIN needs attention · not synced yet':'SimpleFIN not synced yet';
 const when=new Intl.DateTimeFormat('en-US',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short',timeZone:uiTimeZone()}).format(new Date(sf.last_success*1000));
 return `SimpleFIN updated ${when}${sf.last_error?' · latest fetch failed':''}`;
}
function uiTimeZone(){
 const saved=typeof viewPreferences==='undefined'?null:viewPreferences.timeZone;
 return ['America/New_York','UTC'].includes(saved)?saved:'America/New_York';
}
function uiTimeZoneControl(){return `<label>View times in<select name="ui_time_zone" data-time-zone><option value="America/New_York" ${uiTimeZone()==='America/New_York'?'selected':''}>Eastern Time (EST / EDT)</option><option value="UTC" ${uiTimeZone()==='UTC'?'selected':''}>UTC</option></select></label>`;}
function transactionTimeSettings(){return `<section class="card"><div class="card-head"><h2>Display</h2></div><div class="card-body">${uiTimeZoneControl()}<div class="settings-row"><span>Financial amounts</span><button class="secondary privacy-toggle" data-action="toggle-amounts" aria-pressed="${amountsHidden}">${amountsHidden?'Show amounts':'Hide amounts'}</button></div><p class="help">Saved in this browser. Ledger dates and reports stay unchanged.</p></div></section>`;}
function uiFormatSourceTime(value){
 // Require an explicit zone. A date-only value must never turn into a made-up time.
 if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(value)||Number.isNaN(Date.parse(value)))return null;
 return new Intl.DateTimeFormat('en-US',{dateStyle:'medium',timeStyle:'long',timeZone:uiTimeZone()}).format(new Date(value));
}
function uiTransactionTimes(t,compact=false){
 const sources=t.sources?.length?t.sources:[{kind:t.simplefin_id?'bank':t.import_id?'file':'manual',snapshot:t}];
 const times=field=>[...new Set(sources.map(s=>uiFormatSourceTime(s.latest?.[field]??s.snapshot?.[field])).filter(Boolean))];
 const occurred=times('occurred_at'),posted=times('posted_at');
 const values=items=>items.length?items.map(esc).join('<br>'):'Time unavailable';
 const panel=`<section class="transaction-times" aria-label="Transaction timing">${uiTimeZoneControl()}<div class="detail-facts"><div><span>Occurred</span><strong>${values(occurred)}</strong></div><div><span>Posted</span><strong>${values(posted)}</strong></div></div><p class="help">${occurred.length||posted.length?'Times supplied by the source, displayed in your selected timezone. Banks may use a default time for date-only records. Posting time is separate from purchase time.':'The source has not supplied a time. A future bank sync may fill this in; date-only statements cannot.'}</p></section>`;
 if(compact&&!occurred.length&&!posted.length){
  return `<details class="missing-times"><summary>Transaction times unavailable</summary>${panel}</details>`;
 }
 return panel;
}
