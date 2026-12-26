'use strict';
function aiLog(limit){
 const a=state.ai;if(!a||state.demo)return '';
 const when=t=>t?logTime(new Date(t*1000)):'Pending';
 const rows=state.transactions.filter(t=>t.ai_decision&&transactionInScope(t)).sort((x,y)=>y.ai_decision.at-x.ai_decision.at);
 const changes=rows.slice(0,limit).map(t=>{
  const d=t.ai_decision,active=t.classification_source==='Maal AI · OpenAI'&&t.category===d.category&&t.kind===(d.kind||'expense')&&!t.source_changed;
  const status=d.undone?'Undone':active?(d.kind==='refund'?'Refund · ':'')+d.category:t.kind==='unresolved'?'Needs review':'Updated since AI review';
  return `<div class="row ai-item"><div><button type="button" class="link-button" data-action="edit" data-id="${esc(t.id)}">${esc(t.description)}</button><div class="help">${esc(accountName(t.account_id))} · ${esc(t.date)} · ${esc(status)}${d.kind==='refund'&&d.confirmed?' · '+Object.values(d.confirmed).reduce((a,b)=>a+b,0)+' prior refunds':''}${d.route?' · '+esc(label(d.route)):''}${d.evidence?' · '+esc(d.evidence):''}${d.preference?' &middot; Household default &middot; '+esc(d.preference):''}${d.archived_hint?' &middot; Archive hint &middot; '+esc(d.archived_hint):''}${d.reason?' &middot; '+esc(d.reason):''}</div></div>${active?`<button class="secondary" data-ai-undo="${esc(t.id)}">${d.group?'Undo group ('+Number(d.group_size)+')':'Undo'}</button>`:''}</div>`;
 }).join('');
 return `<section class="card ai-card"><div class="card-head"><h2>AI activity · ${rows.length}</h2><button class="link-button" data-page="aiReview">AI review</button></div>
 <div class="card-body">${a.enabled?`<p>Last check ${when(a.last)} · ${a.applied} applied · ${a.held} held for review<br>Next check ${when(a.next)}</p>`:'<p>AI categorization is off.</p>'}
 ${a.error?`<p class="warning" role="status">${esc(a.error)}</p>`:''}
 <div class="ai-log">${changes||'<p>No AI activity in this view.</p>'}</div>
 ${rows.length>limit?'<button class="link-button" data-log-more>Show more AI activity</button>':''}</div></section>`;
}

function aiPanel(){
 const a=state.ai;if(!a||state.demo)return '';
 return `<section class="card ai-card"><div class="card-head"><h2>AI categorization</h2><strong class="set-status">${a.enabled&&a.configured?'On · Every 2 hours':'Off'}</strong></div>
 <div class="card-body"><strong>OpenAI</strong>
 ${a.enabled?`<p>Maal checks investments, offsetting entries, PayPal merchants, purchases and eligible refunds. Ambiguous entries stay in review.</p>
 <p class="subtle">${a.last?'Last check · '+logTime(new Date(a.last*1000))+' · '+a.applied+' applied · '+a.held+' held':'First check pending'}</p>
 ${a.error?'<p role="status" class="warning">Check the latest run in Logs.</p>':''}`:
 '<p>Connect your OpenAI project to categorize new purchases every two hours.</p>'}
 <div class="section-actions">${a.enabled&&a.configured?'<button class="primary" data-ai-run>Run now</button><button class="secondary" data-ai-queue>AI queue</button>':''}<button class="${a.enabled?'secondary':'primary'}" data-ai-connect>${a.enabled?'Replace API key':'Connect OpenAI'}</button>
 ${a.enabled?'<button class="link-button" data-ai-restore>Stop AI and restore rules</button>':''}</div>
 ${a.enabled?`<details><summary>Merchant preferences & rules</summary><p>Brokerage and IRA activity uses the Investments category only. Matched offsets are checked together. PayPal purchases use the underlying merchant when available.</p><p>Refunds need consistent prior decisions on the same card. Review uncertain items before applying them.</p><p>${a.archived} previous rules saved. Rule creation is paused.</p><button class="link-button" data-page="aiReview">Review refunds & history</button></details>`:''}</div></section>`;
}
document.addEventListener('click',async e=>{
 const el=e.target.closest('[data-ai-queue],[data-ai-connect],[data-ai-run],[data-ai-refresh],[data-ai-restore],[data-ai-undo]');
 if(!el)return;
 if(el.hasAttribute('data-ai-queue')){ar.tab='eligibility';ar.start=0;setPage('aiReview');return;}
 if(el.hasAttribute('data-ai-connect')){
  modal('Connect OpenAI',`<form id="ai-setup"><p>Every two hours, Maal checks up to 24 eligible entries and sends cleaned merchant or security labels, direction, category evidence and related activity counts to OpenAI. Names may still occur in a merchant label. No balances, amounts, notes or account IDs are included.</p>
 <p>OpenAI uses your API organization's credits and billing. Maal checks the key with a sample merchant before enabling automatic categorization. Uncertain items stay in review.</p>
 <label>Project API key<input id="ai-secret" type="password" name="key" autocomplete="new-password" maxlength="500" required></label>
 <p class="help">Encrypted on your Maal server. This key is excluded from ledger downloads.</p>
 ${formFooter('Verify and enable')}</form>`);return;
 }
 el.disabled=true;
 try{
  if(el.hasAttribute('data-ai-run')){
   el.textContent='Checking…';
   const result=await api('/api/ai/run','POST',{});
   await refresh();
   announce(result.error||(`AI check complete · ${result.applied} applied · ${result.held} held`),!!result.error);
   return;
  }
  if(el.hasAttribute('data-ai-restore')){
   if(!window.confirm('Stop AI and restore the previous rules? The saved rules will become active again. Existing transactions stay as they are.'))return;
   await api('/api/ai/restore','POST',{});
  }
  if(el.dataset.aiUndo)await api('/api/ai/undo','POST',{id:el.dataset.aiUndo});
  await refresh();
 }catch(error){announce(error.message,true);}finally{el.disabled=false;if(el.hasAttribute('data-ai-run'))el.textContent='Run now';}
});
document.addEventListener('submit',async e=>{
 const f=e.target;if(f.id!=='ai-setup')return;
 e.preventDefault();
 const submit=f.querySelector('[type="submit"]'),field=f.querySelector('#ai-secret');
 if(submit.disabled)return;
 submit.disabled=true;submit.textContent='Verifying…';
 const key=field.value.trim();field.value='';
 try{
  await api('/api/ai/connect','POST',{key});
  if(f.isConnected)closeModal();
  await refresh();announce('AI is on. Check AI activity for results.');
 }catch(error){formError(error);}finally{submit.disabled=false;submit.textContent='Verify and enable';}
});
