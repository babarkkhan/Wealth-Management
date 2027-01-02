'use strict';
pageLabels.review=['WORK THROUGH THE BACKLOG','Grouped review','Categorize merchant and description batches across all history.'];
iconPaths.review=iconPaths.transactions;
let groupReviewDraft=null;
function reviewGroups(){
 const accounts=new Map(state.accounts.map(a=>[a.id,a]));
 const rows=new Map(state.transactions.map(t=>[t.id,t]));
 return (state.review_groups||[]).filter(g=>reportAccount(accounts.get(g.account_id))&&(!accountFilter||g.account_id===accountFilter)).map(g=>({...g,rows:g.ids.map(id=>rows.get(id)).filter(Boolean)})).filter(g=>g.rows.length&&(`${g.label} ${accountName(g.account_id)} ${g.rows.map(t=>`${t.description} ${t.bank_payee||''} ${t.bank_memo||''}`).join(' ')}`).toLowerCase().includes(search.toLowerCase()));
}
function groupedReviewView(){
 const groups=reviewGroups(),maxPage=Math.max(0,Math.ceil(groups.length/20)-1);pageNumber=Math.min(pageNumber,maxPage);
 const count=groups.reduce((n,g)=>n+g.rows.length,0);
 return `<div class="filters"><input id="search-transactions" type="search" value="${esc(search)}" placeholder="Find a merchant or description" aria-label="Find a review batch"><select id="transaction-account" aria-label="Filter batches by account"><option value="">All accounts, including investments</option>${state.accounts.filter(a=>reportAccount(a)&&(typeof groupIncludeInvestments==='undefined'||groupIncludeInvestments||!isInvestmentAccount(a))).map(a=>`<option value="${a.id}" ${accountFilter===a.id?'selected':''}>${esc(a.name)}</option>`).join('')}</select></div><p class="section-note">${count} transaction${count===1?'':'s'} · ${groups.length} batch${groups.length===1?'':'es'}${search||accountFilter?' · <button class="link-button" data-ui-reset>Clear filters</button>':''}</p><section id="quick-category-panel" aria-label="Classify a description batch"></section><section class="review-batches">${groups.slice(pageNumber*20,(pageNumber+1)*20).map(g=>{
  const a=state.accounts.find(a=>a.id===g.account_id),held=g.rows.filter(t=>t.source_changed).length,dates=g.rows.map(t=>t.date).sort();
  const cents=g.rows.reduce((n,t)=>n+Math.abs(Math.round(Number(t.amount)*100)),0);
  return `<article class="review-batch"><div><h2>${esc(g.label)}</h2><p class="subtle">${esc(a.name)} · ${esc(g.direction)}${a.hidden?' · Hidden account':''}</p><p class="subtle">${dates[0]}${dates[0]!==dates.at(-1)?' – '+dates.at(-1):''}${held?` · ${held} bank correction${held===1?'':'s'} held for individual review`:''}</p></div><div class="batch-totals"><strong>${g.rows.length} transaction${g.rows.length===1?'':'s'}</strong><span>${cash(cents/100,a.currency)} ${esc(g.direction.toLowerCase())}</span></div><button class="secondary" data-review-batch="${g.key}">Review batch</button></article>`;
 }).join('')||empty(search||accountFilter?'No matching batches':'No batches need review',search||accountFilter?'Clear filters to see other merchants.':'')}<div class="pager ${maxPage?'':'hidden'}"><span>Page ${pageNumber+1} of ${maxPage+1}</span><div><button class="link-button" data-action="previous" ${pageNumber===0?'disabled':''}>Previous</button><button class="link-button" data-action="next" ${pageNumber===maxPage?'disabled':''}>Next</button></div></div></section>`;
}
extraViews.review=groupedReviewView;
function openReviewBatch(key){
 const group=reviewGroups().find(g=>g.key===key);if(!group)return;
 const rows=[...group.rows].sort((a,b)=>b.date.localeCompare(a.date));
 groupReviewDraft={key,rows,chosen:new Set(rows.filter(t=>!t.source_changed).map(t=>t.id)),itemPage:0};
 const ids=[...groupReviewDraft.chosen],panel=$('#quick-category-panel');
 panel.innerHTML=`<form id="quick-category-form" class="card quick-category" data-group-key="${key}" data-batch-total="${rows.length}" data-ids="${esc(JSON.stringify(ids))}"><div class="card-head"><h2>Classify this batch</h2><button class="link-button" type="button" data-action="close-category">Close</button></div><div class="card-body"><p><strong>${esc(group.label)}</strong><br>${esc(accountName(group.account_id))} · ${esc(group.direction)}</p><p class="help">Only selected entries in this batch will change. Uncheck entries with a different purpose. Previously categorized history stays unchanged. Bank corrections require individual Review.</p><details class="batch-inspection"><summary>Inspect transactions · <span id="batch-selected-count">${ids.length}</span> selected</summary><div id="batch-items"></div></details><div class="form-grid">${categoryFields('Uncategorized','keep')}<label>Accounting kind<select name="kind"><option value="auto">Automatic from category & sign</option>${options(state.kinds,'auto')}</select></label></div><p class="help">Spending: outflows become expenses, inflows become refunds. Income categories become income. For investment accounts or money movements, choose Investment, Transfer or Loan principal explicitly.</p>${state.ai?.enabled?'<p class="help">AI uses individual purchase corrections as examples. No new rules will be saved.</p>':`<label class="inline-check"><input name="remember" type="checkbox">Remember these exact descriptions for future transactions on this account</label><p class="help">Future rules use each full original description and direction, not the shortened batch label.</p>`}<div class="category-preview" aria-live="polite"></div><div class="form-actions"><button type="submit" class="primary" ${!ids.length?'disabled':''}>Preview changes</button></div></div></form>`;
 renderBatchItems();panel.scrollIntoView({block:'start',behavior:'smooth'});
}
function renderBatchItems(){
 const d=groupReviewDraft,host=$('#batch-items');if(!d||!host)return;
 const maxPage=Math.max(0,Math.ceil(d.rows.length/50)-1);d.itemPage=Math.min(d.itemPage,maxPage);
 host.innerHTML=d.rows.slice(d.itemPage*50,(d.itemPage+1)*50).map(t=>`<div class="batch-item"><label class="inline-check"><input type="checkbox" data-batch-row="${t.id}" ${d.chosen.has(t.id)?'checked':''} ${t.source_changed?'disabled':''}><span>${t.date} · ${cash(t.amount,state.accounts.find(a=>a.id===t.account_id).currency)}<span class="batch-description">${privateText(t.description)}</span></span></label>${t.source_changed?`<button type="button" class="link-button" data-action="edit" data-id="${t.id}">Review bank correction</button>`:''}</div>`).join('')+`<div class="pager"><span>Items ${d.itemPage*50+1}–${Math.min((d.itemPage+1)*50,d.rows.length)} of ${d.rows.length}</span><div><button type="button" class="link-button" data-batch-items="previous" ${d.itemPage===0?'disabled':''}>Previous items</button><button type="button" class="link-button" data-batch-items="next" ${d.itemPage===maxPage?'disabled':''}>Next items</button></div></div>`;
}
document.addEventListener('click',e=>{
 const batch=e.target.closest('[data-review-batch]');if(batch){openReviewBatch(batch.dataset.reviewBatch);return;}
 const items=e.target.closest('[data-batch-items]');if(items&&groupReviewDraft){groupReviewDraft.itemPage+=items.dataset.batchItems==='next'?1:-1;renderBatchItems();}
});
document.addEventListener('change',e=>{
 const id=e.target.dataset?.batchRow;if(!id||!groupReviewDraft)return;
 const t=groupReviewDraft.rows.find(t=>t.id===id);if(!t||t.source_changed)return;
 if(e.target.checked)groupReviewDraft.chosen.add(id);else groupReviewDraft.chosen.delete(id);
 const f=$('#quick-category-form');f.dataset.ids=JSON.stringify([...groupReviewDraft.chosen]);
 $('#batch-selected-count').textContent=groupReviewDraft.chosen.size;
 f.querySelector('[type="submit"]').disabled=!groupReviewDraft.chosen.size;
});
