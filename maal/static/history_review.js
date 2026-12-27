'use strict';
pageLabels.historyReview=['ALL DATES','History review','Review wires and Other expenses one at a time. Each save applies only to the entries shown.'];
const historyCursor={tab:'wires',order:'newest',index:0,scope:''};

function historyQueues(){
 const accounts=new Map(state.accounts.filter(a=>reportAccount(a)&&a.currency==='USD').map(a=>[a.id,a]));
 const linked=new Set((state.transfer_pairs||[]).filter(p=>['paired','needs_review'].includes(p.status)).flatMap(p=>p.ids));
 const available=state.transactions.filter(t=>accounts.has(t.account_id)&&!linked.has(t.id)&&t.status==='posted'&&
    !t.source_changed&&!t.possible_duplicate&&!t.brokerage&&Number(t.amount)!==0);
 const queues={wires:[],global:[],other:[],reviewed:[]};
 for(const t of available){
  if(isInvestmentAccount(accounts.get(t.account_id)))continue;
  const signature=[t.account_id,t.date,Number(t.amount).toFixed(2),t.status,t.kind,t.category,t.reviewed];
  if(t.history_review&&JSON.stringify(t.history_review.signature)===JSON.stringify(signature))queues.reviewed.push(t);
  else if(/\bglobal transfer\b/i.test(t.description))queues.global.push(t);
  else if(/\b(wire|hib|fedseq)\b/i.test(t.description))queues.wires.push(t);
  else if(t.category==='Other expenses')queues.other.push(t);
 }
 const routes=new Map(),byId=new Map(state.transactions.map(t=>[t.id,t]));
 for(const p of state.transfer_pairs||[]){
  if(p.status!=='paired'||p.automatic)continue;
  const [from,to]=p.ids.map(id=>byId.get(id)).sort((a,b)=>Number(a.amount)-Number(b.amount));
  if(!accounts.has(from.account_id)||!accounts.has(to.account_id))continue;
  const key=JSON.stringify([from.account_id,to.account_id]);
  routes.set(key,(routes.get(key)||0)+1);
 }
 return {queues,accounts,available,routes};
}

function routeHint(t,u,routes){
 const key=JSON.stringify(Number(t.amount)<0?[t.account_id,u.account_id]:[u.account_id,t.account_id]);
 const n=routes.get(key);
 return n?' · '+n+' previously confirmed in this direction':'';
}

function historyMatches(t,{accounts,available}){
 const eligible=row=>{
  const a=accounts.get(row.account_id);
  return a?.transfer_eligible&&accountOwner(a)!=='unassigned';
 };
 if(!eligible(t))return [];
 return available.filter(u=>{
  if(u.account_id===t.account_id||!eligible(u)||Number(t.amount)!==-Number(u.amount)||
     Math.abs(Date.parse(u.date)-Date.parse(t.date))>3*86400000)return false;
  const [out,inc]=Number(t.amount)<0?[t,u]:[u,t];
  if(/^global transfer from\b/i.test(inc.description.trim()))return false;
  const dest=accounts.get(inc.account_id);
  const target=out.description.match(/\btransfer to brokerage\s*-\s*\d*(\d{3})\s*$/i);
  return !target||(isInvestmentAccount(dest)&&dest.name.trim().endsWith(target[1]));
 });
}

function historyCard(t){
 return `<article class="hr-entry"><div class="hr-meta"><span>${esc(accountName(t.account_id))} · ${esc(t.date)}</span>
 <strong>${cash(t.amount)}</strong></div><h3>${esc(t.description)}</h3>
 <div>${esc(label(t.kind))} · ${esc(t.category)}</div>
 ${t.note?`<p>${esc(t.note)}</p>`:''}
 ${t.classification_source?`<small>${esc(t.classification_source)}</small>`:''}</article>`;
}

function historyOptions(t){
 const incoming=Number(t.amount)>0;
 const option=(kind,c,name)=>`<option value="${esc(kind+'|'+c)}">${esc(name)}</option>`;
 let html='<option value="">Choose how to record this entry</option>';
 if(t.kind!=='unresolved'&&!t.classification_issue&&t.category!=='Uncategorized')html+='<option value="keep">Keep current classification</option>';
 html+=option('transfer','Transfers','Transfer · exclude from income and spending')+
       option('loan_principal','Transfers','Loan principal')+option('investment','Investments','Investment');
 for(const g of state.category_groups){
  if(g.type==='movement'||(!incoming&&g.type!=='spending'))continue;
  const kind=!incoming?'expense':g.type==='income'?'income':'refund';
  html+=`<optgroup label="${esc((kind==='refund'?'Refund · ':'')+g.name)}">${g.children.map(c=>option(kind,c.id,c.name)).join('')}</optgroup>`;
 }
 return html;
}

