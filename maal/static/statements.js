'use strict';
pageLabels.statements=['ACCOUNTS','Statements & benefits',''];
iconPaths.statements='M5 3h14v18H5zM8 7h8M8 11h4M9 16l2 2 5-5';
let statementAccount='',statementCache=null,statementPending='';
function statementKey(){return [reportScope,state.revision,localDate()].join('/');}
async function fetchStatements(){
 const key=statementKey();
 if(statementPending===key)return;
 statementPending=key;
 try{
  const data=await api('/api/statements?scope='+encodeURIComponent(reportScope));
  if(statementKey()===key){
   if(data.revision!==state.revision){await refresh();return;}
   statementCache={key,data};
  }
 }catch(e){if(statementKey()===key)statementCache={key,error:e.message};}
 finally{
  if(statementPending===key)statementPending='';
  if(page==='statements'&&key===statementKey())render();
 }
}
function statementAccountData(){
 return statementCache?.data?.accounts.find(x=>x.id===statementAccount);
}
function statementLine(name,value){
 return `<div class="sc-line"><span>${esc(name)}</span><strong>${value}</strong></div>`;
}
function statementCheck(c,account){
 const money=n=>cash(n,account.currency);
 const edit=c.id&&!c.locked?`<button class="link-button" data-check-edit="${esc(c.id)}">Edit statement</button>`:'';
 const facts=[['Debits','debits'],['Credits','credits'],['Entries','count']].filter(([,k])=>c[k]!=null).map(([title,k])=>{
  const format=n=>k==='count'?esc(String(n)):money(n);
  return statementLine(title,format(c.actual[k])+(c.actual[k]!==c[k]?' / '+format(c[k])+' expected':''));
 }).join('');
 const issue=c.issues.map(k=>({fingerprint:'Posting dates or amounts differ.', 'bank correction':'Review the bank correction.', 'excluded rows':'Review excluded rows.'})[k]||'').filter(Boolean).join(' ');
 return `<details class="sc-check"><summary><span><strong>${esc(c.source)}</strong><small>${esc(c.start)} – ${esc(c.end)}</small></span>
 <span class="sc-pill ${c.matched?'sc-ok':'sc-warn'}">${c.matched?'Matched':'Review'}</span></summary>
 <div class="sc-body">${c.activity_only?'':statementLine('Opening balance',money(c.opening))}
 ${facts}${statementLine(c.activity_only?'File net':'Closing balance',money(c.closing))}
 ${statementLine(c.activity_only?'Ledger net':'Calculated balance',money(c.expected))}
 ${statementLine('Difference',money(c.difference))}
 ${issue?'<p>'+esc(issue)+'</p>':''}
 ${c.activity_only?'<p>Includes every posted entry between these dates. Filtered exports can differ.</p>':''}
 <div class="section-actions"><button class="link-button" data-check-view="${c.start}" data-until="${c.end}">View entries</button>${edit}</div></div></details>`;
}
function benefitTile(pair,account){
 const b=pair.view, money=n=>cash(n,account.currency);
 const due=b.days===0?'Today':b.days===1?'Tomorrow':b.days+' days left';
 return `<article class="sc-perk"><div class="sc-line"><strong>${esc(b.name)}</strong><span class="sc-pill ${b.due?'sc-warn':b.status==='Active'?'sc-ok':''}">${esc(b.status)}</span></div>
 ${b.end?`<div class="sc-date">${b.due?'<b>'+due+' · </b>':''}${b.status==='Activate'?'Activate by ':b.status==='Expired'?'Ended ':'Through '}${esc(b.end)}</div>`:''}
 ${b.limit!=null?`<div class="sc-credit">${money(b.remaining)} <span>of ${money(b.limit)} unclaimed</span></div>
 ${b.match?`<small>${b.matches} matching credits · ${money(b.detected)} detected</small>`:''}`:''}
 ${b.points!=null?`<div class="sc-credit">${privateText(b.points.toLocaleString('en-US'))} points <small>As of ${esc(b.as_of)}</small></div>`:''}
 ${b.note?'<p class="private-input">'+esc(b.note)+'</p>':''}
 <div class="sc-line"><small>Updated ${esc(b.updated.slice(0,10))}</small><button class="link-button" data-perk-edit="${esc(b.id)}" aria-label="Edit ${esc(b.name)}">Edit</button></div></article>`;
}
function statementView(){
 if(statementCache?.key!==statementKey()){
  Promise.resolve().then(fetchStatements);
  return '<p role="status">Checking statements…</p>';
 }
 if(statementCache.error)return `<p class="form-error">${esc(statementCache.error)}</p><button class="secondary" data-sc-retry>Retry</button>`;
 const records=statementCache.data.accounts;
 const accounts=state.accounts.filter(a=>reportAccount(a)&&records.some(x=>x.id===a.id));
 if(!accounts.length)return '<section class="card card-body"><h2>Add a bank account or card</h2><button class="primary" data-page="accounts">Open accounts</button></section>';
 const a=accounts.find(a=>a.id===statementAccount)||accounts.find(a=>a.bank_type==='credit')||accounts[0];
 statementAccount=a.id;
 const {checks,benefits,feed}=statementAccountData();
 const count=checks.filter(x=>!x.matched).length;
 const options=accounts.map(o=>{
  const r=records.find(x=>x.id===o.id);
  return `<option value="${esc(o.id)}" ${o===a?'selected':''}>${esc(o.name)}${r.checks.some(c=>!c.matched)?' · Review':r.benefits.some(b=>b.view.due)?' · Due soon':''}</option>`;
 }).join('');
 const money=n=>cash(n,a.currency);
 const feedView=feed?`<details class="sc-feed"><summary>Bank feed · ${esc(feed.observed)} · ${feed.aligns?'In line':'Check timing'}</summary>
 ${statementLine('Feed balance',money(feed.amount))}${statementLine('Through previous day',money(feed.prior))}${statementLine('Through observation date',money(feed.same))}
 <small>Compared with posted entries after the latest matched close. Intraday updates can lag.</small></details>`:'';
 return `<div class="sc-toolbar"><label>Account<select id="sc-account">${options}</select></label>
 </div>
 <div class="sc-grid"><section class="card"><div class="card-head"><h2>Statement checks</h2><button class="link-button" data-check-edit="">+ Add statement</button></div>
 <div class="sc-summary"><strong>${checks.length-count} matched</strong> · ${count} to review${feedView}</div>
 ${checks.length?checks.slice().sort((a,b)=>Number(a.matched)-Number(b.matched)).map(c=>statementCheck(c,a)).join(''):'<p class="sc-body">Import a supported statement or enter opening and closing balances to start checking posted activity.</p>'}</section>
 <section class="card"><div class="card-head"><h2>Benefits</h2><button class="link-button" data-perk-edit="">+ Add benefit</button></div>
 ${benefits.map(p=>benefitTile(p,a)).join('')||'<p class="sc-body">Track activation deadlines, memberships and statement credits for this account.</p>'}</section></div>`;
}
extraViews.statements=statementView;
const scOverview=overviewView;
overviewView=function(){
 const notices=(state.statement_alerts||[]).map(n=>{
  const a=state.accounts.find(a=>a.id===n.account_id);
  if(!a||!reportAccount(a))return '';
  return `<div class="attention-strip"><strong>${esc(a.name)}</strong> · ${[n.due?'Benefit deadline '+esc(n.due):'',n.issues?n.issues+' statement checks to review':''].filter(Boolean).join(' · ')} <button class="link-button" data-sc-open="${esc(a.id)}">View details</button></div>`;
 }).join('');
 return notices+scOverview();
};
function scForm(perk,id){
 const data=statementAccountData();
 const r=(perk?data.benefits.map(x=>x.record):data.checks).find(x=>x.id===id)||{};
 const section=perk?'benefits':'statement_controls';
 const field=(key,title,type='text',required=false)=>`<label>${title}<input class="${type==='number'?'private-input':''}" type="${type}" name="${key}" value="${esc(r[key]??'')}" ${type==='number'?'step="0.01" inputmode="decimal"':''} ${required?'required':''}></label>`;
 const start=field('start',perk?'Period starts':'First day','date',!perk);
 const end=field('end',perk?'Deadline or end date':'Last day','date',!perk);
 const dates=`<div class="sc-fields">${start}${end}</div>`;
 const details=perk?`${field('name','Benefit name','text',true)}
 <label>Status<select name="status">${['Available','Activate','Active','Used','Check eligibility'].map(s=>`<option ${s===r.status?'selected':''}>${s}</option>`).join('')}</select></label>
 ${dates}<details ${r.limit?'open':''}><summary>Track a statement credit</summary>
 <div class="sc-fields">${field('limit','Credit limit','number')}${field('used','Confirmed used','number')}</div>
 ${field('match','Credit description contains')}
 <p class="help">Enter both period dates. Use a specific credit description. Usage takes the higher of confirmed and detected credits to avoid counting them twice.</p></details>
 <details ${r.points!=null?'open':''}><summary>Record a points balance</summary>
 <div class="sc-fields">${field('points','Available points','number')}${field('as_of','As of','date')}</div>
 <p class="help">Update this snapshot from your card issuer. Points are excluded from net worth.</p></details>
 <label class="private-input">Notes<textarea name="note" maxlength="1000">${esc(r.note||'')}</textarea></label>`:
 `${dates}<div class="sc-fields">${field('opening','Opening balance','number',true)}${field('closing','Closing balance','number',true)}${field('debits','Total debits (optional)','number')}${field('credits','Total credits (optional)','number')}</div>
 <p class="help">Enter card debt as positive. Use positive totals for debits and credits, including payments. Checks use posting dates where known and exclude pending activity.</p>`;
 modal((id?'Edit ':'Add ')+(perk?'benefit':'statement'),`<form id="sc-form" data-section="${section}" data-account="${esc(data.id)}" data-record="${esc(id)}">${details}
 ${id?'<button type="button" class="link-button" data-sc-delete>Remove record</button>':''}${formFooter(perk?'Save benefit':'Check statement')}</form>`);
}
document.addEventListener('change',e=>{
 if(e.target.id==='sc-account'){statementAccount=e.target.value;render();}
});
document.addEventListener('click',e=>{
 const notice=e.target.closest('[data-sc-open]');
 if(notice){statementAccount=notice.dataset.scOpen;setPage('statements');}
 const edit=e.target.closest('[data-perk-edit],[data-check-edit]');
 if(edit){
  if(amountsHidden){announce('Show amounts to edit financial details.',true);return;}
  scForm(edit.hasAttribute('data-perk-edit'),edit.dataset.perkEdit??edit.dataset.checkEdit);
 }
 if(e.target.closest('[data-sc-retry]')){statementCache=null;render();}
 const view=e.target.closest('[data-check-view]');
 if(view){
  const a=statementAccount;
  const entries=state.transactions.filter(t=>t.account_id===a&&t.status==='posted'&&(t.post_date||t.date)>=view.dataset.checkView&&(t.post_date||t.date)<=view.dataset.until).sort((x,y)=>(y.post_date||y.date).localeCompare(x.post_date||x.date));
  const currency=state.accounts.find(x=>x.id===a).currency;
  modal('Posted entries',entries.map(t=>`<div class="sc-line sc-entry"><span>${esc(t.description)}<small>${esc(t.post_date||t.date)}${t.purchase_date&&t.purchase_date!==t.post_date?' · Purchased '+esc(t.purchase_date):''}</small></span><strong>${cash(t.amount,currency)}</strong></div>`).join('')||'<p>No posted entries for this period.</p>');
 }
 if(e.target.closest('[data-sc-delete]')&&confirm('Remove this record? Transactions and balances will stay unchanged.'))void scSave($('#sc-form'),true);
});
async function scSave(form,remove){
 if(form.dataset.saving)return;
 if(amountsHidden){formError(new Error('Show amounts before saving financial details.'));return;}
 form.dataset.saving='1';
 try{
  const {section,account,record}=form.dataset;
  await api('/api/statements/'+section,'POST',{...Object.fromEntries(new FormData(form)),id:record,account_id:account,remove});
  closeModal();statementCache=null;await refresh();
 }catch(error){formError(error);}finally{delete form.dataset.saving;}
}
document.addEventListener('submit',e=>{
 if(e.target.id==='sc-form'){e.preventDefault();e.stopPropagation();void scSave(e.target,false);}
},true);
