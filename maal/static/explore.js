'use strict';
// Presentation only: all amounts come from existing reports or dated observations.
Object.assign(iconPaths,{matching:iconPaths.movement,zakat:'M12 3 4 7v10l8 4 8-4V7l-8-4ZM4 7l8 4 8-4M12 11v10',planning:'M14 3v7h7M10 3a9 9 0 1 0 11 11H10V3Z'});
const explorePanels=new Map(), exploreSelections=new Map(), exploreGroups={};
let exploreModes={};
try{const saved=JSON.parse(localStorage.getItem('maal.breakdownViews')||'{}');if(saved&&typeof saved==='object'&&!Array.isArray(saved))exploreModes=saved;}catch{}
function exploreColor(key){
 const accounts=(state?.accounts||[]).map(a=>a.id).sort(),index=accounts.indexOf(key);
 if(index>=0)return index%10;
 const buckets={'Bank checking / Liquid':0,'Investment accounts / Illiquid':1,'Other assets':2,home:0,food:1,health:4,travel:2,leisure:5,business:3,other:6,financial:7,review:8,__other:9};
 const category=(state?.category_groups||[]).find(g=>g.name===key||g.id===key);
 if(Object.hasOwn(buckets,category?.id||key))return buckets[category?.id||key];
 let h=0;for(const c of String(key))h=(h*31+c.charCodeAt(0))>>>0;return h%10;
}
function bankBadge(a){
 const name=String(a.institution||a.name||'Account'),match=(name+' '+(a.name||'')).toLowerCase();
 if(match.includes('hsbc'))return '<span class="bank-badge bank-hsbc" aria-label="HSBC"><svg viewBox="0 0 40 22" aria-hidden="true"><path fill="currentColor" d="M0 11 11 0v22ZM11 0h18L20 11ZM11 22h18L20 11ZM40 11 29 0v22Z"/></svg></span>';
 if(match.includes('chase'))return '<span class="bank-badge bank-chase" aria-label="Chase"><svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M8 2h8l6 6h-8V2ZM22 8v8l-6 6v-8h6ZM16 22H8l-6-6h8v6ZM2 16V8l6-6v8H2Z"/></svg></span>';
 if(match.includes('schwab'))return '<span class="bank-badge bank-schwab" aria-label="Charles Schwab">schwab</span>';
 if(/\bsab\b/.test(match))return '<span class="bank-badge bank-sab" aria-label="SAB">SAB</span>';
 return `<span class="bank-badge tone-${exploreColor(name)}" aria-label="${esc(name)}">${esc(name.split(/\s+/).slice(0,2).map(s=>s[0]).join('').toUpperCase())}</span>`;
}
function exploreValue(n,c){return n===null||n===undefined?'Not recorded':c==='count'?privateText(new Intl.NumberFormat('en-US').format(n)):cash(n,c);}
function exploreOptions(id,options){const current=exploreGroups[id]||options[0][0];return `<label class="explore-group">Group by<select data-explore-group="${id}" aria-label="Group ${id}">${options.map(([value,name])=>`<option value="${value}" ${value===current?'selected':''}>${name}</option>`).join('')}</select></label>`;}
function exploreDetail(row,c){
 const entries=row.entries||[];
 return `<div class="explore-detail" aria-live="polite"><div class="card-head"><div><h3>${esc(row.label)}</h3></div><strong>${exploreValue(row.value,c)}</strong></div>${entries.length?entries.slice(0,row.detailLimit||6).map(e=>`<div class="row"><div>${e.account?bankBadge(e.account):''}${e.category&&categoryInfo(e.category).group?`<button class="link-button category-link" data-view-category="${esc(categoryInfo(e.category).id)}">${esc(e.label)} ${icon('arrow')}</button>`:`<strong>${esc(e.label)}</strong>`}<small>${esc(e.note||'')}</small></div><div class="right">${exploreValue(e.value,e.currency||c)}${e.action?`<button class="link-button" data-action="${esc(e.action)}" data-id="${esc(e.id)}">Open</button>`:''}</div></div>`).join(''):'<p class="subtle">No further records for this group.</p>'}${entries.length>(row.detailLimit||6)?`<p class="subtle">Showing 6 of ${entries.length} underlying records.</p>`:''}</div>`;
}
function explorePanel(id,title,rows,c,note='',controls=''){
 const mode=['table','pie','both'].includes(exploreModes[id])?exploreModes[id]:'both';
 rows=rows.map(r=>({...r,value:r.value===null||r.value===undefined||!Number.isFinite(Number(r.value))?null:Number(r.value)}));
 const positive=rows.filter(r=>r.value>0).sort((a,b)=>b.value-a.value||a.label.localeCompare(b.label));
 const sum=positive.reduce((s,r)=>s+r.value,0),missing=rows.reduce((n,r)=>n+(r.missing||(r.value===null?1:0)),0),negative=rows.filter(r=>r.value<0).length;
 const slices=positive.slice(0,8);
 if(positive.length>8)slices.push({key:'__other',label:'Other groups',value:positive.slice(8).reduce((s,r)=>s+r.value,0),entries:positive.slice(8).map(r=>({label:r.label,value:r.value,currency:c}))});
 let selectedKey=exploreSelections.get(id),chosen=[...rows,...slices].find(r=>r.key===selectedKey&&!r.accountLink);
 if(!chosen){exploreSelections.delete(id);selectedKey=null;}
 explorePanels.set(id,{rows:[...rows,...slices],currency:c});
 let offset=0;
 const arcs=slices.map(r=>{const length=r.value/sum*490.088,html=`<circle class="pie-slice tone-${exploreColor(r.key)} ${selectedKey&&selectedKey!==r.key?'slice-muted':''}" cx="110" cy="110" r="78" fill="none" stroke-width="30" stroke-dasharray="${length} ${490.088-length}" stroke-dashoffset="${-offset}" transform="rotate(-90 110 110)" tabindex="0" role="button" aria-label="Explore ${esc(r.label)}" aria-pressed="${selectedKey===r.key}" ${r.accountLink?`data-ui-account="${esc(r.id)}"`:`data-explore-panel="${id}" data-explore-select="${esc(r.key)}"`}><title>${esc(r.label)}</title></circle>`;offset+=length;return html;}).join('');
 const legend=slices.map(r=>`<button class="explore-legend ${selectedKey===r.key?'selected':''}" ${r.accountLink?`data-ui-account="${esc(r.id)}"`:`data-explore-panel="${id}" data-explore-select="${esc(r.key)}"`} aria-pressed="${selectedKey===r.key}"><span class="color-dot tone-${exploreColor(r.key)}"></span><span>${esc(r.label)}</span><strong>${privateText((r.value/sum*100).toFixed(1)+'%')}</strong></button>`).join('');
 return `<section class="card explore-panel" data-explore-id="${id}"><div class="card-head"><div><h2>${esc(title)}</h2>${note?`<p>${esc(note)}</p>`:''}</div><div class="explore-controls">${controls}<div class="view-switch" role="group" aria-label="${esc(title)} display">${[['table','Table'],['pie','Pie'],['both','Both']].map(([v,l])=>`<button data-explore-mode="${v}" data-explore-panel="${id}" aria-pressed="${mode===v}">${l}</button>`).join('')}</div></div></div>
 <div class="explore-content explore-${mode}">${mode!=='table'?`<div class="explore-chart">${sum>0?`<div class="pie-private"><div class="pie-wrap"><svg viewBox="0 0 220 220" class="pie-chart" aria-label="${esc(title)}; positive values only">${arcs}</svg><div class="pie-center"><span>${c==='count'?'Total records':negative?'Positive total':'Total'}</span><strong>${exploreValue(sum,c)}</strong></div></div></div><p class="chart-hidden">Chart hidden · show amounts to explore</p>${mode==='pie'?`<div class="explore-legend-list">${legend}</div>`:''}`:'<div class="explore-empty">No positive values to chart for this view.</div>'}</div>`:''}
 ${mode!=='pie'?`<div class="table-wrap explore-table-wrap"><table class="explore-table"><thead><tr><th>Breakdown</th><th class="right">${c==='count'?'Count':'Amount'}</th><th class="right" title="Share of positive values">Share</th></tr></thead><tbody>${rows.map(r=>`<tr class="${selectedKey===r.key?'selected':''}"><td><button class="explore-row" ${r.accountLink?`data-ui-account="${esc(r.id)}"`:`data-explore-panel="${id}" data-explore-select="${esc(r.key)}"`} aria-pressed="${selectedKey===r.key}"><span class="color-dot tone-${exploreColor(positive.slice(8).some(x=>x.key===r.key)?'__other':r.key)}"></span>${r.account?bankBadge(r.account):''}<span>${esc(r.label)}${r.note?`<small>${esc(r.note)}</small>`:''}</span></button></td><td class="right amount">${exploreValue(r.value,c)}</td><td class="right">${r.value>0&&sum?privateText((r.value/sum*100).toFixed(1)+'%'):'—'}</td></tr>`).join('')||'<tr><td colspan="3">No records in this view.</td></tr>'}</tbody></table></div>`:''}</div>
 ${missing||chosen?`<div class="explore-foot">${missing?'<span class="pill warn">Incomplete valuation</span>':''}${chosen?`<button class="link-button" data-explore-clear="${id}">Clear selection</button>`:''}</div>`:''}${chosen?exploreDetail(chosen,c):''}</section>`;
}
function exploreGroupRows(entries,keyFor){
 const grouped=new Map();
 for(const e of entries){const key=keyFor(e),r=grouped.get(key)||{key,label:key,value:0,entries:[],missing:0};r.entries.push(e);if(e.value===null)r.missing++;else r.value+=Number(e.value);grouped.set(key,r);}
 return [...grouped.values()].map(r=>({...r,value:r.entries.every(e=>e.value===null)?null:r.value,note:r.missing?`${r.missing} missing value(s); partial`:''}));
}
function allocationBucket(a){return ['checking','savings','debit'].includes(a.bank_type)?'Bank checking / Liquid':isInvestmentAccount(a)?'Investment accounts / Illiquid':'Other assets';}
function exploreAccountPanels(investments=false,only=null){
 const id=investments?'portfolio':'balances',group=exploreGroups[id]||'account';
 const accounts=totals.accounts.filter(a=>reportAccount(a)&&(!investments||isInvestmentAccount(a)));
 const make=type=>{
  const entries=accounts.filter(a=>a.type===type).map(a=>({key:a.id,label:a.name,value:a.converted===null||a.converted===undefined?null:Number(a.converted),account:a,note:a.balance?.date||'No balance',action:'balance',id:a.id}));
  let rows;
  if(type==='asset'&&!investments){
   const extras=(totals.allocation_inventory||[]).map(i=>({key:'inventory:'+i.id,label:i.name,value:i.value===null?null:Number(i.value),note:i.as_of+(i.spot?' · Gold API spot':'')+(i.stale?' · Older valuation':''),action:'ws-zakat-item',id:i.id}));
   rows=exploreGroupRows([...entries,...extras],e=>e.account?allocationBucket(e.account):'Other assets');
   rows=['Bank checking / Liquid','Investment accounts / Illiquid','Other assets'].map(name=>{
    const r=rows.find(r=>r.key===name)||{key:name,label:name,value:0,entries:[],missing:0};
    return {...r,detailLimit:r.entries.length,note:r.missing?'Incomplete valuation':''};
   });
  }else{
   rows=group==='account'?entries.map(e=>({...e,entries:[],accountLink:true})):exploreGroupRows(entries,e=>group==='institution'?(e.account.institution||'Other'):group==='type'?label(e.account.bank_type||e.account.type):(whoLabels[accountOwner(e.account)]||'Unassigned'));
  }
  return explorePanel(id+'-'+type,type==='asset'?(investments?'Investment allocation':'Asset allocation'):'Debt breakdown',rows,totals.currency,type==='asset'&&!investments&&totals.allocation_inventory?.length?`Gross assets before debts · Includes ${cash(totals.allocation_inventory.reduce((sum,i)=>sum+Number(i.value||0),0))} in standalone inventory${totals.metal_value!=null?" · Gold and silver included in net worth":""}${totals.allocation_inventory.some(i=>i.stale)?' · Older valuations':''}`:'',type==='asset'&&investments?exploreOptions(id,[['account','Account'],['institution','Institution'],['type','Account type'],['owner','Owner']]):'');
 };
 return (only==='debt'?'':make('asset'))+(only!=='asset'&&accounts.some(a=>a.type==='liability')?make('liability'):'');
}
function exploreSpending(){return explorePanel('spending','Where your money goes',(totals.category_groups||[]).map(g=>({key:g.id,label:g.name,value:g.amount,detailLimit:g.children.length,entries:g.children.map(c=>({label:categoryInfo(c.name).name,category:c.name,value:Number(c.amount)}))})),totals.currency,totals.spending_partial?'Incomplete valuation':'');}
function exploreConvert(value,currency,on){
 if(currency===totals.currency)return Number(value);
 const rate=(state.rates||[]).filter(r=>r.date<=on).sort((a,b)=>b.date.localeCompare(a.date))[0];
 return rate&&Number(rate.sar_per_usd)>0?(currency==='USD'?Number(value)*Number(rate.sar_per_usd):Number(value)/Number(rate.sar_per_usd)):null;
}
function exploreActivity(){
 const id=page==='investments'?'investment-activity':'activity',group=exploreGroups[id]||'category';
 const all=filteredTransactions(),eligible=all.filter(t=>t.status==='posted'&&['expense','refund'].includes(t.kind));
 const entries=eligible.map(t=>{const a=state.accounts.find(a=>a.id===t.account_id);return {label:t.description,value:exploreConvert(-Number(t.amount),a.currency,t.date),category:categoryInfo(t.category).group?.name||'Needs category review',account:a,note:t.date+' · '+a.name,action:'edit',id:t.id};});
 const rows=exploreGroupRows(entries,e=>group==='account'?e.account.name:e.category);
 const missing=entries.filter(e=>e.value===null).length;
 return explorePanel(id,'Explore filtered spending',rows,totals.currency,missing?'Incomplete valuation':'',exploreOptions(id,[['category','Bucket'],['account','Account']]));
}
function explorePlanning(){
 const p=totals.planning||{comparisons:[]};
 return explorePanel('budgets','Your spending plan',p.comparisons.filter(r=>r.budget!==null&&r.budget!==undefined).map(r=>({key:r.category,label:r.category,value:r.budget,entries:[{label:'Planned',value:r.budget},{label:'Actual spending',value:p.missing_conversions?.length?null:r.actual,note:p.missing_conversions?.length?'Some amounts are unavailable':''},{label:'Remaining',value:p.missing_conversions?.length?null:r.remaining}]})),totals.currency,p.missing_conversions?.length?'Incomplete valuation':'');
}
function exploreZakat(){
 const assessments=state.workspace?.zakat?.assessments||[];
 const a=assessments.find(a=>a.id===exploreGroups.assessment)||assessments[assessments.length-1];
 if(!a)return explorePanel('zakat-inventory','Household inventory',(state.workspace?.zakat?.items||[]).filter(i=>!i.archived&&!accountHidden(i.account_id)).map(i=>({key:i.id,label:i.name,value:1,entries:[{label:label(i.kind),note:'No assessment valuation yet',value:1,action:'ws-zakat-item',id:i.id}]})),'count','Item counts only · create an assessment for valued allocation');
 const controls=`<label class="explore-group">Assessment<select data-explore-assessment aria-label="Assessment breakdown">${assessments.slice().reverse().map(x=>`<option value="${esc(x.id)}" ${x.id===a.id?'selected':''}>${esc(x.label)}</option>`).join('')}</select></label>`;
 return explorePanel('zakat-assessment','Household Zakat composition',(a.lines||[]).filter(l=>!accountHidden(l.item?.account_id)).map((l,i)=>({key:String(i),label:l.item.name,value:l.eligible,entries:[{label:'Market value',value:l.market_value},{label:'Included value',value:l.eligible,note:`${l.item.percent}% inclusion · ${l.as_of||'date unknown'}${l.stale?' · stale valuation':''}`},{label:'Assessment',value:a.due,note:a.settled?'Settled by confirmation':a.status,action:'ws-assessment-detail',id:a.id}]})),a.currency,`${a.label} · visible items before debt deductions; saved assessment totals unchanged${a.issues?.length?' · incomplete valuations':''} · ${a.settled?'settled':'assessment snapshot'}`,controls);
}
// Keep existing editors, review workflows and tables alongside the explorations.
function investmentSnapshots(){
 const accounts=state.accounts.filter(a=>reportAccount(a)&&isInvestmentAccount(a));
 const cards=accounts.map(a=>{
  const view=state.portfolios?.[a.id];
  const latest=view?.securities?view:(state.imports||[]).filter(b=>!b.undone&&b.account_id===a.id&&b.positions)
   .map(b=>b.positions).sort((x,y)=>y.date.localeCompare(x.date))[0];
  if(!latest)return '';
  const lines=latest.securities.map(p=>`<li>
   <div><strong>${esc(p.symbol)}</strong><small>${esc(p.description)}</small></div>
   <div><small>Shares × ${view?.securities?"implied price":"price"}</small>${privateText(p.quantity)} × ${privateText('$'+p.price)}</div>
   <div><small>Cost basis</small>${cash(p.basis)}</div>
   <div><small>Gain / loss</small>${cash(p.gain)}</div>
   <div><small>Market value</small><strong>${cash(p.value)}</strong></div>
   ${typeof investmentMarket==='undefined'?'':investmentMarket.slot(p.symbol)}</li>`).join('');
  return `<details class="card portfolio-snapshot">
   <summary><span>${esc(a.name)} · ${esc(view?.source||'Schwab')} · ${esc(latest.date)}</span> ${cash(latest.total)}
   ${view?.stale?' · Last available holdings':''}${view?.changed.length?' · Check lots':''}</summary>
   ${view?.changed.length?`<p class="lot-warning">Shares or basis changed or unavailable for ${esc(view.changed.join(', '))}. Refresh lots before relying on the planner.</p>`:''}
   <ul>${lines}</ul>${latest.cash!=null?`<footer>Cash ${cash(latest.cash)}</footer>`:''}</details>`;
 }).join('');
 return cards?`<div class="section-heading"><h2>Holdings snapshots</h2></div>${cards}`:'';
}

