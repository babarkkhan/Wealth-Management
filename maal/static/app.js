'use strict';
const $=s=>document.querySelector(s);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let state,view='overview',hidden=false,search='',selected=new Set(),upload=[],previewRevision=null,showHidden=false;
const money=c=>hidden?'••••':new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(c/100);
const account=id=>state.accounts.find(a=>a.id===id)?.name||'Unknown account';
const categories=()=>state.groups.flatMap(g=>g.children);
const choice=(current='')=>`<option value="" ${!current||current==='Uncategorized'?'selected':''}>${current==='Uncategorized'?'Uncategorized':'Choose a category'}</option>`+state.groups.map(g=>`<optgroup label="${esc(g.name)}">${g.children.map(c=>`<option value="${esc(c.id)}" ${c.id===current?'selected':''}>${esc(c.icon)} ${esc(c.name)}</option>`).join('')}</optgroup>`).join('');
const category=t=>{const c=categories().find(c=>c.id===t.category);return `${esc(c?.icon||'○')} ${esc(t.category)}`;};
function notice(text,error=false){$('#notice').textContent=text;$('#notice').classList.toggle('error',error);}
async function api(path,body){const response=await fetch(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});let data;try{data=await response.json();}catch{throw Error('The request failed. Refresh and try again.');}if(!response.ok)throw Error(data.error||'The request failed.');return data;}
async function refresh(){state=await api('/api/state');selected.clear();render();}
function rows(){return state.transactions.filter(t=>!state.accounts.find(a=>a.id===t.account_id)?.hidden).filter(t=>view==='investments'?isInvestment(t):view==='transactions'?!isInvestment(t):true).filter(t=>view!=='review'||t.kind==='unresolved').filter(t=>(t.description+' '+t.category+' '+account(t.account_id)).toLowerCase().includes(search.toLowerCase())).sort((a,b)=>b.date.localeCompare(a.date));}
function metrics(){return `<section class="metrics" aria-label="Financial summary">${[['Account net worth',state.summary.net_worth],['Net spending',state.summary.spending],['Net cash flow',state.summary.cash_flow]].map(([name,value,help])=>`<div><span>${name}</span><strong>${money(value)}</strong></div>`).join('')}</section>`;}
function isInvestment(t){return t.kind==='investment'||state.accounts.find(a=>a.id===t.account_id)?.type==='investment';}
function allocation(){return `<section class="panel"><h2>Asset allocation</h2>${state.summary.allocation.map(g=>`<details class="allocation"><summary><span>${esc(g.name)}</span><strong>${money(g.amount)}</strong></summary>${g.entries.map(e=>`<div class="breakdown"><span>${esc(e.name)}</span><strong>${money(e.amount)}</strong></div>`).join('')||'<p>No assets in this group.</p>'}</details>`).join('')}</section>`;}
function discrepancies(){
 const items=(state.alerts||[]).filter(r=>state.accounts.some(a=>a.id===r.observation.account_id&&!a.hidden));
 if(!items.length)return '';
 return `<section class="panel"><h2>Balance differences</h2>${items.map(r=>`<p><strong>${esc(account(r.observation.account_id))}</strong> · ${esc(r.observation.date)}<br>${esc(sourceLabel(r.observation.source))} ${money(r.observation.amount)} · ${esc(sourceLabel(r.reference.source))} ${money(r.reference.amount)} · Difference ${money(r.difference)}</p>`).join('')}</section>`;
}
function overview(){
 if(!state.accounts.length)return `<section class="panel"><h2>Start with one account</h2><p>Record a dated balance, then try the example CSV files. This workspace resets on restart.</p><button class="primary" data-observe>Add account</button></section>`;
 const entries=Object.entries(state.summary.categories).sort((a,b)=>b[1]-a[1]);return `${metrics()}${discrepancies()}${historyPanel()}<div class="columns">${allocation()}<section class="panel"><h2>Spending</h2>${entries.map(([name,value])=>`<div class="breakdown"><span>${esc(name)}</span><strong>${money(value)}</strong></div>`).join('')}<button data-view="review">Review transactions (${state.summary.review})</button></section></div>`;}