extraViews.historyReview=function(){
 const data=historyQueues(),cursor=historyCursor;
 if(cursor.scope!==reportScope){cursor.scope=reportScope;cursor.index=0;}
 const names={wires:'Wires',global:'Global transfers',other:'Other expenses',reviewed:'Reviewed'};
 const rows=data.queues[cursor.tab].sort((a,b)=>(cursor.order==='largest'?Math.abs(Number(b.amount))-Math.abs(Number(a.amount)):0)||b.date.localeCompare(a.date)||a.id.localeCompare(b.id));
 cursor.index=Math.max(0,Math.min(cursor.index,rows.length-1));
 const t=rows[cursor.index],matches=t?historyMatches(t,data):[];
 const controls=`<div class="hr-controls"><button class="secondary" data-page="aiReview">AI review</button>${Object.entries(names).map(([key,name])=>`<button data-hr-tab="${key}" class="${key===cursor.tab?'primary':'secondary'}" aria-pressed="${key===cursor.tab}">${name} · ${data.queues[key].length}</button>`).join('')}
 <select aria-label="Sort review" id="hr-order"><option value="newest">Newest first</option><option value="largest" ${cursor.order==='largest'?'selected':''}>Largest first</option></select></div>`;
 if(!t)return controls+`<section class="card"><div class="card-body">No entries in this queue for ${esc(label(reportScope))}. Linked transfers appear under <button class="link-button" data-page="matching">Transfers & duplicates</button>.</div></section>`;
 return controls+`<section class="card hr-review">
 <div class="card-head"><h2>${names[cursor.tab]} · ${cursor.index+1} of ${rows.length}</h2><span>${esc(label(reportScope))}</span></div>
 <form class="card-body" id="hr-review" data-id="${esc(t.id)}">
 <div class="hr-columns">${historyCard(t)}
 <div class="hr-comparison">${matches.length?`<strong>Possible opposite entries · ${matches.length}</strong>
 <p class="help">Check the recipient and purpose. Linking changes both entries to Transfers.</p>
 ${matches.map(u=>`<label class="hr-pair"><input type="radio" name="action" value="${esc(u.id)}" required>Link this entry${routeHint(t,u,data.routes)}${historyCard(u)}</label>`).join('')}`:
 `<strong>No offsetting entry in this view</strong><p class="help">Maal checks approved accounts for the opposite amount within three days. ${reportScope==='household'?'Check statements under Reports → Review tools.':'Use Household to compare across owners.'}</p>`}</div></div>
 <label class="hr-choice">${matches.length?'<input type="radio" name="action" value="" required>':' ' }Review only this entry
 <select name="treatment" aria-label="Accounting treatment">${historyOptions(t)}</select></label>
 <p class="help">Linked transfers are excluded from income and spending. Reopen saved decisions in Reviewed or unlink a pair in Transfers & duplicates.</p>
 <div class="hr-controls"><button type="button" class="secondary" data-hr-step="-1" ${cursor.index?'':'disabled'}>Back</button>
 <button type="button" class="secondary" data-hr-step="1" ${rows.length<2?'disabled':''}>Skip for now</button>
 <button type="submit" class="primary">Save & next</button></div></form></section>`;
};

document.addEventListener('click',e=>{
 const b=e.target.closest('[data-hr-tab],[data-hr-step]');
 if(!b)return;
 if(b.dataset.hrTab){historyCursor.tab=b.dataset.hrTab;historyCursor.index=0;}
 else historyCursor.index=(historyCursor.index+Number(b.dataset.hrStep))%historyQueues().queues[historyCursor.tab].length;
 render();
});
document.addEventListener('change',e=>{
 if(e.target.id==='hr-order'){historyCursor.order=e.target.value;historyCursor.index=0;render();}
 const form=e.target.closest('#hr-review');
 if(!form)return;
 if(e.target.name==='treatment'&&form.elements.action)form.querySelector('input[value=""]').checked=true;
 if(e.target.name==='action'&&e.target.value)form.elements.treatment.value='';
});
document.addEventListener('submit',async e=>{
 const f=e.target;if(f.id!=='hr-review')return;
 e.preventDefault();
 const submit=f.querySelector('[type="submit"]');
 if(submit.disabled)return;
 if(amountsHidden){announce('Show amounts before saving a review.',true);return;}
 const fields=new FormData(f),other=fields.get('action'),value=fields.get('treatment');
 if(!other&&!value){announce('Select a matching entry or an accounting treatment.',true);return;}
 const [kind,category]=value.split('|');
 const action=other?'pair':value==='keep'?'keep':'assign';
 if(other&&!window.confirm('Link the two selected entries and replace both classifications with Transfers?'))return;
 submit.disabled=true;
 try{
  await api('/api/history/review','POST',{id:f.dataset.id,action,other,kind,category});
  if(historyCursor.tab==='reviewed')historyCursor.index++;
  await refresh();
  announce(other?'Linked both transfer entries.':'Review saved.');
 }catch(err){announce(err.message,true);}finally{submit.disabled=false;}
});