const originalAccountsView=accountsView,originalInvestmentsView=investmentsView,originalTransactionsView=transactionsView;
accountsView=function(){return exploreAccountPanels()+`<details class="card explore-management"><summary>Manage accounts & dated balances</summary><div class="card-body">${originalAccountsView()}</div></details>`;};
transactionsView=function(){const html=originalTransactionsView();if(page==='investments')return html;const at=html.indexOf('<details class="table-guidance">');return html.slice(0,at)+exploreActivity()+html.slice(at);};
investmentsView=function(){return balanceReview()+(typeof investmentMarket==='undefined'?'':investmentMarket.header())+(typeof salePlanner==='undefined'?'':salePlanner.view())+exploreAccountPanels(true)+investmentSnapshots()+`<details class="card explore-management"><summary>Record investment balances</summary><div class="card-body">${originalInvestmentsView().split('<div class="section-heading">')[0]}</div></details><div class="section-heading"><h2>Investment activity</h2></div>`+transactionsView();};
const originalPlanningView=extraViews.planning,originalZakatView=extraViews.zakat;
extraViews.planning=()=>explorePlanning()+originalPlanningView();
extraViews.zakat=()=>exploreZakat()+originalZakatView();
document.addEventListener('click',e=>{
 const mode=e.target.closest('[data-explore-mode]'),select=e.target.closest('[data-explore-select]'),clear=e.target.closest('[data-explore-clear]');
 if(mode){exploreModes[mode.dataset.explorePanel]=mode.dataset.exploreMode;try{localStorage.setItem('maal.breakdownViews',JSON.stringify(exploreModes));}catch{}render();}
 if(select){const id=select.dataset.explorePanel,key=select.dataset.exploreSelect;exploreSelections.set(id,exploreSelections.get(id)===key?null:key);render();}
 if(clear){exploreSelections.delete(clear.dataset.exploreClear);render();}
 if(mode||select||clear){const id=mode?.dataset.explorePanel||select?.dataset.explorePanel||clear?.dataset.exploreClear;const panel=[...document.querySelectorAll('[data-explore-id]')].find(p=>p.dataset.exploreId===id);const focus=mode?panel?.querySelector(`[data-explore-mode="${mode.dataset.exploreMode}"]`):panel?.querySelector('[data-explore-clear]')||panel?.querySelector('[data-explore-select]');focus?.focus({preventScroll:true});
  if(select)panel?.querySelector('.explore-detail')?.scrollIntoView({block:'nearest'});
  if(clear)focus?.scrollIntoView({block:'nearest'});}
});
document.addEventListener('keydown',e=>{if(['Enter',' '].includes(e.key)&&e.target.matches?.('circle[data-explore-select],circle[data-ui-account]')){e.preventDefault();e.target.dispatchEvent(new MouseEvent('click',{bubbles:true}));}});
document.addEventListener('change',e=>{if(e.target.matches?.('[data-explore-group]')){exploreGroups[e.target.dataset.exploreGroup]=e.target.value;render();}if(e.target.matches?.('[data-explore-assessment]')){exploreGroups.assessment=e.target.value;exploreSelections.delete('zakat-assessment');render();}});
