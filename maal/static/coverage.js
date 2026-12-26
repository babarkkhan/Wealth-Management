'use strict';
pageLabels.coverage=['YOUR HISTORY','Coverage','Find missing history and track your reconciliation, one month at a time.'];
let coverageYear=Number(localDate().slice(0,4)),coverageCache=null,coveragePending='';
const coverageLabels={missing:'No evidence',partial:'Partial evidence',statement:'Statements cover month',reconciled:'Reconciled',changed:'Changed since review',in_progress:'In progress',future:'Future',not_expected:'Not expected'};
function coverageKey(){return `${coverageYear}:${reportScope}:${state.revision}`;}
async function loadCoverage(){
 const key=coverageKey();if(coveragePending===key)return;coveragePending=key;
 try{const data=await api(`/api/coverage?year=${coverageYear}&scope=${reportScope}`);if(key===coverageKey())coverageCache={key,data};}
 catch(error){if(key===coverageKey())coverageCache={key,error:error.message};}
 finally{if(coveragePending===key)coveragePending='';if(page==='coverage'&&key===coverageKey())render();}
}
function coverageLabel(index){
 return new Intl.DateTimeFormat('en-US',{month:'short',timeZone:'UTC'}).format(new Date(Date.UTC(2020,index,1)));
}
function coverageView(){
 if(coverageCache?.key!==coverageKey()){Promise.resolve().then(loadCoverage);return '<p role="status">Loading account coverage…</p>';}
 if(coverageCache.error)return `<p class="form-error">${esc(coverageCache.error)}</p><button class="secondary" data-coverage-retry>Retry</button>`;
 const d=coverageCache.data;
 return `<section class="card"><div class="card-head"><h2>Account history</h2><div class="section-actions"><button class="secondary" aria-label="Previous year" data-coverage-year="-1" ${coverageYear<=1900?'disabled':''}>Previous year</button><label>Year<input id="coverage-year" type="number" min="1900" max="2100" value="${coverageYear}"></label><button class="secondary" aria-label="Next year" data-coverage-year="1" ${coverageYear>=2100?'disabled':''}>Next year</button></div></div><div class="card-body"><details class="coverage-help"><summary>How coverage works</summary><p>Each month shows the evidence available for a visible account. A few transactions or a balance alone cannot establish complete history. Set the expected range if an account opened or closed during the year.</p><p>Statement coverage requires every day with no known exclusions. Mark a month reconciled only after checking your records.</p></details><div class="coverage-legend">${['missing','partial','statement','reconciled','changed'].map(s=>`<span class="coverage-cell coverage-${s}">${coverageLabels[s]} · ${d.counts[s]}</span>`).join('')}</div><div class="table-wrap coverage-scroll"><table class="coverage-table"><caption class="sr-only">Monthly coverage for ${coverageYear}; select a month for evidence and actions</caption><thead><tr><th>Account</th>${Array.from({length:12},(_,i)=>`<th>${coverageLabel(i)}</th>`).join('')}</tr></thead><tbody>${d.accounts.map(a=>`<tr><th scope="row"><strong>${esc(a.name)}</strong>${a.hidden?'<small>Hidden account</small>':''}<button class="link-button" data-coverage-range="${esc(a.account_id)}">Expected range</button></th>${a.months.map((c,index)=>`<td><button class="coverage-cell coverage-${c.status}" data-coverage-account="${esc(a.account_id)}" data-coverage-month="${c.month}" aria-label="${esc(a.name)} · ${c.month} · ${coverageLabels[c.status]}"><strong class="cell-month">${coverageLabel(index)}</strong><span>${coverageLabels[c.status]}</span><small>${c.transactions} entries</small></button></td>`).join('')}</tr>`).join('')}</tbody></table></div>${!d.accounts.length?'<p>No active accounts in this ownership view.</p>':''}</div></section>`;
}
extraViews.coverage=coverageView;
function coverageMonthModal(a,on){
 const c=a.months.find(x=>x.month===on);
 modal(`${a.name} · ${on}`,`<form id="coverage-confirm" data-account="${esc(a.account_id)}" data-month="${on}"><p class="coverage-cell coverage-${c.status}">${coverageLabels[c.status]}</p><p>${c.transactions} transactions · ${c.bank_records} with bank-feed evidence · ${c.pending} pending · ${c.needs_category} need category review</p><p>${c.covered_days} of ${c.days} days covered by statements with no known exclusions. Balance observations: ${c.balance_dates.map(esc).join(', ')||'none this month'}.</p>${c.warnings.map(w=>`<p class="warning">${esc(w)}</p>`).join('')}<h3>Imported evidence</h3>${c.files.map(f=>`<p><strong>${esc(f.filename)}</strong><br>${f.start?`${esc(f.start)} to ${esc(f.end)}`:'Activity file; full statement period not established'}${f.excluded?` · ${f.excluded} excluded`:''}</p>`).join('')||'<p>No imported statement or activity-file evidence for this month.</p>'}${c.confirmation?`<p>Previously confirmed ${esc(c.confirmation.at.slice(0,10))}. ${esc(c.confirmation.note)}</p>`:''}<div class="section-actions"><button type="button" class="secondary" data-coverage-activity="${esc(a.account_id)}" data-month="${on}">View transactions</button><button type="button" class="secondary" data-coverage-import>Import missing history</button></div>${c.expected&&on<localDate().slice(0,7)?`<label>Reconciliation note<textarea name="note" maxlength="1000">${esc(c.confirmation?.note||'')}</textarea></label><label class="inline-check"><input name="confirmed" type="checkbox" required>I checked the full month against my records, including any zero-activity period. This is not just a category review.</label><div class="form-actions"><button type="submit" class="primary">Mark reconciled</button>${c.confirmation?'<button type="button" class="secondary" data-coverage-reopen>Reopen month</button>':''}</div>`:'<p>Only completed months inside the expected range can be marked reconciled.</p>'}</form>`);
}
document.addEventListener('click',async e=>{
 const year=e.target.closest('[data-coverage-year]'),range=e.target.closest('[data-coverage-range]'),cell=e.target.closest('[data-coverage-month]'),activity=e.target.closest('[data-coverage-activity]');
 try{
  if(year){coverageYear+=Number(year.dataset.coverageYear);render();}
  if(e.target.closest('[data-coverage-retry]')){coverageCache=null;render();}
  if(range){const a=coverageCache.data.accounts.find(x=>x.account_id===range.dataset.coverageRange),p=a.profile;modal('Expected account history',`<form id="coverage-range" data-account="${esc(a.account_id)}"><p>${esc(a.name)}</p><label class="inline-check"><input type="checkbox" name="tracked" ${p.tracked===false?'':'checked'}>Track monthly history for this account</label><label>First expected month (optional)<input type="month" name="start" value="${esc(p.start||'')}"></label><label>Last expected month (optional)<input type="month" name="end" value="${esc(p.end||'')}"></label><p>Blank dates keep the range open. This changes coverage expectations only.</p>${formFooter('Save range')}</form>`);}
  if(cell){coverageMonthModal(coverageCache.data.accounts.find(a=>a.account_id===cell.dataset.coverageAccount),cell.dataset.coverageMonth);}
  if(activity){const on=activity.dataset.month,aid=activity.dataset.coverageActivity;closeModal();const a=state.accounts.find(x=>x.id===aid);await openMonthActivity(on,isInvestmentAccount(a)?'investments':'transactions',{account:aid});}
  if(e.target.closest('[data-coverage-import]')){closeModal();importModal();}
  if(e.target.closest('[data-coverage-reopen]')){const f=$('#coverage-confirm');await api(`/api/coverage/${f.dataset.account}/confirm`,'POST',{month:f.dataset.month,reopen:true});closeModal();await refresh();}
 }catch(error){if($('#modal').open)formError(error);else announce(error.message,true);}
});
document.addEventListener('change',e=>{if(e.target.id==='coverage-year'){const y=Number(e.target.value);if(Number.isInteger(y)&&y>=1900&&y<=2100){coverageYear=y;render();}}});
document.addEventListener('submit',async e=>{
 const f=e.target;if(!['coverage-range','coverage-confirm'].includes(f.id))return;e.preventDefault();const b=f.querySelector('[type="submit"]');b.disabled=true;
 try{const v=Object.fromEntries(new FormData(f));if(f.id==='coverage-range')await api(`/api/coverage/${f.dataset.account}/range`,'POST',{...v,tracked:v.tracked==='on'});else{const c=coverageCache.data.accounts.find(a=>a.account_id===f.dataset.account).months.find(x=>x.month===f.dataset.month);await api(`/api/coverage/${f.dataset.account}/confirm`,'POST',{month:c.month,fingerprint:c.fingerprint,confirmed:v.confirmed==='on',note:v.note});}closeModal();await refresh();}
 catch(error){formError(error);}finally{b.disabled=false;}
});
