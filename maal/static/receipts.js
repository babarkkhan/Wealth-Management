'use strict';
function receiptEntry(){
 const n=state.receipt_review_count;
 return reportScope==='household'?`<button type="button" class="quality-row" data-rc="list"><span>Amazon receipts</span><strong>${n?n+' to review':'View'}</strong>${icon('arrow')}</button>`:'';
}
function receiptSettings(){
 return '<section class="card"><div class="card-head"><h2>Amazon receipts</h2><button class="link-button" data-rc="settings">Manage Gmail</button></div></section>';
}
function receiptDrawer(t){
 const lines=state.receipt_lines?.[t.id];
 if(!lines&&!(/\b(?:amazon|amzn)\b/i.test(t.description+' '+(t.bank_payee||''))&&t.status==='posted'))return '';
 if(!transactionInScope(t))return '';
 return `<section class="rc-drawer"><button type="button" class="link-button" data-rc="list" data-for="${esc(t.id)}">${lines?'Review receipt allocation':'Find Amazon receipt'}</button>
 ${(lines||[]).map(i=>`<div class="rc-row"><span>${privateText(i.title)}<small>${esc(i.category)}</small></span><b>${cash(i.amount)}</b></div>`).join('')}</section>`;
}

(()=>{
 let data,bank,notice='',target='';
 const action=(key,label,id='',style='secondary')=>`<button type="button" class="${style}" data-rc="${key}" data-key="${esc(id)}">${esc(label)}</button>`;
 const money=r=>r.total?cash(r.total/100,r.currency):'No total';
 const title=r=>r.items.map(i=>i.title).join(' · ')||(r.hint?'Subject · '+r.hint:'Order '+r.order.slice(-4));
 const status=()=>data.sync.error||(!data.sync.connected?'Gmail disconnected':data.sync.processing?'Checking Gmail…':data.sync.last?'Synced '+new Date(data.sync.last*1000).toLocaleString():'Waiting for first sync');
 const back=()=>action('list','← Receipts','','link-button');
 function show(name,html){
   modal(name,`<div class="rc">${notice?'<p class="rc-notice" role="status">'+esc(notice)+'</p>':''}${html}</div>`);
   notice='';$('#modal').scrollTop=0;
 }
 async function load(){
   data=await api('/api/receipts');
   if(data.revision!==state.revision){await refresh();data=await api('/api/receipts');}
   bank=new Map(state.transactions.filter(transactionInScope).map(t=>[t.id,t]));
 }
 function list(){
   const entries=data.transactions.map(k=>bank.get(k)).filter(Boolean);
   const matched=entries.filter(t=>data.links[t.id]&&!data.links[t.id].stale);
   const purchases=entries.filter(t=>t.kind==='expense');
   const gross=arr=>arr.reduce((n,t)=>n+Math.round(-Number(t.amount)*100),0)/100;
   const covered=gross(matched.filter(t=>t.kind==='expense'));
   const offers=data.offers.filter(r=>!target||r.candidates.includes(target));
   const review=offers.filter(r=>!r.waiting),waiting=offers.filter(r=>r.waiting);
   const offerRow=r=>`<div class="rc-row"><span>${privateText(title(r))}<small>${esc(r.date)} · ${esc(r.kind)} · ${money(r)}</small><small>${esc(r.reason)}</small></span>${action('review',r.waiting?'View':'Review',r.id)}</div>`;
   const linked=entries.filter(t=>data.links[t.id]&&(!target||target===t.id)).sort((a,b)=>b.date.localeCompare(a.date));
   const needsCheck=t=>data.links[t.id].stale||data.links[t.id].cancelled||data.links[t.id].changed;
   const flagged=linked.filter(needsCheck),resolved=linked.filter(t=>!needsCheck(t));
   const unmatched=entries.filter(t=>!data.links[t.id]).sort((a,b)=>b.date.localeCompare(a.date));
   const linkRow=t=>{
     const l=data.links[t.id],r=l.receipt;
     return `<div class="rc-row"><span>${privateText(title(r))}<small>${esc(t.date)} · ${l.stale?'Posting changed · check':l.cancelled?'Check cancellation':l.changed?'Shipment changed':l.automatic?'Automatic':'Confirmed'} · ${cash(t.amount)}</small></span>${action('linked','Details',t.id)}</div>`;
   };
   show('Amazon receipts',`
    <div class="rc-tools">${action('import','Import emails','','primary')}${action('settings','Gmail settings')}${data.sync.connected?action('sync','Sync now'):''}</div>
    <small>${esc(status())}${data.sync.more?' · More history queued':''}</small>
    <div class="rc-summary"><span>Net spending<b>${cash(gross(entries))}</b></span><span>Purchases linked<b>${cash(covered)}</b></span><span>Coverage<b>${gross(purchases)?Math.round(100*covered/gross(purchases))+'%':'—'}</b></span></div>
    <small>All visible USD history · Coverage uses purchases before refunds</small>
    ${target&&bank.has(target)?`<p class="rc-notice">${esc(bank.get(target).date)} · ${cash(bank.get(target).amount)} ${action('all','Show all','','link-button')}</p>`:''}
    <h3>${review.length+flagged.length?'Needs review · '+(review.length+flagged.length):'Nothing needs review'}</h3>
    ${flagged.map(linkRow).join('')}${review.map(offerRow).join('')}
    ${waiting.length?`<details ${target?'open':''}><summary>Waiting for sync · ${waiting.length}</summary>${waiting.map(offerRow).join('')}</details>`:''}
    <details ${target&&resolved.length?'open':''}><summary>Linked orders · ${resolved.length}</summary>${resolved.map(linkRow).join('')}</details>
    <details><summary>Unmatched bank entries · ${unmatched.length}</summary>${unmatched.map(t=>`<div class="rc-row"><span>${esc(t.date)} · ${esc(accountName(t.account_id))}<small>${privateText(t.description)}</small></span>${cash(t.amount)}</div>`).join('')}</details>
    <details><summary>Excluded · ${data.ignored.length} ignored · ${data.cancelled} cancellations</summary>${data.ignored.map(r=>`<div class="rc-row">${privateText(title(r))}${action('ignore','Restore',r.id)}</div>`).join('')}</details>`);
 }
 function settings(){
   const s=data.settings,c=data.sync;
   show('Gmail settings',`${back()}<h3>Amazon receipts</h3>
    <small>${esc(status())} · ${c.skipped} skipped</small>
    <form id="rc-options"><label>Trusted forwarder<input type="email" name="sender" placeholder="Optional for direct Amazon mail" value="${esc(s.sender||'')}"></label>
    <label>Exact recipient line from the receipt<input name="recipient" placeholder="First name - CITY, ST" value="${esc(s.recipient||'')}"></label>
    <label>Second delivery location (optional)<input name="second_recipient" placeholder="Same name - OTHER CITY, ST" value="${esc(s.second_recipient||'')}" maxlength="120"></label>
    <label>Payment account<select name="account"><option value="">Review only</option>${state.accounts.filter(a=>reportAccount(a)&&a.currency==='USD').map(a=>`<option value="${esc(a.id)}" ${s.account===a.id?'selected':''}>${esc(a.name)}</option>`).join('')}</select></label>
    <label>Automatic matching<select name="mode">
    <option value="off">Review every receipt</option>
    <option value="items" ${s.auto&&!s.extended?'selected':''}>Itemized shipments only</option>
    <option value="extended" ${s.auto&&s.extended?'selected':''}>Clear orders, shipments and full refunds</option></select></label>
    <p class="help">Only unique, exact matches on this account qualify. Clear orders can use a recognized product type from the email subject.</p>
    <p class="help">Save these before connecting. Changes to the sender or recipient leave existing receipts for review.</p>
    <button class="primary" type="submit">Save settings</button></form>
    <h3>Read-only Gmail connection</h3>
    <p>Create the label <b>Wealth/Amazon</b> and apply it to order and shipping emails. Maal checks it every 15 minutes. Google grants mailbox-wide read permission.</p>
    ${c.connected?'<div class="rc-tools">'+action('sync','Sync now')+' '+(c.skipped?action('retry','Retry skipped'):'')+action('recheck','Recheck label')+action('disconnect','Disconnect')+'</div>':''}
    <details><summary>${c.connected?'Replace Google client':'Connect with a Google web client'}</summary>
    ${c.connected?'<p>Choose the same Gmail account. The current connection stays active until the replacement is verified.</p>':''}
    <p class="help">Enable the Gmail API for your own OAuth web client. Add this exact redirect URI</p><code>${esc(c.callback)}</code>
    <form id="rc-connect" autocomplete="off"><label>Client ID<input name="client" required></label><label>Client secret<input name="secret" type="password" required></label>
    <button type="submit" class="primary">Choose Gmail account</button></form></details>`);
 }
 function importer(){
   show('Import Amazon emails',`${back()}
    <form id="rc-import"><label class="rc-drop">Drop .eml files here or choose files<input type="file" multiple accept=".eml,message/rfc822"></label>
    <label>Or paste a forwarded message<textarea rows="6" placeholder="Include From, Date, Subject, order number and products."></textarea></label>
    <small>Order, shipment, cancellation or refund · up to 24 at once. Pasted receipts always require review.</small>
    <button type="submit" class="primary">Check receipts</button></form>`);
   const zone=$('.rc-drop');
   zone.ondragover=e=>{e.preventDefault();e.stopPropagation();};
   zone.ondrop=e=>{e.preventDefault();e.stopPropagation();zone.querySelector('input').files=e.dataTransfer.files;};
 }
 const source=r=>`<p>${esc(r.kind)} · ${esc(r.date)} · ${money(r)}<br>${privateText(r.order)} ${r.message?`<a href="https://mail.google.com/mail/?authuser=&view=om&th=${encodeURIComponent(r.message)}" target="_blank" rel="noreferrer">Email</a>`:''}</p>`;
 function linked(id){
   const l=data.links[id],r=l.receipt;
   show('Linked receipt',`${back()}${source(r)}
    ${l.stale?'<p class="warning">This posting changed. Maal is using its bank category.</p>':''}
    ${l.cancelled?'<p class="warning">Cancellation received. Check this allocation against the posted charge.</p>':''}
    ${l.changed?'<p class="warning">The shipment differs from this order. Check the allocation and unlink it if needed.</p>':''}
    ${l.rows.map(row=>`<div class="rc-row"><span>${privateText(row.title)}<small>${esc(row.category)}</small></span>${cash(row.amount)}</div>`).join('')}
    <p class="help">Unlink to revise all allocations for this receipt. Original bank categories return immediately.</p>${action('unlink','Unlink receipt',id)}`);
 }
 function review(id){
   const r=data.offers.find(x=>x.id===id);
   const choices=r.candidates.filter(k=>bank.has(k));
   const preferred=target&&choices.includes(target)?target:r.matches.length===1?r.matches[0]:'';
   const base=r.items.reduce((n,i)=>n+(i.unit||0)*i.qty,0);
   const adjustment=r.total&&base?r.total-base:0;
   const option=(k,selected)=>{
     const t=bank.get(k);
     return `<option value="${esc(k)}" ${selected===k?'selected':''}>${esc(t.date)} · ${esc(accountName(t.account_id))} · ${amountsHidden?'••••':esc(t.amount)} ${r.matches.includes(k)?'✓':''}</option>`;
   };
   show('Review receipt',`${back()}${source(r)}<b>${esc(r.reason)}</b>
    ${r.hint?`<p>From the subject · ${privateText(r.hint)}. This email has no itemized prices.</p>`:''}
    ${adjustment?`<p class="help">Net adjustment of ${cash(adjustment/100,r.currency)} distributed by item value. Check taxes, discounts and gift cards.</p>`:''}
    ${!choices.length?'<p>No eligible posted bank record nearby. Keep this receipt for a later sync.</p>':''}
    <form id="rc-allocate" data-event="${id}"><div id="rc-lines"></div>
    <div class="rc-tools">${action('add','Add item')}${r.items.length?action('suggest','Suggest with AI',id):''}${action('ignore','Not mine',id,'link-button')}</div>
    <div class="rc-balance" aria-live="polite"></div>
    <label class="inline-check"><input type="checkbox" name="verified" required> I verified the items, ownership and bank charges</label>
    <button class="primary" type="submit" disabled>Apply to budget and reports</button></form>`);
   const f=$('#rc-allocate');
   function recalc(){
     const assigned=new Map();
     let valid=true;
     for(const row of f.querySelectorAll('fieldset')){
       const k=row.querySelector('[name=charge]').value;
       const v=Math.round(Number(row.querySelector('[name=amount]').value)*100);
       if(!k||!v||!row.querySelector('[name=category]').value)valid=false;
       if(k)assigned.set(k,(assigned.get(k)||0)+v);
     }
     $('.rc-balance').innerHTML=[...assigned].map(([k,v])=>{
       const t=bank.get(k),left=Math.abs(Math.round(Number(t.amount)*100))-v;
       if(left)valid=false;
       return `<div>${esc(t.date)} · ${cash(t.amount)} · ${left?cash(left/100)+' remaining':'Balanced ✓'}</div>`;
     }).join('');
     f.querySelector('[type=submit]').disabled=!valid||!assigned.size||!f.elements.verified.checked||amountsHidden;
   }
   function add(i={}){
     const field=document.createElement('fieldset');
     field.innerHTML=`<label>Product ${i.unit?'· '+i.qty+' × '+cash(i.unit/100,r.currency):''}<input name="title" value="${esc(i.title||'')}" maxlength="450" required></label>
      <label>Posted charge or refund<select name="charge" required><option value="">Choose a transaction</option>${choices.map(k=>option(k,preferred)).join('')}</select></label>
      <div class="rc-pair"><label>Category<select name="category" required><option value="">Choose</option>${data.choices.map(c=>`<option ${c===i.category?'selected':''}>${esc(c)}</option>`).join('')}</select></label>
      <label>USD amount<input class="private-input" name="amount" type="number" min=".01" step=".01" required value="${i.cents?(i.cents/100).toFixed(2):''}"></label></div>
      <div class="rc-tools"><label class="inline-check"><input type="checkbox" name="remember">Remember this product</label>${action('remove','Remove','','link-button')}</div>`;
     $('#rc-lines').append(field);
   }
   (r.items.length?r.items:[{title:r.hint||'',cents:r.currency==='USD'?r.total:null}]).forEach(add);
   f.oninput=recalc;f.onchange=recalc;
   f.onclick=e=>{
     const btn=e.target.closest('button');
     if(btn?.dataset.rc==='add'){add();recalc();}
     if(btn?.dataset.rc==='remove'){btn.closest('fieldset').remove();recalc();}
   };
   recalc();
 }
 async function save(payload){
   if(data.revision!==state.revision)throw Error('Refresh receipts before editing.');
   const result=await api('/api/receipts','POST',payload);
   if(payload.action==='import'){
     const r=result.result;
     notice=r.added+' new · '+r.repeated+' repeated · '+r.skipped.length+' unsupported'+(r.skipped.length?' (file positions '+r.skipped.map(n=>n+1).join(', ')+')':'');
   }
   await refresh();await load();
   if(payload.action==='settings'){notice='Settings saved.';settings();}else list();
 }
 async function run(button,fn){
   if(button.disabled)return;
   button.disabled=true;
   try{await fn();}catch(e){formError(e);}finally{button.disabled=false;}
 }
 document.addEventListener('click',e=>{
   const b=e.target.closest('[data-rc]');
   if(!b)return;
   const {rc,key}=b.dataset;
   run(b,async()=>{
     if(rc==='settings'||rc==='list'){
       target=b.dataset.for||'';
       await load();
       if(rc==='settings')settings();else list();
     }else if(rc==='all'){target='';list();}
     else if(rc==='import')importer();
     else if(rc==='linked')linked(key);
     else if(rc==='review'){
       if(amountsHidden)throw Error('Show amounts before reviewing receipts.');
       review(key);
     }else if(rc==='ignore'||rc==='unlink')await save({action:rc,event:key,id:key});
     else if(rc==='suggest'){
       if(!confirm('Send only shortened product titles to your configured OpenAI service for suggestions? Review before applying.'))return;
       const {suggestions}=await api('/api/receipts','POST',{action:'suggest',event:key});
       document.querySelectorAll('#rc-lines [name=category]').forEach((el,i)=>{if(!el.value&&suggestions[i])el.value=suggestions[i];});
       $('#rc-allocate')?.dispatchEvent(new Event('change'));
     }else if(['retry','recheck','sync','disconnect'].includes(rc)){
       if(rc==='disconnect'&&!confirm('Disconnect Gmail? Existing allocations will remain.'))return;
       if(rc==='retry'||rc==='recheck'){
         await api('/api/receipts/gmail','POST',{action:rc});await refresh();
       }
       await api('/api/receipts/gmail','POST',{action:rc==='disconnect'?rc:'sync'});
       await refresh();await load();if(rc==='disconnect')settings();else list();
     }
   });
 });
 document.addEventListener('submit',e=>{
   const f=e.target;if(!f.id?.startsWith('rc-'))return;
   e.preventDefault();e.stopImmediatePropagation();
   run(f.querySelector('[type=submit]'),async()=>{
     const values=Object.fromEntries(new FormData(f));
     if(f.id==='rc-connect'){
       const result=await api('/api/receipts/gmail','POST',{action:'connect',replace:data.sync.connected,...values});
       location.assign(result.url);return;
     }
     if(f.id==='rc-options')return save({...values,action:'settings',auto:values.mode!=='off',extended:values.mode==='extended'});
     if(f.id==='rc-import'){
       const list=[...f.querySelector('input').files],text=f.querySelector('textarea').value.trim();
       if(text)list.push(new Blob([text]));
       if(!list.length||list.length>24||list.reduce((n,x)=>n+x.size,0)>2100000)throw Error('Choose 1–24 emails up to 2 MB combined.');
       const files=await Promise.all(list.map(file=>new Promise((resolve,reject)=>{
         const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);
         reader.onerror=()=>reject(Error('Cannot read email.'));reader.readAsDataURL(file);
       })));
       return save({action:'import',files});
     }
     if(f.id==='rc-allocate'){
       if(amountsHidden||!values.verified)throw Error('Check the charges before saving.');
       const rows=[...f.querySelectorAll('fieldset')].map(row=>{
         const fields=row.elements;
         return {id:fields.charge.value,title:fields.title.value,category:fields.category.value,
           cents:Math.round(Number(fields.amount.value)*100),remember:fields.remember.checked};
       });
       return save({action:'apply',event:f.dataset.event,ids:[...new Set(rows.map(x=>x.id))],rows});
     }
   });
 },true);
 if(location.hash==='#receipts'){
   history.replaceState(null,'',location.pathname);
   const timer=setInterval(()=>{if(state?.revision!=null){
     clearInterval(timer);
     runAfterConsent().catch(formError);
   }},300);
   async function runAfterConsent(){
     await load();list();
     for(let i=0;i<30&&data.sync.processing;i++){
       const button=$('#modal [data-rc="import"]');
       await new Promise(resolve=>setTimeout(resolve,2000));
       if(!button?.isConnected||!button.getClientRects().length)return;
       await load();
       if(button.isConnected&&button.getClientRects().length&&!data.sync.processing)list();
     }
   }
   setTimeout(()=>clearInterval(timer),20000);
 }
})();
