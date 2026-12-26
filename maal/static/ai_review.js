'use strict';
pageLabels.aiReview=['TRANSACTIONS','AI review','See AI eligibility, offsetting investments, refunds and prior decisions.'];
iconPaths.aiReview='M12 2l2.7 7.3L22 12l-7.3 2.7L12 22l-2.7-7.3L2 12l7.3-2.7z';
const ar={tab:'refunds',key:'',pending:'',cache:null,start:0,decisions:new Map(),busy:false};
const arKey=()=>reportScope+':'+state.revision;
const arSize=12;

async function arLoad(){
 const key=arKey();
 if(ar.pending===key)return;
 ar.pending=key;
 try{
  const cache=await api('/api/ai/review?scope='+reportScope);
  if(key!==arKey())return;
  if(cache.revision!==state.revision)throw new Error('Ledger updated. Refresh to load the latest entries.');
  ar.cache=cache;
 }catch(e){if(key===arKey())ar.cache={error:e.message};}
 finally{
  if(ar.pending===key)ar.pending='';
  if(key===arKey()){
   ar.key=key;ar.decisions=new Map((ar.cache.decisions||[]).map(d=>[d.id,d]));ar.start=0;
   if(page==='aiReview')render();
  }
 }
}

function arEntry(t){
 if(!t)return '<p>Entry no longer available</p>';
 return `<div class="ar-entry"><div><button type="button" class="link-button" data-action="edit" data-id="${esc(t.id)}">${esc(t.description)}</button>
 <small>${esc(accountName(t.account_id))} · ${esc(t.date)} · ${esc(t.category)}</small></div>
 <strong>${cash(t.amount)}</strong></div>`;
}

function arEvidence(c){
 if(!c)return '';
 const a=c.activity||{},parts=[];
 if(a.prior_purchases)parts.push(a.prior_purchases+' prior purchases');
 if(a.same_price)parts.push(a.same_price+' at this price');
 if(a.prior_refunds)parts.push(a.prior_refunds+' prior refunds');
 if(c.preference)parts.push('Household default · '+c.preference);
 if(c.archived_hint)parts.push('Archive hint · '+c.archived_hint);
 for(const [cat,n] of Object.entries(c.confirmed||{}))parts.push(n+' confirmed · '+cat);
 return parts.length?`<small>${esc(parts.join(' · '))}</small>`:'';
}

