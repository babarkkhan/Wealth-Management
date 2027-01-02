'use strict';
const simpleFields={education:'Education',travel:'Vacation',annual:'Insurance & giving'};
const simpleFunds=['education','travel','annual'];
const simpleIcons={
 education:'M2 9l10-5 10 5-10 5L2 9Zm4 2v6q6 5 12 0v-6m4-2v7',
 travel:'M10 9 2 14v2l8-2v4l-3 2v1l5-1 5 1v-1l-3-2v-4l8 2v-2l-8-5V4a2 2 0 0 0-4 0Z',
 annual:'M4 4h16v17H4zM8 2v5m8-5v5M4 10h16m-12 5h3m3 0h2'
};
let simpleStarted=false,showEmergency=false;
function simpleStart(){
 if(simpleStarted||reportScope!=='household')return;
 simpleStarted=true;
 const current=localDate().slice(0,7),years=Object.keys(state.flex_plans||{}).sort();
 const next=years.find(y=>y>current.slice(0,4));
 if(!years.includes(current.slice(0,4))&&next&&budgetMonth===current)budgetMonth=next+'-01';
}
function simplePlanSummary(p){
 const v=p.plan;
 return `<section class="card"><div class="card-head"><h2>Household plan</h2><button class="secondary" data-simple-month="${p.simple_months.at(-1)}">Open budget</button></div>
 <div class="card-body"><div class="stats">${[['Total Income',v.income],['Spending',v.spending],['Allocations',v.fixed_allocations],['Unassigned',v.surplus]].map(([name,n])=>`<div class="stat"><span>${name}</span><strong>${budgetMoney(n)}</strong></div>`).join('')}</div>
 <p class="help">The simple budget replaces older household limits and allocations in its plan year. Older records remain below.</p>
 ${wsButton('plan','','Add plan / history',true)}</div></section>`;
}
function planRollup(data,period,id){
 const [,label,items]=data.layout.groups.find(([key])=>key===id);
 const months=data.simple?.months||data.group_history;
 const keys=Object.keys(months).filter(k=>k.startsWith(period));
 const plan=data.simple?data.layout.lines:null;
 const names=new Map(items);
 const lines=items.map(([key,name])=>({key,name,amount:0,count:0,
  planned:plan?keys.reduce((n,k)=>n+plan[k][key],0):null}));
 const total={key:'all',name:'Total',amount:0,count:0,planned:plan?lines.reduce((n,r)=>n+r.planned,0):null};
 const parent={key:'parent',name:'Group only',planned:null,amount:0,count:0};
 const lookup=new Map(lines.map(r=>[r.key,r]));
 const records=new Map();
 for(const k of keys){
  const r=months[k];
  for(const uid of r.activity[id]||[]){
   const detail=r.detail[uid];
   if(!detail)continue;
   const line=lookup.get(detail.line)||parent;
   const cents=Math.round(Number(detail.amount)*100);
   line.amount+=cents;line.count++;total.amount+=cents;total.count++;
   records.set(uid,{...detail,key:line.key});
  }
 }
 if(parent.count)lines.push(parent);
 return {label,lines,total,records,names,partial:keys.some(k=>months[k].partial)};
}
function planHistory(data){
 const period=budgetMode==='month'?budgetMonth:data.year;
 return `<details class="card bm-more sf-history"><summary>Budget groups · ${budgetMode==='month'?fundMonthLabel(period):period}</summary>
 ${data.layout.groups.map(([id,name])=>{
  const {total}=planRollup(data,period,id);
  return `<button class="sf-line" data-plan-group="${id}" data-period="${period}"><span>${name}</span><b>${budgetMoney(total.amount/100)}</b>${icon('arrow')}</button>`;
 }).join('')}</details>`;
}
// Compare posted group activity in cents. Income and savings are not spending limits.
function planComparison(data,key){
 const {layout,simple}=data,month=simple.months[key],asOf=simple.as_of.slice(0,7);
 const future=key>asOf;
 const rows=layout.groups.map(([id,label,items])=>{
  const planned=planSum(layout.lines[key],items.map(([k])=>k));
  const amount=Math.round(Number(month.groups[id]||0)*100);
  return {id,label,planned,amount};
 });
 const spending=rows.filter(r=>!['income','savings'].includes(r.id));
 const total=spending.reduce((t,r)=>({planned:t.planned+r.planned,amount:t.amount+r.amount}),{planned:0,amount:0});
 const over=future||month.partial?[]:spending.filter(r=>r.amount>r.planned*100);
 return {spending,over,total,other:rows.filter(r=>!spending.includes(r)),future,past:key<asOf,partial:month.partial};
}
function planDifference(r,past,exact=false){
 if(r.planned==null)return '';
 const left=r.planned*100-r.amount;
 if(!r.planned&&!r.amount)return 'No budget';
 if(!left)return 'At budget';
 const money=exact||Math.abs(left)<100?cash:budgetMoney;
 const value=money(Math.abs(left)/100);
 return left<0?value+' over':value+(past?' under':' left');
}
function planReview(data,key,pool){
 const {spending,over,total,other,future,past,partial}=planComparison(data,key);
 const diff=r=>future?'':partial?'Incomplete':planDifference(r,past);
 const isOver=r=>!future&&!partial&&r.amount>r.planned*100;
 const item=r=>{
  const expense=spending.includes(r);
  const badge=expense?diff(r):'';
  return `<button class="sf-target" data-plan-group="${r.id}" aria-haspopup="dialog" data-over="${expense&&isOver(r)}">
   <span class="sf-target-title">${esc(r.label)}</span>
   ${badge?`<span class="sf-status">${badge}</span>`:''}
   <span class="sf-target-values">${future?'':budgetMoney(r.amount/100)+' posted · '}${budgetMoney(r.planned)} planned</span>
   ${expense&&!future&&!partial?budgetMeter({budget:r.planned,actual:r.amount/100}):''}
   ${icon('arrow')}</button>`;
 };
 return `<section class="card sf-spending">
  <div class="sf-spending-head" data-over="${isOver(total)}">
   <h2>${future?'Planned spending':'Spending'}</h2><strong>${future?budgetMoney(total.planned):diff(total)}</strong>
   ${future?'':`<span>${budgetMoney(total.amount/100)} posted of ${budgetMoney(total.planned)} planned</span>`}
  </div>
  ${over.length?`<div class="sf-switch" role="group" aria-label="Spending groups">
   <button data-sf-filter="all" aria-pressed="true">All groups</button>
   <button data-sf-filter="over" aria-pressed="false">Over budget (${over.length})</button>
  </div>`:''}
  <div class="sf-targets">${spending.map(item).join('')}</div>
 </section>
 <div class="sf-aside"><section class="card sf-plan">
  <h2>Income &amp; savings</h2>${other.map(item).join('')}
  ${simpleBalance(data.simple.months[key].plan.left)}
 </section>${pool}</div>`;
}
function planActivity(id,period=budgetMonth){
 let data=budgetCache.data,filter='all',limit=40;
 const years=[...new Set([data.year,...state.transactions.filter(transactionInScope).map(t=>t.date.slice(0,4))])].sort().reverse();
 const label=data.layout.groups.find(([k])=>k===id)[1];
 modal(label,`<section id="sf-activity">
 <div class="sf-detail-head"><select aria-label="Activity period"><option value="${budgetMonth}">${fundMonthLabel(budgetMonth)}</option>
 ${years.map(y=>`<option value="${y}">Full year · ${y}</option>`).join('')}</select>
 ${data.simple?'<button class="link-button" data-simple-edit="'+id+'">Edit plan</button>':''}</div>
 <div role="status" class="sf-saved"></div><div class="sf-detail-body"></div></section>`);
 const root=$('#sf-activity'),body=root.querySelector('.sf-detail-body'),picker=root.querySelector('select');
 picker.value=period;
 let largest=false;
 $('#modal').scrollTop=0;
 function draw(){
  const edit=root.querySelector('[data-simple-edit]');
  if(edit)edit.hidden=period!==budgetMonth;
  const {lines,total,records,names,partial}=planRollup(data,period,id);
  const today=data.simple?.as_of||localDate(),current=today.slice(0,period.length);
  const future=period>current;
  if(!lines.some(r=>r.key===filter))filter='all';
  const selected=lines.find(r=>r.key===filter)||total;
  const showPlan=total.planned!==null;
  const compare=showPlan&&!future&&!partial&&id!=='income'&&id!=='savings';
  const status=r=>compare&&r.planned!==null?`<span class="sf-status" data-over="${r.amount>r.planned*100}">${planDifference(r,period<current,true)}</span>`:'';
  const row=r=>`<button class="sf-split" data-line="${r.key}" aria-pressed="${r.key===filter}">
   <span>${esc(r.name)}${r.count?' <small>('+r.count+')</small>':''}${status(r)}</span>
   ${showPlan?'<span>'+budgetMoney(r.planned)+'</span>':''}<b>${future?'—':cash(r.amount/100)}</b></button>`;
  const matches=planPostings().filter(t=>records.has(t.id)&&(filter==='all'||records.get(t.id).key===filter));
  const size=t=>Math.abs(Number(records.get(t.id).amount));
  matches.sort((a,b)=>(largest?size(b)-size(a):0)||b.date.localeCompare(a.date));
  const visible=lines.filter(r=>showPlan||r.count);
  const expanded=body.querySelector('details')?.open??visible.length<=4;
  body.innerHTML=`<details class="sf-lines" ${expanded?'open':''}>
  <summary>Subcategories${filter==='all'?'':' · '+esc(selected.name)}</summary>
  <div class="sf-breakdown ${showPlan?'':'sf-no-plan'}">
  <div class="sf-split"><span>Subcategory</span>${showPlan?'<span>Planned</span>':''}<span>Posted</span></div>
  ${row(total)}${visible.map(row).join('')}</div></details>
  ${partial?'<p class="warning">Missing conversions. Totals are incomplete.</p>':''}
  ${id==='savings'?'<p class="help">Posted amounts include trips and giving. Savings transfers stay outside spending.</p>':''}
  <div class="sf-matches">
  <div class="sf-ledger-head">
   <h3 tabindex="-1">${esc(filter==='all'?'All':selected.name)} · ${matches.length} transaction${matches.length===1?'':'s'}</h3>
   ${matches.length>1?`<select data-order aria-label="Sort transactions"><option value="date">Newest</option><option value="size" ${largest?'selected':''}>Largest</option></select>`:''}
  </div>
  ${future?'':`<div class="sf-net"><span>Net posted <b>${cash(selected.amount/100)}</b></span>${status(selected)}</div>`}
  ${matches.slice(0,limit).map(t=>{
   const d=records.get(t.id),account=state.accounts.find(a=>a.id===t.account_id);
   const options=d.choices.length?`<select aria-label="Budget line for ${esc(t.description)}" data-refine="${esc(t.id)}">
    <option value="">Group only</option>${d.choices.map(k=>`<option value="${k}" ${d.line===k?'selected':''}>${esc(names.get(k))}</option>`).join('')}</select>`:'';
   const signed=Number(d.amount)*(id==='income'?1:-1);
   return `<article><button data-posting="${esc(t.receiptParent||t.id)}"><strong>${esc(t.description)}</strong>
   <b class="${signed<0?'sf-outflow':'sf-inflow'}">${cash(signed)}</b>
   <small>${wealthDate(t.date)} · ${esc(account?.name||'')} · ${t.kind==='refund'?'Refund · ':''}${esc(!options&&d.line?names.get(d.line):t.category)}${account&&account.currency!=='USD'?' · '+cash(t.amount,account.currency):''}</small>${icon('arrow')}</button>${options}</article>`;
  }).join('')||'<p class="subtle">No posted transactions for this selection.</p>'}
  ${matches.length>limit?'<button class="secondary" data-show-more>Show more</button>':''}</div>`;
 }
 function busy(value){
  root.querySelectorAll('button,select').forEach(el=>el.disabled=value);
  root.setAttribute('aria-busy',String(value));
 }
 root.addEventListener('click',event=>{
  const b=event.target.closest('button');if(!b)return;
  if(b.dataset.posting){
   const dialog=$('#modal'),prior=dialog.scrollTop;
   transactionModal(b.dataset.posting);
   const form=$('#transaction-form');
   if(!form)return;
   const back=document.createElement('button');
   back.className='link-button sf-return';
   back.textContent='‹ Back to '+label;
   back.onclick=()=>{
    if(data.revision!==state.revision){formError(Error('Activity changed. Reopen this group to continue.'));return;}
    $('#modal-title').textContent=label;
    back.remove();form.replaceWith(root);
    $('#form-error')?.classList.add('hidden');
    dialog.scrollTop=prior;
    b.focus({preventScroll:true});
   };
   form.before(back);
   dialog.scrollTop=0;
   back.focus();
   return;
  }
  if(b.dataset.line){
   filter=filter===b.dataset.line?'all':b.dataset.line;limit=40;draw();
   body.querySelector('[data-line="'+filter+'"]')?.focus({preventScroll:true});
   body.querySelector('details').open=true;
   if(filter!=='all')body.querySelector('.sf-matches article')?.scrollIntoView({block:'nearest'});
  }
  if('showMore' in b.dataset){limit+=40;draw();}
 });
 root.addEventListener('change',async event=>{
  const input=event.target,uid=input.dataset.refine;
  if(input.hasAttribute('data-order')){
   largest=input.value==='size';limit=40;draw();
   body.querySelector('[data-order]')?.focus({preventScroll:true});
   return;
  }
  const next=input===picker?picker.value:period;
  const key=next.slice(0,4),prior=$('#modal').scrollTop;
  busy(true);
  try{
   if(uid){
    if(data.revision!==state.revision)throw Error('Activity changed. Reopen this group to continue.');
    await api('/api/planning/detail','POST',{id:uid,parent:id,line:input.value||null});
    budgetCache=null;await refresh();
   }
   if(uid||key!==data.year){
    const response=await api('/api/planning/year?month='+key+'-01&scope=household');
    if(response.revision!==state.revision)throw Error('Activity changed. Reopen this group to continue.');
    data=response;
   }
   if(!root.isConnected)return;
   period=next;
   if(!uid){filter='all';limit=40;}
   draw();
   const status=root.querySelector('.sf-saved');
   status.textContent=uid?'Saved':'';
   clearTimeout(root.savedTimer);
   if(uid){
    $('#modal').scrollTop=prior;
    root.savedTimer=setTimeout(()=>{status.textContent='';},2000);
   }
   $('#form-error')?.classList.add('hidden');
  }catch(error){
   if(root.isConnected){picker.value=period;draw();formError(error);}
  }finally{busy(false);}
 });
 draw();
}
function planTransactionMoney(t){
 const code=state.accounts.find(a=>a.id===t.account_id)?.currency||'USD';
 return privateText(new Intl.NumberFormat('en-US',{style:'currency',currency:code,maximumFractionDigits:0}).format(Number(t.amount)));
}
function simpleBalance(value){
 return `<div class="sf-total ${Number(value)<0?'deficit':''}"><span>${Number(value)<0?'Monthly shortfall':'Unassigned this month'}</span><b>${budgetMoney(Math.abs(Number(value)))}</b></div>`;
}
function simpleBudget(y,month){
 if(showEmergency)requestAnimationFrame(()=>document.querySelector('.sf-emergency')?.scrollIntoView({block:'start'}));
 const s=y.simple,c=s.config,r=s.months[month.month],a=c.months[month.month];
 const future=month.month>s.as_of.slice(0,7),posted=Number(r.spent.everyday||0),pending=Number(r.pending.everyday||0);
 const next=Object.entries(c.bills).filter(([k,b])=>b.date>=s.as_of).sort((a,b)=>a[1].date.localeCompare(b[1].date))[0];
 const tabs=Object.keys(s.months).map((key,i)=>{
  const m=s.months[key];
  return `<button class="bm-line" data-bm-month="${key}"><b>${budgetNames[i]}</b><span>${budgetMoney(c.months[key].everyday)}</span><span>${budgetMoney(key>s.as_of.slice(0,7)?null:Number(m.spent.everyday||0)+Number(m.pending.everyday||0))}</span><span>${budgetMoney(key>s.as_of.slice(0,7)?null:m.left)}</span></button>`;
 }).join('');
 const fund=(f)=>{
  const info=r.funds[f],bill=c.bills[f];
  return `<button class="sf-fund" data-simple-activity="${f}">
   <span class="sf-symbol ${f}"><svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"><path d="${simpleIcons[f]}"/></svg></span>
   <span class="sf-fund-name">${simpleFields[f]}</span>${icon('arrow')}
   <strong>${budgetMoney(a[f])}<small> / mo</small></strong>
   <span>Year target <b>${budgetMoney(s.annual[f])}</b></span>
   <span>${future?'January opening':'Fund balance'} <b>${budgetMoney(future?c.opening[f]||0:info.balance)}</b></span>
   ${bill?`<small>${wealthDate(bill.date,true)} · ${budgetMoney(bill.amount)}</small>`:''}</button>`;
 };
 const pool=`<section class="card sf-pool">
 <h2>${future?'Flexible spending limit':Number(r.left)<0?'Over flexible limit':'Flexible spending left'}</h2>
 <button class="sf-value" data-simple-activity="everyday">${budgetMoney(Math.abs(Number(r.left)))} ${icon('arrow')}</button>
 <div class="sf-meter">${future?'':budgetMeter({budget:a.everyday,actual:posted+pending})}</div>
 <div class="sf-stats">${(future?[['Weekly pace',Number(a.everyday)*12/52],['Annual limit',s.annual.everyday]]:[['Spent',posted],['Pending',pending],['Monthly limit',a.everyday]]).map(([name,v])=>`<div><span>${name}</span><b>${budgetMoney(v)}</b></div>`).join('')}</div>
 <button class="link-button" data-simple-activity="everyday">${future?'What’s included?':'View spending'} ${icon('arrow')}</button>
 </section>`;
 return `<div class="bm sf">
 <div class="budget-toolbar"><div class="section-actions"><button class="secondary" aria-label="Previous month" data-budget-step="-1">‹</button>
 <input aria-label="Budget month" id="budget-month" type="month" min="1900-01" max="2100-12" value="${month.month}">
 <button class="secondary" aria-label="Next month" data-budget-step="1">›</button></div>
 <button class="primary" data-simple-edit>${icon('edit')} Edit plan</button></div>
 ${r.unknown||r.partial||s.account_missing?`<div class="warning">${r.partial?'Missing conversions. ':''}${s.account_missing?'Check the allowance account. ':''}${r.unknown?`<button class="link-button" data-budget-review="transactions" data-mode="review">Review unclassified activity (${r.unknown})</button>`:''}</div>`:''}
 <div class="sf-top">${planReview(y,month.month,pool)}</div>
 <div class="bm-head"><h2>Annual funds</h2></div>
 ${next?`<div class="sf-next">Next · ${simpleFields[next[0]]} · ${wealthDate(next[1].date,true)} · ${Number(s.gaps[next[0]])>0?budgetMoney(s.gaps[next[0]])+' needed':'Covered on schedule'}</div>`:''}
 <div class="sf-funds">${simpleFunds.map(fund).join('')}</div>
 <details class="card bm-more"><summary>${y.year} at a glance</summary>
 <div class="bm-stats">${[['Total Income',s.totals.income],['Spending',s.totals.spending],['IRA & cash savings',s.totals.retirement],['Unassigned',s.totals.left]].map(([name,v])=>`<div><span>${name}</span><strong>${budgetMoney(v)}</strong></div>`).join('')}</div>
 <div class="bm-line bm-labels"><span>Month</span><span>Limit</span><span>Used</span><span>Left</span></div>${tabs}</details>
 <details class="card bm-more sf-emergency" ${showEmergency?'open':''}><summary>Emergency fund</summary>${fundCard(y.emergency)}</details></div>`;
}
function planPostings(){
 if(!state.receipt_lines||!Object.keys(state.receipt_lines).length)return state.transactions;
 return state.transactions.flatMap(t=>state.receipt_lines[t.id]?.map((row,i)=>({...t,...row,id:t.id+'~'+i,receiptParent:t.id,description:row.title}))||[t]);
}
function simpleActivity(key){
 const s=budgetCache.data.simple,annual=simpleFunds.includes(key),mc=s.months[budgetMonth];
 const ids=new Set(Object.entries(s.months).filter(([k])=>annual?k<=budgetMonth:k===budgetMonth).flatMap(([,r])=>r.entries[key]||[]));
 const txs=planPostings().filter(t=>ids.has(t.id)).sort((a,b)=>b.date.localeCompare(a.date));
 const notes={
  everyday:'This monthly limit covers flexible spending, including food, transport, memberships, household purchases, healthcare and personal expenses. Fixed commitments and annual funds are separate.',
  travel:'Flights and accommodation share one fund. Local transport stays in everyday spending.',
  education:'Education payments use the school fund.',
  annual:'Insurance, giving, taxes and bank fees share one fund.',
  support:'External family support payments.',
  allowance:'Transfers between your accounts are excluded. Purchases from the designated allowance account count here once.',
  home:'Housing, household help and utilities.'
 };
 modal(simpleFields[key]||'Monthly spending limit',`<p>${notes[key]}</p><p class="help">${annual?'Year to date through ':''}${fundMonthLabel(budgetMonth)}</p>
 ${annual?'':`<div class="sf-total">Flexible spending <b>${budgetMoney(s.config.months[budgetMonth].everyday)}</b></div><div class="sf-total">All planned spending <b>${budgetMoney(mc.plan.spending)}</b></div>`}
 ${annual?`<div class="sf-total">Posted spending <b>${budgetMoney(mc.funds[key].spent)}</b></div>
 <p class="help">Planned balance includes the opening amount and contributions on each funding day, less posted costs.</p>
 <button class="link-button" data-simple-edit="${key==='annual'?'bills':key}">Edit contribution</button>`:''}
 <div class="sf-detail">${txs.map(t=>`<div class="row"><div><strong>${esc(t.description)}</strong><small>${esc(t.date)} · ${esc(t.category)}${t.status==='pending'?' · Pending':''}</small></div><strong>${planTransactionMoney(t)}</strong></div>`).join('')||'<p class="subtle">No activity yet.</p>'}</div>`);
}
// Whole dollars, deterministic largest remainders. The annual total is authoritative.
function planSplit(total,weights){
 const sum=weights.reduce((a,b)=>a+b,0);
 const raw=weights.map(w=>sum?total*w/sum:total/weights.length);
 const parts=raw.map(Math.floor);
 const order=parts.map((n,i)=>i).sort((a,b)=>(raw[b]-parts[b])-(raw[a]-parts[a]));
 for(let n=total-parts.reduce((a,b)=>a+b,0);n>0;n--)parts[order[n-1]]++;
 return parts;
}
function planSum(row,keys){return keys.reduce((v,key)=>v+row[key],0);}
function planDraft(layout,month,span,edits){
 const groups=structuredClone(layout.groups),rows=structuredClone(layout.lines);
 const keys=Array.from({length:12},(_,i)=>month.slice(0,5)+String(i+1).padStart(2,'0'));
 const active=keys.filter(key=>span==='year'||key===month||span==='forward'&&key>month);
 const education=groups.find(([id])=>id==='education')[2];
 const fields=id=>groups.find(([k])=>k===id)?.[2].map(([k])=>k)||[id];
 for(const key of keys)rows[key]??=Object.fromEntries(groups.flatMap(([, ,items])=>items.map(([k])=>[k,0])));
 for(const edit of edits){
  if(edit.children){
   const before=fields('education');
   education.splice(0,education.length,...Array.from({length:edit.children},(_,i)=>education[i]||['child'+(i+1),'Child '+(i+1)]));
   for(const row of Object.values(rows)){
    const total=planSum(row,before);
    const values=before.map(k=>row[k]);
    const even=Math.max(...values)-Math.min(...values)<=1;
    const parts=planSplit(total,fields('education').map(k=>even?1:(row[k]??total/before.length)));
    before.forEach(k=>delete row[k]);
    education.forEach(([k],i)=>row[k]=parts[i]);
   }
   continue;
  }
  const parts=fields(edit.id);
  const fixed=keys.reduce((v,k)=>v+(active.includes(k)?0:planSum(rows[k],parts)),0);
  if(edit.annual&&edit.value<fixed)throw Error('At least $'+fixed.toLocaleString('en-US')+' is already planned outside these months. Choose the whole year to change it.');
  const targets=edit.annual?planSplit(edit.value-fixed,active.map(()=>1)):active.map(()=>edit.value);
  active.forEach((key,i)=>{
   const row=rows[key],weights=parts.map(k=>row[k]);
   if(edit.id==='income'&&!weights.some(Boolean))weights[0]=1;
   if(edit.id==='education'&&Math.max(...weights)-Math.min(...weights)<=1)weights.fill(1);
   const split=planSplit(targets[i],weights);
   parts.forEach((k,j)=>row[k]=split[j]);
  });
 }
 const annual={};
 for(const row of Object.values(rows))for(const [k,v] of Object.entries(row))annual[k]=(annual[k]||0)+v;
 const left=row=>groups.reduce((total,[id])=>total+(id==='income'?1:-1)*planSum(row,fields(id)),0);
 return {rows,groups,fields,annual,left,children:education.length};
}
function planEditorGrid(f,layout,month,focus){
 const grid=f.querySelector('#sf-grid'),notice=f.querySelector('#sf-notice');
 const edits=[],expanded=new Set();
 const labels=new Map(layout.groups.find(([k])=>k==='education')[2]);
 const span=()=>f.elements.namedItem('span')?.value||'year';
 let invalid=null,draft=planDraft(layout,month,span(),edits),typing=null;
 const primary=layout.groups.find(([k,,items])=>k===focus||items.some(([id])=>id===focus));
 if(primary&&(primary[2].length>1||primary[0]==='education'))expanded.add(primary[0]);
 const draw=()=>{
  const line=(id,name,parent,canOpen=false)=>{
   const child=/^child\d+$/.test(id);
   const title=esc(child?(labels.get(id)||name):name);
   const label=child?`<input type="text" class="sf-child-name" maxlength="40" aria-label="Rename child ${id.slice(5)}" data-child="${id}" value="${title}" placeholder="Child ${id.slice(5)}">`:
    canOpen?'<button type="button" data-expand="'+id+'" aria-expanded="'+expanded.has(id)+'">'+icon('arrow')+title+'</button>':'<span>'+title+'</span>';
   const input=annual=>'<label><input type="text" inputmode="numeric" autocomplete="off" class="private-input" aria-label="'+title+(annual?' annual':' monthly')+'" data-id="'+id+'" data-period="'+(annual?'annual':'month')+'" name="'+id+(annual?'_year':'')+'"></label>';
   return '<div class="sf-gridrow '+(parent?'sf-parent':'sf-child')+'">'+label+input(false)+input(true)+'</div>';
  };
  grid.innerHTML=draft.groups.map(([id,label,items])=>{
   const children=expanded.has(id)?items.map(([k,n])=>line(k,n,false)).join(''):'';
   const tools=id==='education'&&expanded.has(id)?'<div class="sf-child-tools"><button type="button" data-count="1" '+(items.length>=30?'disabled':'')+'>+ Add child</button><button type="button" data-count="-1" '+(items.length<=1?'disabled':'')+'>− Remove last</button></div>':'';
   return '<section>'+line(id,label,true,items.length>1||id==='education')+children+tools+'</section>';
  }).join('');
 };
 function refreshGrid(except){
  for(const input of grid.querySelectorAll('input[data-id]')){
   if(input===except)continue;
   const row=input.dataset.period==='annual'?draft.annual:draft.rows[month];
   input.value=planSum(row,draft.fields(input.dataset.id)).toLocaleString('en-US');
  }
  const pair=[draft.left(draft.rows[month]),draft.left(draft.annual)];
  const output=f.querySelector('#sf-preview');
  output.innerHTML='<span>'+(pair.some(v=>v<0)?'Balance':'Unassigned')+'</span>'+pair.map(v=>'<b class="'+(v<0?'deficit':'')+'">'+budgetMoney(v)+'</b>').join('');
 }
 function calculate(except){
  try{
   draft=planDraft(layout,month,span(),edits);
   notice.textContent='';invalid=null;
   refreshGrid(except);
  }catch(error){notice.textContent=error.message;invalid=except||invalid;}
 }
 function saveEdit(input){
  if(invalid&&invalid!==input){
   if(invalid.dataset.id!==input.dataset.id){invalid.focus();return;}
   if(typing===invalid)edits.pop();
   typing=null;invalid=null;
  }
  const raw=input.value.replace(/[$,\s]/g,'');
  if(!/^\d{0,10}$/.test(raw)||Number(raw)>1e9){
   invalid=input;notice.textContent='Enter a whole dollar amount from 0 to 1 billion.';return;
  }
  if(typing!==input){typing=input;edits.push({});}
  edits[edits.length-1]={id:input.dataset.id,value:Number(raw),annual:input.dataset.period==='annual'};
  calculate(input);
 }
 grid.addEventListener('focusin',e=>{if(e.target.matches('input'))e.target.select();});
 grid.addEventListener('input',e=>{
  const input=e.target,key=input.dataset.child;
  if(!key){saveEdit(input);return;}
  labels.set(key,input.value);
  for(const amount of input.parentElement.querySelectorAll('[data-id]')){
   amount.setAttribute('aria-label',(input.value.trim()||'Child '+key.slice(5))+(amount.dataset.period==='month'?' monthly':' annual'));
  }
 });
 grid.addEventListener('focusout',e=>{
  if(!invalid)typing=null;
  if(!notice.textContent)refreshGrid();
 });
 grid.addEventListener('click',e=>{
  const b=e.target.closest('button');if(!b)return;
  if(invalid){invalid.focus();return;}
  if(b.dataset.expand){
   const id=b.dataset.expand;
   if(expanded.has(id))expanded.delete(id);else expanded.add(id);
   const top=b.getBoundingClientRect().top;
   if(notice.textContent)return;
   draw();refreshGrid();
   const target=grid.querySelector('[data-expand="'+id+'"]');
   $('#modal').scrollTop+=target.getBoundingClientRect().top-top;
   target.focus({preventScroll:true});
  }else if(b.dataset.count&&!notice.textContent){
   edits.push({children:draft.children+Number(b.dataset.count)});
   draft=planDraft(layout,month,span(),edits);draw();refreshGrid();
  }
 });
 f.elements.namedItem('span')?.addEventListener('change',()=>{if(!invalid||!notice.textContent.startsWith('Enter'))calculate(invalid);});
 draw();refreshGrid();
 if(primary)f.elements.namedItem(focus)?.focus();
 return ()=>{
  if(notice.textContent)throw Error(notice.textContent);
  const custom=Object.fromEntries(draft.fields('education').map((k,i)=>{
   const name=(labels.get(k)||'').trim();
   return [k,name==='Child '+(i+1)?'':name];
  }));
  return {lines:draft.rows,children:draft.children,labels:custom};
 };
}
function budgetPreferences(){
 const years=Object.keys(state.flex_plans||{}).sort().reverse();
 if(!years.length)return '';
 return `<section class="card" id="sf-preferences"><div class="card-head"><h2>Budget settings</h2></div>
 <div class="card-body">${years.map(year=>`<div class="settings-row"><span>${esc(year)} · Allowance & annual funds</span><button class="link-button" data-plan-settings="${esc(year)}">Manage</button></div>`).join('')}</div></section>`;
}
function planSettings(year){
 const c=state.flex_plans?.[year],revision=state.revision;
 if(!c||!/^\d{4}$/.test(year))return;
 const accounts=state.accounts.filter(a=>!a.hidden&&!a.archived&&['checking','savings','debit'].includes(a.bank_type));
 const input=(id,label,v)=>`<label>${label}<input class="private-input" type="number" inputmode="numeric" name="${id}" step="1" min="0" required value="${Math.round(Number(v||0))}"></label>`;
 modal('Budget settings · '+year,`<form id="sf-settings">
 <h3>Allowance</h3>
 <div class="sf-edit"><label>Budget label<input type="text" name="allowance" maxlength="40" value="${esc(c.labels?.allowance||'')}" placeholder="Personal allowance"></label>
 <label>Bank account<select name="account"><option value="">No separate account</option>
 ${accounts.map(a=>`<option value="${esc(a.id)}" ${a.id===c.account?'selected':''}>${esc(a.name)}</option>`).join('')}
 ${c.account&&!accounts.some(a=>a.id===c.account)?'<option value="'+esc(c.account)+'" selected>Unavailable account</option>':''}</select></label></div>
 <p class="help">Purchases on this account use the allowance. Funding transfers stay excluded.</p>
 <details><summary>Opening balances & bill dates</summary>
 <label>Monthly funding day<input name="payday" type="number" required min="1" max="31" value="${c.payday}"></label>
 ${simpleFunds.map(k=>`<h3>${simpleFields[k]}</h3><div class="sf-edit">
 ${input('open_'+k,'January opening balance',c.opening[k])}
 ${input('bill_'+k,'Next bill',c.bills[k]?.amount)}</div>
 <label>Due date<input type="date" min="${year}-01-01" max="${year}-12-31" name="due_${k}" value="${c.bills[k]?.date||''}"></label>`).join('')}
 <label class="inline-check"><input type="checkbox" name="reserve" ${c.reserve?'checked':''}>Exclude these funds from emergency cash during ${year}</label>
 <p class="help">Keep these amounts out of the manual reserve to avoid counting them twice.</p></details>
 ${formFooter('Save settings')}</form>`);
 const f=$('#sf-settings'),initial=new FormData(f),read=k=>f.elements.namedItem(k).value;
 const changed=k=>read(k)!==initial.get(k);
 f.addEventListener('submit',async e=>{
  e.preventDefault();e.stopPropagation();
  const button=f.querySelector('[type=submit]');
  if(button.disabled)return;
  button.disabled=true;
  try{
   if(amountsHidden)throw Error('Show amounts before saving.');
   if(revision!==state.revision)throw Error('Settings changed. Reopen the editor.');
   const payload={month:year+'-01',span:'year',amounts:{},opening:{},bills:{},payday:Number(read('payday')),reserve:f.elements.namedItem('reserve').checked};
   if(changed('allowance'))payload.labels={allowance:read('allowance').trim()};
   if(changed('account'))payload.account=read('account')||null;
   for(const k of simpleFunds){
    const date=read('due_'+k),amount=read('bill_'+k);
    if(changed('open_'+k))payload.opening[k]=read('open_'+k);
    if(!changed('due_'+k)&&!changed('bill_'+k))continue;
    if(Boolean(date)!==(Number(amount)>0))throw Error('For '+simpleFields[k]+', enter both the next bill and its date, or clear the date and set the bill to zero.');
    payload.bills[k]=date?{date,amount}:null;
   }
   await api('/api/planning/simple','POST',payload);
   closeModal();budgetCache=null;await refresh();announce('Budget settings saved.');
  }catch(error){formError(error);}finally{button.disabled=false;}
 });
}
function simpleEditor(focus){
 const data=budgetCache.data,c=data.simple?.config,year=data.year;
 if($('#modal').open)closeModal();
 modal(c?'Edit monthly plan':'Simple budget · '+year,`<form id="simple-editor">
 <div class="sf-prefs">
 ${c?`<label>Apply changes to<select name="span">
 <option value="year">All of ${year}</option>
 ${budgetIndex()>0&&budgetIndex()<11?`<option value="forward" selected>${budgetNames[budgetIndex()]} – Dec ${year}</option>`:''}
 <option value="month" ${budgetIndex()===11?'selected':''}>${fundMonthLabel(budgetMonth)} only</option></select></label>`:
 `<span>All of ${year}</span>`}
 <label>Columns<select name="columns"><option value="both">Both</option><option value="month">Monthly</option><option value="annual">Annual</option></select></label></div>
 <div class="sf-gridrow sf-colhead"><span>Category · USD</span><span>Monthly</span><span>Annual</span></div>
 <div id="sf-grid"></div>
 <div id="sf-notice" role="alert"></div>
 <div class="sf-gridrow" id="sf-preview" aria-live="polite"></div>
 <p class="help">Enter either amount. Annual covers all of ${year}.</p>
 ${formFooter('Save plan')}</form>`);
 const f=$('#simple-editor'),item=k=>f.elements.namedItem(k),read=k=>item(k).value;
 const rev=data.revision,month=budgetMonth;
 const snapshot=planEditorGrid(f,data.layout,month,focus);
 item('columns').addEventListener('change',()=>f.dataset.columns=read('columns'));
 f.addEventListener('submit',async e=>{
  e.preventDefault();e.stopPropagation();
  const button=f.querySelector('[type=submit]');
  if(button.disabled)return;
  button.disabled=true;
  try{
   if(amountsHidden)throw Error('Show amounts before saving.');
   if(rev!==state.revision)throw Error('The plan changed. Reopen the editor.');
   const payload={month,span:c?read('span'):'year',...snapshot()};
   await api('/api/planning/simple','POST',payload);
   closeModal();budgetCache=null;await refresh();announce('Budget saved.');
  }catch(error){formError(error);}finally{button.disabled=false;}
 });
}
document.addEventListener('click',e=>{
 const button=e.target.closest?.('button');if(!button)return;
 if(button.dataset.page==='budget')showEmergency=button.classList.contains('home-fund');
 if(button.dataset.planSettings)planSettings(button.dataset.planSettings);
 if('simpleEdit' in button.dataset)simpleEditor(button.dataset.simpleEdit);
 if(button.dataset.sfFilter){
  const section=button.closest('.sf-spending');
  section.querySelectorAll('[data-sf-filter]').forEach(el=>el.setAttribute('aria-pressed',String(el===button)));
  section.querySelectorAll('[data-plan-group]').forEach(el=>el.hidden=button.dataset.sfFilter==='over'&&el.dataset.over!=='true');
 }
 if(button.dataset.planGroup)planActivity(button.dataset.planGroup,button.dataset.period);
 if(button.dataset.simpleActivity)simpleActivity(button.dataset.simpleActivity);
 if(button.dataset.simpleMonth){budgetMonth=button.dataset.simpleMonth;simpleStarted=true;setPage('budget');}
},true);
