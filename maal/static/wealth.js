'use strict';
Object.assign(iconPaths,{
 worthTable:'M3 4h18v16H3zM3 9h18M3 14h18M10 9v11',
 budget:'M3 6h18v14H3zM3 6l14-3v3M21 11h-6v5h6M17 13.5h.3',
 coverage:'M3 5h18v16H3zM7 3v4m10-4v4M3 10h18m-13 5 3 3 5-5',
 historyReview:'M3 12a9 9 0 1 0 3-6.7L3 8m0-5v5h5m4 0v5l3 2',
 matching:'M3 7h17l-4-4m5 14H4l4 4',rise:'M5 17 17 5M6 5h11v11',
 fall:'M6 6l12 12M7 18h11V7',flow:'M3 12h4l3-8 4 16 3-8h4'
});
const wealthDate=(day,year=false)=>new Intl.DateTimeFormat('en-US',{month:'short',day:'numeric',...(year?{year:'numeric'}:{}),timeZone:'UTC'}).format(new Date(day+'T12:00:00Z'));
const worthRanges={'1M':1,'3M':3,'6M':6,YTD:0,'1Y':12,'2Y':24};
const worthLabels={'1M':'1 month','3M':'3 months','6M':'6 months',YTD:'Year to date','1Y':'1 year','2Y':'2 years'};
const worthPrefs=typeof viewPreferences==='undefined'?{}:viewPreferences;
let worthRange=Object.hasOwn(worthRanges,worthPrefs.worthRange)?worthPrefs.worthRange:'1M';
let worthMode=worthPrefs.worthMode==='table'?'table':'chart';
const worthPageSize=8;
let worthPage=0,worthFullOnly=false;
function worthComparison(){
 return totals.worth_comparisons?.[worthStart(totals.end,worthRange)];
}
function worthCoverage(comparison){
 if(!comparison)return '';
 const all=totals.total_worth_history||totals.worth_history||[];
 const count=comparison.ids.length;
 const label=count===1?'1 account':count+' accounts';
 const toggle=worthFullOnly?'Compare '+label:'All accounts';
 const button=all.length?`<button type="button" data-worth-switch>${toggle}</button>`:'';
 if(worthFullOnly)return `<div class="worth-scope">All accounts since ${wealthDate(all[0].date,true)}${button}</div>`;
 const accounts=totals.accounts.filter(a=>!a.archived&&!a.hidden);
 const included=accounts.filter(a=>comparison.ids.includes(a.id)).map(a=>esc(a.name));
 const missing=accounts.filter(a=>!comparison.ids.includes(a.id)).map(a=>esc(a.name));
 if(totals.metal_value!=null)missing.push('Gold &amp; silver');
 return `<div class="worth-scope"><details><summary>${missing.length?'Partial history':'Monthly history'} · ${label}</summary>
  <p><b>Included</b> · ${included.join(', ')}</p>
  ${missing.length?`<p><b>Excluded</b> · ${missing.join(', ')}</p>`:''}
  <p>Each date uses the same accounts. Expand a date in Table to check balances and sources.</p></details>${button}</div>`;
}
function worthSources(p){
 const ids=worthComparison().ids;
 return p.parts.map((part,i)=>{
  const name=esc(totals.accounts.find(a=>a.id===ids[i]).name);
  const source=part.source==='reconstructed'?'Reconciled statement activity':part.source==='carried'?esc(part.provider||'Balance')+' from '+wealthDate(part.observed,true):esc(part.provider||'Recorded balance');
  return `<div><span>${name}<small>${source}</small></span><span>${cash(part.value)}</span></div>`;
 }).join('');
}
function worthStart(end,range){
 const [y,m,d]=end.split('-').map(Number);
 if(range==='YTD')return (y-1)+'-12-31';
 const month=m-1-worthRanges[range];
 const last=new Date(Date.UTC(y,month+1,0)).getUTCDate();
 return new Date(Date.UTC(y,month,Math.min(d,last))).toISOString().slice(0,10);
}
function displayedWorthHistory(){
 if(!worthFullOnly&&worthComparison())return worthComparison().points;
 const all=totals.total_worth_history||totals.worth_history||[];
 if(!all.length)return [];
 const start=worthStart(totals.end,worthRange);
 const points=all.filter(p=>p.date>=start);
 // A carried opening valuation uses only data that existed on the boundary.
 const baseline=all.findLast(p=>p.date<start);
 if(baseline&&points[0]?.date>start)points.unshift({...baseline,date:start});
 return points;
}
function worthMovement(current,prior,percent=true){
 if(!prior||!current||current.observed===prior.observed)return '<strong class="worth-unknown">—</strong>';
 const base=Math.round(Number(prior.value)*100);
 const diff=Math.round(Number(current.value)*100)-base;
 const sign=diff>0?'+':'';
 const rate=percent&&base>0?' ('+sign+(100*diff/base).toFixed(2)+'%)':'';
 return `<strong class="${diff<0?'loss':diff>0?'gain':'flat'}">${sign}${cash(diff/100)}${rate?privateText(rate):''}</strong>`;
}
function worthTable(points){
 const heading=points[0].parts?'Subtotal':'Net worth';
 const pageCount=Math.ceil(points.length/worthPageSize);
 worthPage=Math.min(worthPage,pageCount-1);
 const start=worthPage*worthPageSize,stop=Math.min(points.length,start+worthPageSize);
 const rows=points.slice(points.length-stop,points.length-start).reverse().map((p,i)=>{
  const prev=points[points.length-start-i-2];
  const day=wealthDate(p.date,true);
  const dateCell=p.parts?`<button type="button" data-worth-detail aria-expanded="false" aria-controls="worth-${p.date}">${day}</button>`:day;
  const detail=p.parts?`<tr id="worth-${p.date}" hidden><td colspan="3" class="worth-parts">${worthSources(p)}</td></tr>`:'';
  return `<tr><th scope="row">${dateCell}${p.observed!==p.date?`<small>From ${wealthDate(p.observed,true)}</small>`:''}</th><td>${cash(p.value)}</td><td>${worthMovement(p,prev,false)}</td></tr>${detail}`;
 }).join('');
 return `<table class="worth-table" aria-label="${heading} by date, newest first"><thead><tr><th scope="col">Date</th><th scope="col">${heading}</th><th scope="col" title="Change from the previous valuation">Change</th></tr></thead><tbody>${rows}</tbody></table>
 ${pageCount>1?`<div class="worth-pages"><button data-worth-page="-1" ${!start?'disabled':''}>← Newer</button><span aria-live="polite">${start+1}–${stop} of ${points.length}</span><button data-worth-page="1" ${stop===points.length?'disabled':''}>Older →</button></div>`:''}`;
}
function worthPanel(){
 const points=displayedWorthHistory();
 const switches=[['chart','Chart','flow'],['table','Table','worthTable']].map(([id,name,glyph])=>
  `<button data-worth-mode="${id}" aria-pressed="${worthMode===id}">${icon(glyph)}${name}</button>`).join('');
 const ranges=Object.keys(worthRanges).map(id=>`<button data-worth-range="${id}" aria-label="${worthLabels[id]}" aria-pressed="${id===worthRange}">${id}</button>`).join('');
 return `<div class="worth-toolbar"><div role="group" aria-label="Net worth view" class="worth-modes">${switches}</div>
  <div role="group" aria-label="Net worth range" class="worth-ranges">${ranges}</div></div>
  ${worthCoverage(worthComparison())}${worthPlot(points)}`;
}
document.addEventListener('click',e=>{
 const btn=e.target.closest?.('[data-worth-mode],[data-worth-range],[data-worth-page],[data-worth-switch],[data-worth-detail]');
 if(!btn)return;
 const host=btn.closest('.worth-panel');
 if(!host)return;
 if(btn.hasAttribute('data-worth-detail')){
  const row=host.querySelector('#'+btn.getAttribute('aria-controls'));
  row.hidden=!row.hidden;
  btn.setAttribute('aria-expanded',String(!row.hidden));
  return;
 }
 const switchScope=btn.hasAttribute('data-worth-switch');
 const {worthMode:mode,worthRange:range,worthPage:step}=btn.dataset;
 if(mode||range){
  if(mode)worthMode=mode;
  if(range){worthRange=range;worthFullOnly=false;}
  worthPage=0;
  if(typeof saveViewPreferences==='function')saveViewPreferences({worthRange,worthMode});
 }else if(switchScope){worthFullOnly=!worthFullOnly;worthPage=0;}else worthPage+=Number(step);
 host.innerHTML=worthPanel();
 const focus=switchScope?'[data-worth-switch]':mode?`[data-worth-mode="${mode}"]`:range?`[data-worth-range="${range}"]`:`[data-worth-page="${step}"]:enabled`;
 (host.querySelector(focus)||host.querySelector('[data-worth-page]:enabled'))?.focus({preventScroll:true});
});
function worthPlot(points){
 const first=points[0],last=points.at(-1);
 if(!last)return `<div class="worth-empty">${icon('coverage')}<strong>Net worth history unavailable</strong><button class="link-button" data-page="imports">Import history →</button></div>`;
 const clipped=first.date>worthStart(totals.end,worthRange);
 const previousDay=new Date(Date.parse(totals.end)-86400000).toISOString().slice(0,10);
 const yesterday=points.findLast(p=>p.date<=previousDay);
 const comparable=first.observed!==last.observed;
 const label=clipped?'Since '+wealthDate(first.date,true):worthRange==='YTD'?'Year to date':worthRange.slice(0,-1)+(worthRange.endsWith('M')?'-month':'-year')+' change';
 const metric=last.parts?`<span>Latest subtotal</span><strong>${cash(last.value)}</strong>`:`<span>Day change</span>${worthMovement(last,yesterday)}`;
 const changes=`<div class="worth-change" aria-live="polite"><div>${metric}</div>
  <div><span>${label}</span>${worthMovement(last,first)}</div></div>`;
 const caution=points.some(p=>p.stale)?'Includes valuations over 31 days old':'';
 const empty=`<div class="worth-empty">${icon('coverage')}<strong>More balance history needed</strong><button class="link-button" data-page="imports">Import history →</button></div>`;
 const body=worthMode==='table'?worthTable(points):comparable?worthChart(points):empty;
 return `<div class="worth-trend">${changes}${body}${caution?`<small class="worth-coverage">${caution}</small>`:''}</div>
 <div class="worth-masked">Show amounts to explore balance history</div>`;
}
function worthChart(points){
 const values=points.map(p=>Number(p.value)),low=Math.min(...values),high=Math.max(...values);
 const start=Date.parse(points[0].date),span=Date.parse(points.at(-1).date)-start;
 const xy=points.map((p,i)=>[8+584*(Date.parse(p.date)-start)/span,high===low?83:144-(values[i]-low)*124/(high-low)]);
 const path=xy.map(([x,y],i)=>`${i?'L':'M'}${x.toFixed(2)} ${y.toFixed(2)}`).join(' ');
 const axisFormat=new Intl.DateTimeFormat('en-US',{timeZone:'UTC',month:'short',...(span>=365*86400000?{year:'numeric'}:{day:'numeric'})});
 const ticks=Array.from({length:5},(_,i)=>axisFormat.format(new Date(start+span*i/4)));
 const end=xy.at(-1);
 const compact=new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',notation:'compact',maximumFractionDigits:1});
 const levels=[high,(high+low)/2,low].map(v=>compact.format(v));
 const scale=new Set(levels).size===3?levels.map(v=>`<span>${v}</span>`).join(''):'';
 return `<div class="worth-graph"><div class="worth-scale" aria-hidden="true">${scale}</div><div class="worth-plot" tabindex="0" role="slider" aria-label="${points[0].parts?'Account subtotal history':'Net worth history'}" aria-valuemin="1" aria-valuemax="${points.length}" aria-valuenow="${points.length}" aria-valuetext="${points.at(-1).date}, $${points.at(-1).value}">
 <svg viewBox="0 0 600 165" preserveAspectRatio="none" aria-hidden="true">
 <path d="M8 20H592M8 82H592M8 144H592" stroke="#dce6e5" stroke-dasharray="3 5" fill="none"/>
 <path d="${path} L592 165H8Z" fill="#08785f" fill-opacity=".06"/><path d="${path}" stroke="#078669" fill="none" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>
 <line class="worth-guide" x1="592" x2="592" y1="0" y2="165" stroke="#669f90" stroke-dasharray="4 4"/>
 <circle class="worth-dot" cx="592" cy="${end[1]}" r="5.5" stroke="white" stroke-width="3" fill="#078669"/></svg>
 <output class="worth-tip" hidden></output></div></div>
 <div class="worth-axis">${(span<4*86400000?[ticks[0],ticks[4]]:ticks).map(t=>`<span>${t}</span>`).join('')}</div>`;
}
function markWorth(el,index){
 if(amountsHidden)return;
 const points=displayedWorthHistory(),p=points[index],dot=el.querySelector('.worth-dot');
 if(!p||!dot)return;
 const values=points.map(row=>Number(row.value)),low=Math.min(...values),high=Math.max(...values);
 const start=Date.parse(points[0].date),span=Date.parse(points.at(-1).date)-start;
 const x=8+584*(Date.parse(p.date)-start)/span;
 const y=high===low?83:144-(Number(p.value)-low)*124/(high-low);
 dot.setAttribute('cx',x);dot.setAttribute('cy',y);
 for(const key of ['x1','x2'])el.querySelector('.worth-guide').setAttribute(key,x);
 el.setAttribute('aria-valuenow',index+1);el.setAttribute('aria-valuetext',`${p.date}, $${p.value}`);
 const tip=el.querySelector('output');tip.hidden=false;
 tip.innerHTML=`${wealthDate(p.date,true)} · ${p.parts?'Subtotal ':''}${cash(p.value)}${p.observed!==p.date?`<small>Last valuation ${wealthDate(p.observed,true)}</small>`:''}${p.stale?'<small>Includes valuations over 31 days old</small>':''}`;
 const width=el.getBoundingClientRect().width,half=tip.getBoundingClientRect().width/2;
 tip.style.left=Math.max(half,Math.min(width-half,width*x/600))+'px';
}
function inspectWorth(e){
 const el=e.target.closest('.worth-plot');if(!el||amountsHidden)return;
 const rect=el.getBoundingClientRect(),points=displayedWorthHistory();
 const ratio=((e.clientX-rect.left)/rect.width*600-8)/584;
 const start=Date.parse(points[0].date),at=start+ratio*(Date.parse(points.at(-1).date)-start);
 let best=0;points.forEach((p,i)=>{if(Math.abs(Date.parse(p.date)-at)<Math.abs(Date.parse(points[best].date)-at))best=i;});
 markWorth(el,best);
}
document.addEventListener('pointermove',inspectWorth);
document.addEventListener('pointerdown',inspectWorth);
for(const type of ['pointerout','focusout'])document.addEventListener(type,e=>{
 const el=e.target.closest?.('.worth-plot');if(el&&!el.contains(e.relatedTarget)&&!(type==='pointerout'&&e.pointerType==='touch')){markWorth(el,displayedWorthHistory().length-1);el.querySelector('output').hidden=true;}
});
document.addEventListener('keydown',e=>{
 const el=e.target.closest?.('.worth-plot');
 if(!el||amountsHidden)return;
 const i=Number(el.getAttribute('aria-valuenow'))-1,last=displayedWorthHistory().length-1;
 const target={ArrowRight:i+1,ArrowUp:i+1,ArrowLeft:i-1,ArrowDown:i-1,Home:0,End:last}[e.key];
 if(typeof target==='number'){e.preventDefault();markWorth(el,Math.max(0,Math.min(last,target)));}
});
function recentActivity(){
 const rows=state.transactions.filter(t=>transactionInScope(t)&&inPeriod(t)&&!investmentTransaction(t)).sort((a,b)=>b.date.localeCompare(a.date)).slice(0,5);
 return `<section class="card latest"><div class="card-head"><h2>Recent transactions</h2><button class="link-button" data-recent-all>View all ${icon('arrow')}</button></div>
 ${rows.map(t=>`<button class="latest-row" data-action="edit" data-id="${esc(t.id)}"><span class="latest-icon">${categoryIcon(categoryInfo(t.category))}</span><span><strong>${esc(t.description)}</strong><small>${esc(accountName(t.account_id))} · ${wealthDate(t.date)}${t.status==='pending'?' · Pending':''}</small></span><strong class="${Number(t.amount)<0?'recent-outflow':''}">${uiSignedCash(t)}</strong></button>`).join('')||'<p class="card-body">No everyday transactions in this period.</p>'}</section>`;
}
function homeEmergencyFund(){
 if(reportScope!=='household')return '';
 const fund=state.workspace?.emergency;
 const value=fund?.after_cards;
 const text=value==null?(fund?'Check inputs':'Set up'):privateText(value)+' months';
 const label=fund?.partial?'Estimate · check balances':'Current coverage';
 return `<button type="button" class="home-fund" data-page="budget">
  ${icon('insurance')}<span>Emergency fund<small>After credit card payments</small></span>
  <strong>${text}${fund&&value!=null?`<small>${label}</small>`:''}</strong>${icon('arrow')}
 </button>`;
}