function transactions(){const data=rows();return `<section class="panel"><div class="toolbar"><input type="search" id="search" aria-label="Search transactions" placeholder="Search descriptions, categories or accounts" value="${esc(search)}"><span>${data.length} transactions</span></div><form id="bulk"><label class="select-all"><input type="checkbox" id="select-all" ${data.length&&data.every(t=>selected.has(t.id))?'checked':''}>Select shown</label><select id="bulk-category" aria-label="Category for selected transactions" required>${choice()}</select><button class="primary" ${!selected.size?'disabled':''}>Assign to ${selected.size} selected</button></form><div class="tx-list">${data.map(t=>`<article class="transaction"><input type="checkbox" data-select="${t.id}" aria-label="Select ${esc(t.description)}" ${selected.has(t.id)?'checked':''}><div class="merchant"><strong>${esc(t.description)}</strong><small>${esc(t.date)} · ${esc(account(t.account_id))}</small></div><label class="category"><span class="sr-only">Category for ${esc(t.description)}</span><select data-category="${t.id}" aria-label="Category for ${esc(t.description)}">${choice(t.category)}</select></label><strong class="amount ${t.amount>0?'positive':''}">${money(t.amount)}</strong></article>`).join('')||'<p>No matching transactions.</p>'}</div></section>`;}
function review(){const groups=new Map();for(const t of rows()){const key=JSON.stringify([t.account_id,t.description.trim().toLowerCase().replace(/\s+/g,' '),Math.sign(t.amount)]);if(!groups.has(key))groups.set(key,[]);groups.get(key).push(t);}return `<p class="intro">Assign familiar descriptions in batches. Groups stay separate by account and direction.</p><section class="panel">${[...groups.values()].map(group=>`<form class="review-group" data-ids="${group.map(t=>t.id).join(',')}"><div><strong>${esc(group[0].description)}</strong><small>${group.length} transaction${group.length===1?'':'s'} · ${esc(account(group[0].account_id))}</small></div><strong>${money(group.reduce((s,t)=>s+t.amount,0))}</strong><select aria-label="Category for ${esc(group[0].description)} batch" required>${choice()}</select><button class="primary">Assign batch</button></form>`).join('')||'<h2>All caught up</h2><p>No unresolved transactions.</p>'}</section>`;}
function accounts(){return `<div class="actions"><button class="primary" data-observe>Record balance or add account</button></div><label class="select-all"><input id="show-hidden" type="checkbox" ${showHidden?'checked':''}>Show hidden accounts</label><section class="panel">${state.accounts.filter(a=>!a.hidden||showHidden).map(a=>`<article class="account"><div class="account-icon" aria-hidden="true">${a.type==='investment'?'↗':a.type==='credit'?'▤':'▥'}</div><div><strong>${esc(a.name)}</strong><small>${esc(a.type)}${a.date?' · '+esc(a.date)+' · '+esc(sourceLabel(a.source)):''}${a.hidden?' · Hidden':''}</small></div><strong>${money(a.balance)}</strong><button data-edit-account="${a.id}">Edit account</button></article>`).join('')||'<p>No visible accounts.</p>'}</section>`;}
function editAccount(id){const a=state.accounts.find(a=>a.id===id);if(!a)return;$('#account-id').value=id;$('#account-name').value=a.name;$('#account-type').innerHTML=['checking','savings','investment','other','credit'].filter(t=>(t==='credit')===(a.type==='credit')).map(t=>`<option value="${t}" ${a.type===t?'selected':''}>${t[0].toUpperCase()+t.slice(1)}</option>`).join('');$('#account-hidden').checked=!!a.hidden;$('#account-error').textContent='';$('#account-dialog').showModal();}
function render(){if(!state)return;$('#open-import').disabled=!state.accounts.some(a=>!a.hidden);$('#title').textContent=({overview:'Overview',transactions:'Transactions',review:'Review',accounts:'Accounts',investments:'Investments'})[view];document.querySelectorAll('nav [data-view]').forEach(b=>b.setAttribute('aria-current',b.dataset.view===view?'page':'false'));$('#content').innerHTML=!state.accounts.length?overview():({overview,transactions,review,accounts,investments:()=>lotPanel()+transactions()})[view]();$('#privacy').textContent=hidden?'Show amounts':'Hide amounts';$('#privacy').setAttribute('aria-pressed',String(hidden));}
async function assign(ids,category){if(!category)return;await api('/api/categorize',{ids,category,revision:state.revision});await refresh();notice(`${ids.length} transaction${ids.length===1?'':'s'} categorized.`);}
document.addEventListener('click',e=>{const edit=e.target.closest('[data-edit-account]');if(edit)editAccount(edit.dataset.editAccount);const nav=e.target.closest('[data-view]');if(nav){view=nav.dataset.view;search='';selected.clear();notice('');render();}});
$('#privacy').onclick=()=>{hidden=!hidden;try{localStorage.setItem('maal.framework.hideAmounts',String(hidden));}catch{}render();renderPreview();};
document.addEventListener('change',async e=>{try{if(e.target.id==='show-hidden'){showHidden=e.target.checked;render();}if(e.target.dataset.select){e.target.checked?selected.add(e.target.dataset.select):selected.delete(e.target.dataset.select);render();}if(e.target.id==='select-all'){selected=new Set(e.target.checked?rows().map(t=>t.id):[]);render();}if(e.target.dataset.category)await assign([e.target.dataset.category],e.target.value);}catch(error){notice(error.message,true);render();}});
document.addEventListener('input',e=>{if(e.target.id==='search'){const position=e.target.selectionStart;search=e.target.value;render();$('#search').focus();if(position!==null)$('#search').setSelectionRange(position,position);}});
document.addEventListener('submit',async e=>{if(e.target.id!=='bulk'&&!e.target.matches('.review-group'))return;e.preventDefault();try{const ids=e.target.id==='bulk'?[...selected]:e.target.dataset.ids.split(',');await assign(ids,e.target.querySelector('select').value);}catch(error){notice(error.message,true);}});
$('#reset').onclick=async()=>{if(!confirm('Clear all accounts, balances and activity from this temporary workspace?'))return;try{await api('/api/reset',{revision:state.revision});await refresh();notice('Workspace cleared.');}catch(error){notice(error.message,true);}};
let proposal=null,importGeneration=0;
function invalidate(){importGeneration++;proposal=null;previewRevision=null;$('#commit').disabled=true;$('#preview').textContent='';}
function renderPreview(){if(!proposal)return;$('#preview').innerHTML=`<h3>${proposal.rows.length} ready · ${proposal.duplicates.length} possible duplicates excluded</h3><p>${proposal.issues.length} invalid rows. Nothing is saved until you import.</p>${proposal.issues.map(i=>`<p class="error">File ${i.file}, row ${i.line}: ${esc(i.message)}</p>`).join('')}${proposal.duplicates.length?'<p class="hint">Matches use account, date, amount and normalized description. Identical legitimate purchases may be excluded; inspect the source before proceeding.</p>':''}<div class="preview-rows">${proposal.rows.slice(0,8).map(t=>`<div>${esc(t.date)} · ${esc(t.description)} <strong>${money(t.amount)}</strong></div>`).join('')}</div>${proposal.rows.length>8?'<p>First eight ready rows shown.</p>':''}`;}
async function intake(files){invalidate();upload=[];const version=importGeneration;const list=[...files];if(!list.length||list.length>6||list.some(f=>!f.name.toLowerCase().endsWith('.csv')||f.size>200000)){$('#file-status').textContent='Choose one to six CSV files, each under 200 KB.';return;}const loaded=await Promise.all(list.map(async f=>({name:f.name,content:await f.text()})));if(version!==importGeneration)return;upload=loaded;$('#file-status').textContent=loaded.map(f=>f.name).join(', ');}
const observeAccount=$('#observe-account');
observeAccount.onchange=()=>{
 const creating=observeAccount.value==='new';
 $('#create-fields').hidden=!creating;
 $('#observe-form').elements.namedItem('name').required=creating;
};
document.addEventListener('click',e=>{
 if(!e.target.closest('[data-observe]'))return;
 const form=$('#observe-form');
 form.reset();
 const now=new Date();
 form.elements.namedItem('date').value=new Date(now-now.getTimezoneOffset()*60000).toISOString().slice(0,10);
 observeAccount.innerHTML=state.accounts.filter(a=>!a.hidden).map(a=>`<option value="${a.id}">${esc(a.name)}</option>`).join('')+'<option value="new">Add account</option>';
 observeAccount.onchange();
 $('#observe-error').textContent='';
 $('#observe-dialog').showModal();
});
$('#close-observe').onclick=()=>$('#observe-dialog').close();
$('#observe-form').onsubmit=async e=>{
 e.preventDefault();
 try{
  const values=Object.fromEntries(new FormData(e.target));
  await api('/api/observations',{...values,revision:state.revision});
  $('#observe-dialog').close();
  await refresh();
  notice('Balance saved in memory.');
 }catch(error){$('#observe-error').textContent=error.message;}
};
$('#open-import').onclick=()=>{$('#destination').innerHTML=state.accounts.filter(a=>!a.hidden).map(a=>`<option value="${a.id}">${esc(a.name)}</option>`).join('');upload=[];invalidate();$('#files').value='';$('#file-status').textContent='';$('#import-dialog').showModal();};
$('#close-import').onclick=()=>{invalidate();$('#import-dialog').close();};
$('#import-dialog').addEventListener('cancel',invalidate);
$('#destination').onchange=invalidate;
$('#files').onchange=e=>intake(e.target.files).catch(error=>{$('#file-status').textContent=error.message;});
$('#drop-zone').onkeydown=e=>{if(e.target.id==='drop-zone'&&['Enter',' '].includes(e.key)){e.preventDefault();$('#files').click();}};
$('#drop-zone').ondragover=e=>{e.preventDefault();e.currentTarget.classList.add('dragging');};
$('#drop-zone').ondragleave=e=>e.currentTarget.classList.remove('dragging');
$('#drop-zone').ondrop=e=>{e.preventDefault();e.currentTarget.classList.remove('dragging');intake(e.dataTransfer.files).catch(error=>{$('#file-status').textContent=error.message;});};
$('#import-form').onsubmit=async e=>{e.preventDefault();invalidate();const version=importGeneration;try{const result=await api('/api/import/preview',{files:upload,account_id:$('#destination').value});if(version!==importGeneration)return;proposal=result;previewRevision=proposal.revision;renderPreview();$('#commit').disabled=!!proposal.issues.length||!proposal.rows.length;}catch(error){$('#preview').textContent=error.message;}};
$('#commit').onclick=async()=>{if(previewRevision===null)return;$('#commit').disabled=true;try{const result=await api('/api/import/commit',{files:upload,account_id:$('#destination').value,revision:previewRevision});invalidate();$('#import-dialog').close();await refresh();notice(`${result.imported} rows imported for review; ${result.duplicates} possible duplicates excluded.`);}catch(error){invalidate();$('#preview').textContent=error.message;}};
$('#close-account').onclick=()=>$('#account-dialog').close();
$('#account-form').onsubmit=async e=>{e.preventDefault();try{await api('/api/accounts/edit',{revision:state.revision,id:$('#account-id').value,name:$('#account-name').value,type:$('#account-type').value,hidden:$('#account-hidden').checked});$('#account-dialog').close();await refresh();notice('Account updated.');}catch(error){$('#account-error').textContent=error.message;}};
try{hidden=localStorage.getItem('maal.framework.hideAmounts')==='true';}catch{}
refresh().catch(error=>notice(error.message,true));

function sourceLabel(key){
 return ({history:'Account value history',statement:'Statement',feed:'Feed estimate',close:'Performance value',positions:'Positions'})[key]||key;
}