function arPage(){
 const table=new Map(state.transactions.filter(transactionInScope).map(t=>[t.id,t]));
 const rows=ar.cache[ar.tab];
 const slice=rows.slice(ar.start,ar.start+arSize);
 const entry=id=>arEntry(table.get(id));
 if(ar.tab==='eligibility')return `<p>Unclassified entries in this view. Maal checks up to 24 entries every two hours. Open any entry to classify it yourself.</p>
 <div class="card ar-card">${slice.map(r=>`<div class="ar-history">${entry(r.id)}<div>${r.route?`<strong>${esc(label(r.route))}</strong>`:''}<small>${esc(r.reason)}</small></div></div>`).join('')||'<p class="card-body">No unclassified entries in this view.</p>'}</div>`;
 if(ar.tab==='offsets')return `<p>Opposite amounts in the same investment account, security and day. Each bank entry stays separate. A zero total alone cannot confirm a reinvestment.</p>
 ${slice.map(r=>{
  const side=credit=>r.ids.filter(id=>(Number(table.get(id)?.amount)>0)===credit);
  const sum=r.ids.reduce((n,id)=>n+Math.round(Number(table.get(id)?.amount)*100),0)/100;
  return `<section class="card ar-card"><div class="card-head"><div><h2>${esc(r.security)}</h2><small>${esc(r.date)} · ${r.reviewed?'Classified':r.complete?'Check both sides':'Ambiguous group'}</small></div><span class="pill">Net ${cash(sum)}</span></div>
  <div class="card-body ar-compare"><div><h3>Money out</h3>${side(false).map(entry).join('')}</div><div><h3>Money in</h3>${side(true).map(entry).join('')}</div></div></section>`;
 }).join('')||'<p>No offsetting investment activity found.</p>'}`;
 if(ar.tab==='refunds')return `<p>Exact totals on the same account and merchant within 90 days. Check the entries before matching. Purchases stay in place and credits reduce spending in the original category.</p>
 ${slice.map((r,i)=>`<section class="card ar-card"><div class="card-head"><h2>${esc(r.category)}</h2><span class="pill">Net ${cash(0)}</span></div>
 <div class="card-body ar-compare"><div><h3>Purchases · ${cash(r.amount)}</h3>${r.purchases.map(entry).join('')}</div>
 <div><h3>Credits · ${cash(r.amount)}</h3>${r.credits.map(entry).join('')}</div></div>
 <div class="card-body"><button class="primary" data-ar-match="${i+ar.start}">Match ${r.credits.length===1?'refund':r.credits.length+' refunds'}</button></div></section>`).join('')||'<p>No unambiguous full refunds to match.</p>'}`;
 if(ar.tab==='memory')return `<p>Individual corrections teach Maal which categories you use on each account. Open an entry to correct it. Conflicting examples go to review.</p>
 ${slice.map(m=>`<details class="card ar-card"><summary>${esc(m.merchant)} · ${esc(accountName(m.account))} · ${Object.keys(m.counts).length>1?'Conflicting examples':esc(Object.keys(m.counts)[0])} (${m.ids.length})</summary>
 <div class="card-body">${m.ids.map(entry).join('')}</div></details>`).join('')||'<p>No confirmed examples in this view yet.</p>'}`;
 if(ar.tab==='applied')return `<p>Matched refunds and confirmed history. Undo restores the original classifications together if the entries are unchanged.</p>
 ${slice.map(m=>`<section class="card ar-card"><div class="card-head"><h2>${m.purchases.length?'Matched refund':m.ids.length>1?'Confirmed group · '+m.ids.length:'Confirmed category'}</h2><button class="secondary" data-ar-undo="${esc(m.group)}">Undo</button></div>
 <div class="card-body">${m.purchases.concat(m.ids).map(entry).join('')}</div></section>`).join('')||'<p>No reviews saved yet.</p>'}`;
 if(ar.tab==='recurring'){
  const pending=slice.filter(r=>!ar.decisions.has(r.id));
  const count=rows.reduce((n,r)=>n+r.ids.length,0);
  const available=slice.some(r=>ar.decisions.get(r.id)?.category===r.category);
  return `<p>${count} purchases in History already match your household defaults. Preview sends one cleaned merchant and its category evidence and count per group to OpenAI. Approving a group clears those reviews and keeps every category and amount in place.</p>
   ${pending.length?`<button class="primary" data-ar-preview ${ar.busy||!state.ai?.enabled?'disabled':''}>Preview ${pending.length} ${pending.length===1?'group':'groups'} with AI</button>`:''}
   ${slice.map(r=>{
    const d=ar.decisions.get(r.id),ok=d?.category===r.category;
    return `<section class="card ar-card"><div class="ar-history">
     <div><strong>${esc(r.merchant)} · ${r.ids.length} purchases</strong>
     <small>${esc(accountName(r.account))} · ${esc(table.get(r.ids.at(-1))?.date)} – ${esc(table.get(r.ids[0])?.date)}</small></div>
     <div>${ok?`<label class="inline-check"><input type="checkbox" data-ar-choice="${esc(r.id)}">Keep ${esc(r.category)}</label><small>AI agrees · ${esc(d.reason)}</small>`:
      `<strong>${esc(r.category)}</strong><small>${d?'Check individually in History · '+esc(d.reason):'Awaiting preview'}</small>`}</div>
     </div><details><summary>Inspect purchases</summary><div class="card-body ar-members">${r.ids.map(entry).join('')}</div></details></section>`;
   }).join('')||'<p>No matching groups to confirm.</p>'}
   ${available?'<button class="primary" data-ar-apply disabled>Confirm selected groups</button>':''}`;
 }
 const pending=slice.filter(r=>!ar.decisions.has(r.id));
 const hasChoices=slice.some(r=>ar.decisions.get(r.id)?.category&&ar.decisions.get(r.id).category!=='Review');
 return `<p>Review held purchases, broad categories, retired rules and conflicts with your corrections. Preview sends cleaned merchants and related counts for this page to OpenAI using your project credits. Nothing changes until you select and confirm.</p>
 <div class="ar-tools">${pending.length?`<button class="primary" data-ar-preview ${ar.busy||!state.ai?.enabled?'disabled':''}>${ar.busy?'Analyzing…':'Preview '+pending.length+' with AI'}</button>`:''}
 ${!state.ai?.enabled?'<button class="secondary" data-page="settings">Connect AI in Settings</button>':''}</div>
 <div class="card ar-card">${slice.map(r=>{
  const t=table.get(r.id),d=ar.decisions.get(r.id);
  if(!t)return '';
  return `<div class="ar-history"><div><small>${esc(r.reason)}</small>${arEntry(t)}</div>
  <div>${!d?'<span class="subtle">Awaiting preview</span>':d.category==='Review'?`<strong>Manual review</strong> · ${esc(d.reason)}`:
  `<label class="inline-check"><input type="checkbox" data-ar-choice="${esc(r.id)}">${t.category===d.category?'Confirm '+esc(d.category):esc(t.category)+' → '+esc(d.category)}</label><small>${esc(d.reason)}</small>`}
  ${arEvidence(d?.context)}</div></div>`;
 }).join('')||'<p class="card-body">No flagged purchases in this view.</p>'}</div>
 ${hasChoices?'<button class="primary" data-ar-apply disabled>Apply selected</button>':''}`;
}