function homeDebt(){
 const panel=exploreAccountPanels(false,'debt');
 if(!panel)return '';
 let open=false;
 try{open=localStorage.getItem('maal.showDebt')==='true';}catch{}
 return `<details class="card home-debt" ${open?'open':''}><summary>Debt breakdown</summary>${panel}</details>`;
}
document.addEventListener('toggle',e=>{
 if(e.target.matches?.('.home-debt'))try{localStorage.setItem('maal.showDebt',String(e.target.open));}catch{}
},true);
function wealthOverview(alerts){
 const t=totals,hasMetals=t.metal_value!=null;
 worthPage=0;worthFullOnly=false;
 const known=t.accounts.some(a=>!a.archived&&a.converted!=null);
 const liabilities=t.accounts.filter(a=>!a.archived&&a.type==='liability');
 const debtKnown=known&&liabilities.every(a=>a.converted!=null);
 const view=payView(t),estimated=view.estimate&&includePay;
 const periodLabel=estimated?'Estimated cash flow':'Net cash flow';
 return `<div class="wealth-grid"><section class="card worth" aria-label="Financial summary">
 <div class="worth-top"><h2>${hasMetals?'Net worth':'Account net worth'}${t.net_worth_partial||t.metal_partial?' · partial':''}</h2><button class="link-button" data-page="accounts">Accounts ${icon('arrow')}</button></div>
 <div class="worth-value">${cash(hasMetals?t.total_net_worth:known?t.net_worth:null)}</div>
 ${homeEmergencyFund()}
 <div class="worth-panel">${worthPanel()}</div>
 <div class="worth-split"><div><span>Account assets</span><strong>${cash(known?t.assets:null)}</strong></div><div><span>Liabilities</span><strong class="worth-debt">${cash(debtKnown&&t.debts!=null?-Number(t.debts)||0:null)}</strong></div>
 ${hasMetals?`<div><span>Account net worth</span><strong>${cash(known?t.net_worth:null)}</strong></div>
 <div><span>Gold &amp; silver</span><strong>${cash(t.metal_value)}</strong></div>`:''}
 <small>As of ${wealthDate(t.end,true)}${t.metal_manual?' · '+t.metal_manual+' manual metal valuation'+(t.metal_manual===1?'':'s'):''}${t.metal_partial?' · Missing metal prices':''}</small>
 </div>
 </section>
 <div class="home-side">
  <section class="card home-summary report-cash" aria-label="Period totals">
   <button class="home-totals" data-page="reports">
    <span class="home-net"><span>${periodLabel}${t.spending_partial?' · partial':''} ${icon('arrow')}</span>
     <strong class="${Number(view.cash_flow)<0?'outflow':'positive'}">${cash(view.cash_flow)}</strong></span>
    <span><span>${estimated?'Estimated income':'Income'}${t.spending_partial?' · partial':''}</span><strong>${cash(view.income)}</strong></span>
    <span><span>Net spending${t.spending_partial?' · partial':''}</span><strong>${cash(t.spending)}</strong></span>
   </button>
   ${payControls(view)}
  </section>
  ${alerts}${recentActivity()}
 </div>
 ${exploreSpending()}${exploreAccountPanels(false,'asset')}${homeDebt()}</div>`;
}


