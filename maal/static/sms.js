'use strict';
let smsPage=0,smsFilter='open';
const smsStates={pending:'Awaiting statement',unmapped:'Choose account',needs_review:'Format needs review',posted:'In ledger',dismissed:'Dismissed'};
function smsRows(){return (state.sms?.events||[]).filter(e=>{
 const aid=state.sms.references.find(r=>r.reference===e.parsed?.reference)?.account_id;
 return (reportScope==='household'||(aid&&inScope(state.accounts.find(a=>a.id===aid))))&&(smsFilter==='all'||!['posted','dismissed'].includes(e.state));
});}
function smsView(){
 if(state.demo)return '';
 const s=state.sms||{},rows=smsRows();smsPage=Math.min(smsPage,Math.max(0,Math.ceil(rows.length/15)-1));
 return `<section class="card sms-connection"><div class="card-head"><div><h2>SAB · SMS alerts</h2><p>${s.enabled?'Phone key active · receiving signed SAB messages':'Connect your Pixel directly to Maal'}</p></div><span class="pill">${s.enabled?'Enabled':'Not connected'}</span></div><div class="card-body">
 <p>Purchases, salary and transfers arrive automatically after you link each account reference. SMS entries are <strong>provisional and excluded from totals</strong> until matched to a posted statement or explicitly confirmed. SMS messages never change account balances.</p>
 <p class="subtle">Last received alert: ${esc(bankTime(s.last_message))} · Last authenticated contact: ${esc(bankTime(s.last_contact))}. These timestamps do not prove the phone is currently online.</p>
 <div class="section-actions"><button class="${s.enabled?'secondary':'primary'}" data-action="sms-setup">${s.enabled?'Pixel setup / replace key':'Set up Pixel'}</button><button class="secondary" data-action="sms-map">Link account reference</button>${s.enabled?'<button class="link-button" data-action="sms-revoke">Disconnect phone</button>':''}<button class="link-button" data-action="sms-refresh">Refresh alerts</button></div>
 ${s.references?.length?`<div class="sms-mappings">${s.references.map(r=>`<div class="row"><div><strong>${esc(r.reference.replace(':',' ending '))}</strong><small>${r.account_id?'✓ '+esc(accountName(r.account_id)):'No destination selected'}</small></div><button class="secondary" data-action="sms-map" data-reference="${esc(r.reference)}">${r.account_id?'View mapping':'Link account'}</button></div>`).join('')}</div>`:''}
 <div class="section-actions"><h3>Recent alerts</h3><label>Show<select id="sms-filter"><option value="open" ${smsFilter==='open'?'selected':''}>Needs mapping / confirmation</option><option value="all" ${smsFilter==='all'?'selected':''}>All alerts</option></select></label></div>
 <p class="subtle">Clear purchases keep their merchant; other people’s transfers need a purpose. Credit-card due reminders and verification codes are ignored. Refunds and unfamiliar formats wait for review.</p>
 ${rows.length?rows.slice(smsPage*15,smsPage*15+15).map(e=>`<article class="sms-alert"><div class="row"><div><strong>${esc(e.parsed?.description||'Unrecognized SAB message')}</strong><small>${esc(e.parsed?.date||'')} ${esc(e.parsed?.reference?.replace(':',' ending ')||'')}</small></div><div class="right">${e.parsed?cash(e.parsed.amount,'SAR'):''}<small>${esc(smsStates[e.state])}</small></div></div>${e.issue?`<p class="warning">${esc(e.issue)}</p>`:''}<details><summary>Message and actions</summary><pre class="sms-message">${privateText(e.text)}</pre><div class="section-actions">${e.transaction_id?`<button class="secondary" data-action="edit" data-id="${e.transaction_id}">Category / note</button>`:''}${e.state==='unmapped'?`<button class="primary" data-action="sms-map" data-reference="${esc(e.parsed.reference)}">Choose account</button>`:''}${e.state==='pending'?`<button class="primary" data-action="sms-resolve" data-id="${e.id}">${e.candidates.length?'Review possible match':'Confirm posted / dismiss'}</button>`:''}${e.state==='needs_review'||e.state==='unmapped'?`<button class="secondary" data-action="sms-dismiss" data-id="${e.id}">Dismiss alert</button>`:''}</div></details></article>`).join(''):'<p class="subtle">No alerts in this view. New messages appear here after forwarding is configured. Messages already on your phone are not sent automatically.</p>'}
 ${rows.length>15?`<div class="section-actions"><button class="secondary" data-action="sms-prev" ${smsPage===0?'disabled':''}>Previous</button><span>${smsPage+1} / ${Math.ceil(rows.length/15)}</span><button class="secondary" data-action="sms-next" ${(smsPage+1)*15>=rows.length?'disabled':''}>Next</button></div>`:''}
 </div></section>`;
}
const smsBaseBankView=bankView;
bankView=function(){return smsView()+smsBaseBankView();};
function smsSetup(){
 modal('Connect your Pixel to Maal',`<div class="sms-setup"><p>Install <a href="https://f-droid.org/packages/tech.bogomolov.incomingsmsgateway/" target="_blank" rel="noopener noreferrer">Incoming SMS to URL Forwarder</a> from F-Droid, or its <a href="https://github.com/bogkonstantin/android_income_sms_gateway_webhook/releases" target="_blank" rel="noopener noreferrer">official GitHub releases</a>. Use version 2.4.0 or later, with message-text filtering and HMAC signing.</p><ol><li>Grant SMS access and notifications. Allow background battery use for this app on your Pixel.</li><li>Create a forwarding rule with exact sender <strong>SAB</strong>; leave sender regex off.</li><li>Use the URL and text filter below. The text filter allows supported transaction alerts and excludes verification codes.</li><li>Enable <strong>Sign with HMAC-SHA-256</strong> and paste the pairing key. Keep fixed-length requests and enable <strong>Store failed messages for retry</strong>.</li><li>Keep the default JSON fields: from, text, sentStamp, receivedStamp and sim. Send no bank login details.</li><li>Wait for a new real SAB alert. Check this page and link each distinct account/card reference once. Test again after a phone restart and after reconnecting to the internet.</li></ol><label>Receiver URL<input readonly id="sms-url" value="${esc(location.origin+'/api/sms/receive')}"></label><button class="link-button" data-action="sms-copy" data-target="sms-url">Copy URL</button><label>Message text filter<textarea readonly rows="4" id="sms-filter-value">${esc(state.sms?.text_filter||'')}</textarea></label><button class="link-button" data-action="sms-copy" data-target="sms-filter-value">Copy filter</button><p>Generating a key disconnects any previously paired phone. The key is shown once and can only submit alerts; it cannot read your ledger. Keep this dialog open until you copy it into the app.</p><button class="primary" data-action="sms-pair">${state.sms?.enabled?'Replace pairing key':'Generate pairing key'}</button><div id="sms-key-result" role="status"></div><p class="help">This integration receives SMS, not RCS. Unknown formats stay visible for review. Do not forward every message from your phone. A quiet feed may mean no new transactions; it is not a bank-balance check.</p></div>`);
}
function smsMap(reference=''){
 const old=state.sms?.references.find(r=>r.reference===reference);
 const accounts=state.accounts.filter(a=>a.currency==='SAR'&&!isInvestmentAccount(a));
 modal('Link SAB account reference',`<form id="sms-map-form"><p>Account and card references are distinct. Only link two references to the same destination if you have verified they identify the same real account. A debit-card alert belongs to the bank account shown after “from”.</p><label>Reference type<select name="reference_type"><option value="account" ${reference.startsWith('account:')?'selected':''}>Bank account</option><option value="card" ${reference.startsWith('card:')?'selected':''}>Credit card</option></select></label><label>Digits shown in the SMS<input name="digits" value="${esc(reference.split(':')[1]||'')}" pattern="[0-9]{3,4}" maxlength="4" required inputmode="numeric"></label><label>Maal destination<select name="account_id" required><option value="">Choose account</option>${accounts.map(a=>`<option value="${a.id}" ${old?.account_id===a.id?'selected':''}>${esc(a.name)} · ${a.type==='liability'?'Credit card debt':'Bank account'}</option>`).join('')}</select></label><p class="help">Choose an existing compatible account. Credit cards are liabilities and checking accounts are assets.</p><label class="inline-check"><input type="checkbox" required>I verified this exact account reference and destination</label>${formFooter('Save mapping')}</form>`);
}
function smsResolve(id,dismissOnly=false){
 const e=state.sms.events.find(e=>e.id===id);if(!e)return;
 modal('Review SAB alert',`<form id="sms-resolve-form" data-id="${id}"><p>${esc(e.parsed?.description||'Unrecognized message')} ${e.parsed?cash(e.parsed.amount,'SAR'):''}</p><label>Action<select name="action">${!dismissOnly&&e.candidates.length?'<option value="link">Link to a posted transaction</option>':''}${!dismissOnly&&!e.candidates.length?'<option value="confirm">I verified this transaction is posted at SAB</option>':''}<option value="dismiss">Dismiss this alert (remove its provisional entry)</option></select></label>${e.candidates.length?`<label>Posted match<select name="target_id">${e.candidates.map(c=>`<option value="${c.id}">${esc(c.date)} · ${esc(c.description)}</option>`).join('')}</select></label><p class="help">Same amount and nearby dates are only possible matches. Check the merchant/recipient. If these are separate transactions, leave the SMS pending for a matching statement.</p>`:'<p class="help">Confirm posting only after checking SAB. This includes a classified transaction in reports; unresolved transactions still need a category. A card authorization or accepted wire may not yet be settled.</p>'}<label class="inline-check"><input name="confirmed" type="checkbox" required>I checked the message and the selected action</label>${formFooter('Apply')}</form>`);
}
document.addEventListener('change',e=>{if(e.target.id==='sms-filter'){smsFilter=e.target.value;smsPage=0;render();}});
document.addEventListener('click',async e=>{
 const el=e.target.closest('[data-action]');if(!el?.dataset.action.startsWith('sms-'))return;
 try{
  const a=el.dataset.action;
  if(a==='sms-setup')smsSetup();
  if(a==='sms-map')smsMap(el.dataset.reference||'');
  if(a==='sms-resolve'||a==='sms-dismiss')smsResolve(el.dataset.id,a==='sms-dismiss');
  if(a==='sms-prev'){smsPage--;render();}
  if(a==='sms-next'){smsPage++;render();}
  if(a==='sms-refresh'){await refresh();announce('SMS alerts refreshed.');}
  if(a==='sms-copy'){await navigator.clipboard.writeText(document.getElementById(el.dataset.target).value);announce('Copied.');}
  if(a==='sms-pair'){
   el.disabled=true;const panel=$('#sms-key-result');const r=await api('/api/sms/pair','POST',{});
   if(!$('#modal').open||$('#sms-key-result')!==panel){r.result.secret='';await refresh();return;}
   $('#sms-key-result').innerHTML='<label>Pairing key — shown once<input id="sms-key" type="password" readonly autocomplete="off"></label><button class="secondary" data-action="sms-copy" data-target="sms-key">Copy pairing key</button><p>Copy this into the app’s HMAC secret field. Closing this dialog clears the displayed key.</p>';
   $('#sms-key').value=r.result.secret;r.result.secret='';await refresh();
   el.textContent='Key generated';
  }
  if(a==='sms-revoke')modal('Disconnect the phone?',`<form id="sms-revoke-form"><p>This revokes the phone’s key immediately. Existing alerts, mappings and ledger entries remain. You can pair again later.</p>${formFooter('Disconnect phone')}</form>`);
 }catch(err){announce(err.message,true);if(el.dataset.action==='sms-pair')el.disabled=false;}
});
document.addEventListener('submit',async e=>{
 const f=e.target;if(!f.id.startsWith('sms-'))return;e.preventDefault();const button=f.querySelector('[type="submit"]');button.disabled=true;
 const v=Object.fromEntries(new FormData(f));
 try{
  if(f.id==='sms-map-form')await api('/api/sms/map','POST',{reference:v.reference_type+':'+v.digits,account_id:v.account_id});
  if(f.id==='sms-resolve-form')await api('/api/sms/resolve','POST',{id:f.dataset.id,action:v.action,target_id:v.target_id,confirmed:v.confirmed==='on'});
  if(f.id==='sms-revoke-form')await api('/api/sms/revoke','POST',{});
  closeModal();await refresh();announce('SMS connection updated.');
 }catch(err){formError(err);await refresh().catch(()=>{});}finally{button.disabled=false;}
});

$('#modal').addEventListener('close',()=>{const key=$('#sms-key');if(key)key.value='';const result=$('#sms-key-result');if(result)result.innerHTML='';});