extraViews.aiReview=()=>{
 if(arKey()!==ar.key){
  Promise.resolve().then(arLoad);
  return '<p role="status">Checking your transactions…</p>';
 }
 if(ar.cache.error)return `<p role="alert">${esc(ar.cache.error)}</p><button class="secondary" data-ar-refresh>Refresh</button>`;
 const tabs={...(ar.cache.eligibility?{eligibility:'AI queue',offsets:'Investment offsets'}:{}),refunds:'Refunds',history:'History',...(ar.cache.recurring?.length?{recurring:'Recurring'}:{}),memory:'Merchant memory',applied:'Applied'};
 if(!tabs[ar.tab])ar.tab='history';
 const count=ar.cache[ar.tab].length;
 return `<div class="ar-tools">${Object.entries(tabs).map(([id,title])=>`<button class="${id===ar.tab?'primary':'secondary'}" aria-pressed="${id===ar.tab}" data-ar-tab="${id}">${title} · ${ar.cache[id].length}</button>`).join('')}</div>
 <div class="ar-body">${arPage()}</div>${count>arSize?`<div class="ar-tools"><button class="secondary" data-ar-step="-1" ${ar.start?'':'disabled'}>Back</button><span>${ar.start+1}–${Math.min(count,ar.start+arSize)} of ${count}</span><button class="secondary" data-ar-step="1" ${ar.start+arSize>=count?'disabled':''}>Next</button></div>`:''}`;
};

document.addEventListener('change',e=>{
 if(!e.target.hasAttribute?.('data-ar-choice'))return;
 const n=document.querySelectorAll('[data-ar-choice]:checked').length,btn=$('[data-ar-apply]');
 btn.disabled=!n;btn.textContent='Apply selected ('+n+')';
});
document.addEventListener('click',async e=>{
 const b=e.target.closest('[data-ar-tab],[data-ar-step],[data-ar-match],[data-ar-preview],[data-ar-apply],[data-ar-undo],[data-ar-refresh]');
 if(!b||ar.busy||ar.key!==arKey())return;
 const action=b.dataset;
 if(action.arTab){ar.tab=action.arTab;ar.start=0;render();return;}
 if(action.arStep){ar.start+=Number(action.arStep)*arSize;render();return;}
 if(amountsHidden&&action.arRefresh===undefined){announce('Show amounts to review these transactions.',true);return;}
 const key=arKey(),params={scope:reportScope,revision:state.revision};
 ar.busy=true;b.disabled=true;
 try{
  if(action.arRefresh!==undefined){ar.key='';await refresh();return;}
  if(action.arPreview!==undefined){
   b.textContent='Analyzing…';
   const ids=ar.cache[ar.tab].slice(ar.start,ar.start+arSize).map(r=>r.id).filter(i=>!ar.decisions.has(i));
   const response=await api('/api/ai/review/preview','POST',{...params,ids,mode:ar.tab});
   if(arKey()===key)for(const d of response.decisions)ar.decisions.set(d.id,d);
   return;
  }
  if(action.arUndo){
   if(!window.confirm('Restore the previous classifications for this review?'))return;
   await api('/api/ai/review/undo','POST',{...params,group:action.arUndo});
  }else{
   if(action.arMatch!==undefined){
    const r=ar.cache.refunds[Number(action.arMatch)];
    if(!window.confirm('Record the selected credits as refunds under '+r.category+'?'))return;
    params.refunds=[r];
   }else{
    params.decisions=Array.from(document.querySelectorAll('[data-ar-choice]:checked'),el=>ar.decisions.get(el.dataset.arChoice));
    const question=ar.tab==='recurring'
     ?'Keep the current categories for '+params.decisions.reduce((n,d)=>n+ar.cache.recurring.find(r=>r.id===d.id).ids.length,0)+' purchases and mark them reviewed?'
     :'Confirm '+params.decisions.length+' selected classifications as examples for future purchases?';
    if(!params.decisions.length||!window.confirm(question))return;
   }
   await api('/api/ai/review/apply','POST',params);
  }
  await refresh();announce(action.arUndo?'Original classifications restored.':'Saved. See Applied to undo.');
 }catch(error){announce(error.message,true);}
 finally{ar.busy=false;b.disabled=false;if(page==='aiReview'&&arKey()===key)render();}
});