// Search stays inside the signed-in workspace. No queries are stored.
const jumpPages=[
 ['overview','Overview','net worth home'],['transactions','Transactions','activity spending'],
 ['accounts','Accounts','balances assets debts'],['investments','Investments','portfolio brokerage retirement'],
 ['budget','Monthly budget','planned actual'],['statements','Statements & benefits','reconcile cards'],
 ['zakat','Zakat','gold silver household'],['reports','Reports','cash flow income'],
 ['planning','Plans & history','allocations'],['matching','Transfers & duplicates','pair matching'],
 ['aiReview','AI review','refunds merchant memory historical categories'],
 ['historyReview','History review','wires other expenses global transfers'],
 ['review','By merchant','grouped review'],['banks','Bank connections','sync simplefin'],
 ['imports','Import history','statements'],['settingsLogs','Activity logs','audit AI status automatic sync'],['settings','Settings','backup AI automatic categorization OpenAI settings timezone display privacy sign out logout version export'],['guide','Help & rules','categories']
];
function jumpResults(query){
 const q=query.toLowerCase().trim();
 const pages=jumpPages.filter(p=>p.join(' ').toLowerCase().includes(q)).map(([id,name])=>({id,name,type:'page',symbol:id,note:'Go to page'}));
 if(!q)return pages;
 const accounts=state.accounts.filter(a=>reportAccount(a)&&(a.name+' '+(a.institution||'')).toLowerCase().includes(q))
   .map(a=>({id:a.id,name:a.name,type:'account',symbol:'accounts',note:a.institution||'Account'}));
 const activity=state.transactions.filter(t=>transactionInScope(t)&&[t.description,t.bank_payee,t.category].join(' ').toLowerCase().includes(q))
   .sort((a,b)=>b.date.localeCompare(a.date)).slice(0,8)
   .map(t=>({id:t.id,name:t.description,type:'transaction',symbol:'transactions',note:accountName(t.account_id)+' · '+wealthDate(t.date,true)}));
 return [...pages,...accounts,...activity];
}
function drawJump(){
 const rows=jumpResults($('#jump-query').value);
 $('#jump-results').innerHTML=rows.map(r=>`<button data-jump-type="${r.type}" data-jump-id="${esc(r.id)}">${icon(r.symbol)}<span>${esc(r.name)}<small>${esc(r.note)}</small></span>${icon('arrow')}</button>`).join('')||'<p class="card-body" role="status">No matches in this view. Try a page, account or merchant name.</p>';
 $('#jump-results').scrollTop=0;
}
function openJump(){
 if(!state||!totals||$('#modal').open||$('#jump-dialog').open)return;
 closeNavigation();$('#jump-query').value='';drawJump();$('#jump-dialog').showModal();$('#jump-query').focus();
}
$('#jump-dialog').addEventListener('close',()=>{$('#jump-query').value='';$('#jump-results').replaceChildren();});
document.addEventListener('input',e=>{if(e.target.id==='jump-query')drawJump();});
document.addEventListener('click',e=>{
 if(e.target.closest('.brand')&&state){e.preventDefault();setPage('overview');window.scrollTo({top:0,behavior:'instant'});}
 if(e.target.closest('[data-recent-all]'))openActivity('transactions');
 if(e.target.closest('[data-jump-open]'))openJump();
 const item=e.target.closest('[data-jump-type]');
 if(e.target.closest('[data-jump-close]')||item)$('#jump-dialog').close();
 if(!item)return;
 const {jumpId:id,jumpType:type}=item.dataset;
 if(type==='page'){if(id==='settingsLogs'){setPage('settings');settingsTab='logs';render();}else setPage(id);window.scrollTo({top:0,behavior:'instant'});$('#content').focus({preventScroll:true});}
 if(type==='account'&&state.accounts.some(a=>a.id===id&&reportAccount(a)))uiAccountDetail(id);
 if(type==='transaction'&&state.transactions.some(t=>t.id===id&&transactionInScope(t)))transactionModal(id);
});
document.addEventListener('keydown',e=>{
 if(e.isComposing||$('#modal').open)return;
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();openJump();return;}
 if(!$('#jump-dialog').open)return;
 const rows=[...document.querySelectorAll('[data-jump-type]')],i=rows.indexOf(e.target);
 if(e.key==='Enter'&&e.target.id==='jump-query'){e.preventDefault();rows[0]?.click();}
 if(e.key==='ArrowDown'||e.key==='ArrowUp'){
  e.preventDefault();
  const j=i+(e.key==='ArrowDown'?1:-1);
  (rows[j]||$('#jump-query')).focus();
 }
});
