'use strict';
pageLabels.banks=['READ-ONLY BANK FEEDS','Bank connections','Link each account once. New records and balances update automatically; review only exceptions.'];
const bankTime = value => value ? new Date(value*1000).toLocaleString() : 'Not yet';
let bankQueue = null;
const bankTypes={checking:'Account / Checking',savings:'Account / Savings',debit:'Card / Debit',credit:'Card / Credit',brokerage:'Investment / Brokerage',ira:'Investment / IRA'};
function bankTypeOptions(value){return '<option value="">Choose account / card / investment type</option>'+Object.entries(bankTypes).map(([key,name])=>`<option value="${key}" ${key===value?'selected':''}>${name}</option>`).join('');}
function bankMappingBanner(mapping){
 const account=mapping&&state.accounts.find(x=>x.id===mapping.account_id);
 return `<div class="bank-mapping-banner ${mapping?'mapped':'unmapped'}"><strong>${mapping?'✓ Mapped':'○ Not mapped'}</strong><span>${esc(bankTypes[account?.bank_type]||'Type not set')}</span></div>`;
}
function bankConnectionGroups(){
 const groups=[{title:'Accounts',types:['checking','savings'],accounts:[]},{title:'Cards',types:['debit','credit'],accounts:[]},{title:'Investments',types:['brokerage','ira'],accounts:[]},{title:'Type not set',types:[],accounts:[]}];
 for(const feed of state.simplefin.accounts){
  const assigned=state.simplefin.mapping[feed.key];
  if(assigned&&accountHidden(assigned.account_id))continue;
  if(reportScope!=='household'&&(!assigned||!inScope(state.accounts.find(a=>a.id===assigned.account_id))))continue;
  const mapping=state.simplefin.mapping[feed.key];
  const type=mapping&&state.accounts.find(a=>a.id===mapping.account_id)?.bank_type;
  (groups.find(group=>group.types.includes(type))||groups[3]).accounts.push(feed);
 }
 for(const group of groups)group.accounts.sort((a,b)=>a.name.localeCompare(b.name,'en',{numeric:true,sensitivity:'base'}));
 return groups.filter(group=>group.accounts.length);
}
function bankConnectionCard(a){const mapping=state.simplefin.mapping[a.key];return `<article class="account-card bank-account ${mapping?'is-mapped':'is-unmapped'}">${bankMappingBanner(mapping)}<h3>${esc(mapping?accountName(mapping.account_id):a.name)}</h3><p class="subtle">${esc(a.institution)}</p><p>Provider balance: <strong>${a.currency==='USD'?cash(a.balance):'Unavailable'}</strong><br>As of ${esc(a.balance_date)} (UTC)</p><p>${mapping?`Mapped to ${esc(accountName(mapping.account_id))}${accountHidden(mapping.account_id)?' · Hidden from daily views; syncing continues':''}`:'Not mapped — transactions wait until you choose a destination.'}</p>${mapping?`<button class="secondary" data-action="ws-owner" data-id="${mapping.account_id}">Edit account</button>`:''}${a.currency==='USD'?`<button class="secondary" data-action="bank-map" data-id="${a.key}">${mapping?'Review mapping':'Create / link account'}</button>`:'<p class="warning">This feed is unsupported.</p>'}</article>`;}
function bankView(){
 const sf={...state.simplefin,queued:visibleBankQueue()};
 if(state.demo)return `<section class="card">${empty('Bank connections are disabled in this demo','Use your protected Maal workspace to link a real SimpleFIN account.')}</section>`;
 return `<section class="card"><div class="card-head"><div><h2>SimpleFIN Bridge</h2><p>${sf.connected?'Connected · fetching about every 2 hours':'Your bank connection is not set up yet'}</p></div><span class="pill">Read-only</span></div><div class="card-body">
 ${!sf.connected?`<ol><li><a href="https://bridge.simplefin.org/simplefin/create" target="_blank" rel="noopener noreferrer">Open SimpleFIN</a> and connect your banks.</li><li>Create an app connection for Maal and copy its Setup Token.</li><li>Paste that token here. Never paste your bank password or token into chat.</li></ol><button class="primary" data-action="bank-connect">Paste Setup Token</button>`:
 `<p>Last successful fetch: ${esc(bankTime(sf.last_success))}</p><p>${sf.automatic?'Automatic import on · Mapped accounts update after each fetch.':'Automatic import off · Enable it to import mapped records after each fetch.'}</p><div class="section-actions"><button class="primary" data-action="bank-sync">Fetch now</button>${!sf.automatic?'<button class="primary" data-action="bank-automatic">Enable automatic import</button>':''}<button class="secondary" data-action="bank-queue">Review exceptions (${Math.max(0,sf.queued-(sf.unmapped||0))})</button></div><details class="connection-details"><summary>Sync limits & connection settings</summary><p class="subtle">Last attempt: ${esc(bankTime(sf.last_attempt))}</p><p class="subtle">Manual fetches have a one-hour cooldown. All fetches share a 20-request rolling daily cap. SimpleFIN is intended for daily bank updates; fetching more often does not guarantee newer data. The feed requests the most recent 45 days; use Import files for older history. Pending transactions are excluded.</p><button class="secondary" data-action="bank-disconnect">Disconnect</button></details>`}
 ${sf.last_error?`<div class="warning">${esc(sf.last_error)}</div>`:''}
 ${sf.last_warning?`<div class="warning">Provider advisory: ${esc(sf.last_warning)} The returned data was fetched successfully.</div>`:''}
 ${sf.history_gap?'<div class="warning">A gap between successful fetches exceeded the history window. Use Import files to reconcile the missing period.</div>':''}
 ${sf.unmapped?`<div class="warning">${sf.unmapped} records belong to accounts not yet mapped. Use Create / link below; each real account needs its own destination.</div>`:''}<p class="subtle">SimpleFIN and its connectivity provider process the account data you authorize. Maal cannot send payments or change your bank instructions.</p></div></section>
 <div class="section-actions"><p class="section-note">Match each feed to a Maal account. Verify debt signs before saving.</p><button class="secondary" data-action="account">Add Maal account</button></div>
 ${bankConnectionGroups().map(group=>`<section class="bank-group" aria-label="${esc(group.title)}"><div class="bank-group-heading"><h2>${esc(group.title)}</h2><span class="pill">${group.accounts.length}</span></div><div class="account-grid">${group.accounts.map(bankConnectionCard).join('')}</div></section>`).join('')}
 ${sf.ignored?`<p class="subtle">${sf.ignored} dismissed feed records retained for duplicate prevention.</p>`:''}`;
}
function bankConnectModal(){modal('Connect SimpleFIN',`<form id="bank-connect-form"><p>Paste the one-use Setup Token from SimpleFIN. Connecting enables read-only fetching about every 2 hours. The credential is encrypted on the server and never returned to your browser.</p><label>Setup Token<input name="token" type="password" autocomplete="off" spellcheck="false" maxlength="6000" required></label>${formFooter('Connect SimpleFIN')}</form>`);}
function bankMapModal(key){
 const a=state.simplefin.accounts.find(x=>x.key===key),mapping=state.simplefin.mapping[key];
 const used=new Set(Object.values(state.simplefin.mapping).map(m=>m.account_id));
 const compatible=state.accounts.filter(x=>x.currency===a.currency&&(mapping?x.id===mapping.account_id:!used.has(x.id)));
 const card=/card|sapphire/i.test(a.name);
 const linked=mapping&&state.accounts.find(x=>x.id===mapping.account_id);
 modal(`Link ${a.name}`,`<form id="bank-map-form" data-key="${key}"><p>Provider balance: <strong>${a.currency==='USD'?cash(a.balance):'Unavailable'}</strong> as of ${esc(a.balance_date)}. Each real checking, card or investment account needs a separate Maal account.</p><label>Destination<select name="account_id">${compatible.map(x=>`<option value="${x.id}">${esc(x.name)} · ${esc(x.type)}</option>`).join('')}${mapping?'':'<option value="__new__">Create a new Maal account from this feed</option>'}</select></label>${mapping?'':`<div class="form-grid"><label>New account name<input name="name" value="${esc(a.name)}" maxlength="200" required></label></div>`}<label>Account / card / investment type<select name="bank_type" required>${bankTypeOptions(linked?.bank_type)}</select></label><label>Balance sign<select name="balance_sign"><option value="1" ${mapping?.balance_sign===1?'selected':''}>Keep provider sign (assets / positive debt)</option><option value="-1" ${mapping?.balance_sign===-1||(!mapping&&card&&Number(a.balance)<0)?'selected':''}>Reverse negative card debt to positive debt owed</option></select></label><p class="help">The selected type is saved on the linked Maal account. New credit-card accounts are liabilities; all other choices are assets. Maal subtracts positive debt owed from net worth. Transactions retain their original bank signs.</p><label class="inline-check"><input name="hidden" type="checkbox" ${mapping&&accountHidden(mapping.account_id)?'checked':''}>Hide from views and totals; keep syncing</label><label class="inline-check"><input type="checkbox" required>I checked the account, type and balance sign</label>${formFooter('Save link and process records')}</form>`);
}
async function bankReviewModal(){
 const [,queue]=await Promise.all([refresh(),api('/api/simplefin/queue')]);
 bankQueue=queue;
 if(bankQueue.revision!==state.revision)throw new Error('Records changed. Open the queue again.');
 bankQueue.rows=bankQueue.rows.filter(transactionInScope);bankQueue.total=bankQueue.rows.length;
 if(!bankQueue.rows.length){announce(state.simplefin.unmapped?'No mapped exceptions. Link the remaining accounts below.':'No bank exceptions need review. Automatic updates continue.');return;}
 modal('Resolve bank exceptions',`<form id="bank-review-form"><p>${bankQueue.total} mapped exceptions; showing up to 500. Exact statement overlaps need checking. Distinct bank IDs in the same feed import separately, including identical same-day purchases. Possible duplicates start unchecked.</p><div class="preview-table"><table><thead><tr><th>Select</th><th>Date</th><th>Description / account</th><th>Amount</th></tr></thead><tbody>${bankQueue.rows.map(t=>`<tr><td><input class="bank-select" type="checkbox" value="${t.source_id}" ${t.possible_duplicate?'':'checked'} aria-label="Select ${esc(t.description)}"></td><td>${esc(t.date)}</td><td>${esc(t.description)}<small>${esc(accountName(t.account_id))}${t.issue?' · '+esc(t.issue):''}</small>${transactionDetails(t)}${(t.duplicate_candidates||[]).some(c=>state.transactions.some(x=>x.id===c.id))?`<label>Existing ledger entry<select class="bank-link" data-source="${t.source_id}"><option value="">Choose a match for Link action</option>${t.duplicate_candidates.filter(c=>state.transactions.some(x=>x.id===c.id)).map(c=>`<option value="${c.id}">${esc(c.date)} · ${esc(c.description)}</option>`).join('')}</select></label>`:''}</td><td>${privateText(t.amount)}</td></tr>`).join('')}</tbody></table></div><label>Action for selected rows<select name="action"><option value="link">Link to the selected existing ledger entry</option><option value="import">Keep as a separate transaction</option><option value="dismiss">Skip confirmed duplicates / unwanted rows</option></select></label><label class="inline-check"><input name="allow_duplicates" type="checkbox">Selected overlaps are separate real transactions (required to keep them)</label><label class="inline-check"><input type="checkbox" required>I checked the dates, signs and selected rows.</label><p class="help">Only keep a possible duplicate when it is a separate real transaction. Dismissed records remain excluded on later fetches unless their source data changes.</p>${formFooter('Apply to selected rows')}</form>`);
}
document.addEventListener('click',async e=>{
 const el=e.target.closest('[data-action]');if(!el||!el.dataset.action.startsWith('bank-'))return;
 try{
  if(el.dataset.action==='bank-connect')bankConnectModal();
  if(el.dataset.action==='bank-automatic'){const r=await api('/api/simplefin/automatic','POST',{});await refresh();announce(`Automatic import enabled; ${r.result} existing records processed. Check unmapped accounts and classification exceptions next.`);}
  if(el.dataset.action==='bank-map')bankMapModal(el.dataset.id);
  if(el.dataset.action==='bank-queue')await bankReviewModal();
  if(el.dataset.action==='bank-sync'){
   el.disabled=true;announce('Fetching posted transactions and balances…');
   try{await api('/api/simplefin/sync','POST',{});announce('Fetch complete. Mapped new records were processed automatically; check any exceptions.');}
   finally{await refresh();}
  }
  if(el.dataset.action==='bank-disconnect')modal('Disconnect SimpleFIN?',`<form id="bank-disconnect-form"><p>This stops Maal fetching. Existing records, mappings and review history remain. Revoke Maal’s app token in SimpleFIN as well to invalidate it at the provider.</p>${formFooter('Disconnect from Maal')}</form>`);
 }catch(err){announce(err.message,true);}finally{el.disabled=false;}
});
document.addEventListener('submit',async e=>{
 const f=e.target;if(!f.id.startsWith('bank-'))return;e.preventDefault();
 const button=f.querySelector('[type="submit"]');button.disabled=true;
 const values=Object.fromEntries(new FormData(f));
 try{
  if(f.id==='bank-connect-form'){
   f.elements.token.value='';await api('/api/simplefin/connect','POST',{token:values.token});values.token='';await refresh();await api('/api/simplefin/automatic','POST',{});
   announce('SimpleFIN connected. Fetch accounts now, or wait for the next automatic fetch.');
  }else if(f.id==='bank-map-form'){
   await api('/api/simplefin/map','POST',{key:f.dataset.key,account_id:values.account_id,balance_sign:Number(values.balance_sign),create_account:values.account_id==='__new__',name:values.name,type:values.bank_type==='credit'?'liability':'asset',bank_type:values.bank_type,hidden:values.hidden==='on'});announce('Account mapped and balance recorded.');
  }else if(f.id==='bank-review-form'){
   const ids=[...f.querySelectorAll('.bank-select:checked')].map(x=>x.value);
   await api('/api/simplefin/review','POST',{ids,action:values.action,links:Object.fromEntries([...f.querySelectorAll('.bank-link')].filter(x=>x.value).map(x=>[x.dataset.source,x.value])),allow_duplicates:values.allow_duplicates==='on'});
   announce(values.action==='link'?`Linked ${ids.length} bank sources without adding ledger entries.`:values.action==='import'?`Imported ${ids.length} records. Classify their kinds under Transactions.`:`Dismissed ${ids.length} records.`);
  }else if(f.id==='bank-disconnect-form'){
   await api('/api/simplefin/disconnect','POST',{});announce('Fetching stopped. Revoke the app token in SimpleFIN to complete disconnection.');
  }
  closeModal();await refresh();
 }catch(err){
  await refresh().catch(()=>{});
  if(f.id==='bank-review-form'||f.id==='bank-map-form'){closeModal();announce(err.message+' Open the review again before saving.',true);}
  else formError(err);
 }finally{values.token='';button.disabled=false;}
});
