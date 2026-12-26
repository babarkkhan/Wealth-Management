'use strict';
// Read-only scenario math. Quantities and prices use millionths. Money uses integer cents.
const lotMath=(()=>{
 function units(s,places=6){
  const match=String(s).trim().replace(/^(-?)\./,'$10.').match(/^(-?)(\d{1,12})(?:\.(\d{1,6}))?$/);
  if(!match||(match[3]||'').length>places)throw Error('Check the amount and decimal places.');
  return BigInt(match[1]+match[2]+(match[3]||'').padEnd(places,'0'));
 }
 const cents=x=>units(x,2);
 const round=(n,d)=>n<0n?-round(-n,d):(n+d/2n)/d;
 const shares=n=>(n/1000000n)+'.'+String(n%1000000n).padStart(6,'0');
 const quantity=n=>shares(n).replace(/\.?0+$/,'');
 const iso=d=>d.toISOString().slice(0,10);
 const shift=(s,n)=>iso(new Date(Date.parse(s+'T00:00:00Z')+86400000*n));
 function longOn(s){
  const [y,m,d]=s.split('-').map(Number);
  const anniversary=new Date(Date.UTC(y+1,m-1,d));
  if(anniversary.getUTCMonth()===m-1)anniversary.setUTCDate(d+1);
  return iso(anniversary);
 }
 function rollup(rows){
  const res={short:0n,long:0n,basis:0n,proceeds:0n};
  for(const x of rows){
   res[x.term==='Long Term'?'long':'short']+=cents(x.gain);
   res.basis+=cents(x.basis);res.proceeds+=cents(x.proceeds);
  }
  return res;
 }
 function taxation(st,lt,rates){
  if(st<0n&&lt>0n){lt+=st;st=0n;}
  else if(lt<0n&&st>0n){st+=lt;lt=0n;}
  if(lt<0n)lt=0n;
  if(st<0n)st=0n;
  return round(st*rates.short+lt*rates.long+(st+lt)*rates.extra,10000n);
 }
 function calc(book,request){
  const {method,date,price,mode,amount,custom={},average=false}=request;
  if(!/^\d{4}-\d\d-\d\d$/.test(date)||shift(date,0)!==date||date<request.asof)throw Error('Use a date on or after the lot snapshot.');
  const quote=units(price);
  if(quote<=0n)throw Error('Enter a positive hypothetical price. A zero quote does not establish a deductible loss.');
  const available=units(book.quantity);
  let wanted=method==='specific'?0n:mode==='usd'?round(cents(amount)*10000000000n,quote):units(amount);
  if(mode==='usd'&&method!=='specific'&&wanted>0n&&cents(amount)===round(available*quote,10000000000n))wanted=available;
  if(wanted>available||wanted<0n)throw Error('The requested amount exceeds the holding or is negative.');
  const rows=book.records.slice().sort((a,b)=>a.opened.localeCompare(b.opened)||a.line-b.line);
  if(!average&&method==='newest')rows.reverse();
  if(!average&&method==='highest')rows.sort((a,b)=>{
   const diff=cents(b.basis)*units(a.qty)-cents(a.basis)*units(b.qty);
   return diff>0n?1:diff<0n?-1:0;
  });
  if(average&&method!=='oldest')throw Error('Average cost requires oldest shares first here.');
  let qty=0n,basis=0n,proceeds=0n,short=0n,long=0n,loss=false;
  const parts=[];
  for(const r of rows){
   const capacity=units(r.qty),left=wanted-qty;
   const q=method==='specific'?units(custom[r.line]||'0'):(left<capacity?left:capacity);
   if(q<0n||q>capacity)throw Error('Check the selected shares on source row '+r.line+'.');
   if(!q)continue;
   qty+=q;
   const cost=average?round(cents(book.basis)*qty,available)-basis:round(cents(r.basis)*q,capacity);
   const sale=round(qty*quote,10000000000n)-proceeds;
   const gain=sale-cost;
   const lt=date>=longOn(r.opened);
   if(lt)long+=gain;else short+=gain;
   if(gain<0n)loss=true;
   basis+=cost;proceeds+=sale;
   parts.push({row:r,q,cost,sale,gain,lt});
  }
  if(!qty||qty>available||method!=='specific'&&qty!==wanted)throw Error('Enter shares or a dollar target within this position.');
  return {qty,short,long,proceeds,basis,parts,loss};
 }
 return {calc,longOn,shift,cents,quantity,rollup,taxation};
})();

const salePlanner=(()=>{
 const {calc,longOn,shift,cents,quantity,rollup,taxation}=lotMath;
 let account='',tab='Scenario',symbol='',year='',draft={},specific={};
 const usd=n=>cash(Number(n)/100);
 const field=(label,name,val='',kind='text')=>`<label>${esc(label)}<input class="private-input" data-lot-field="${name}" type="${kind}" ${kind==='text'?'inputmode="decimal"':''} value="${esc(val)}" autocomplete="off"></label>`;
 const select=(label,name,list,chosen)=>`<label>${esc(label)}<select data-lot-field="${name}">${list.map(([k,v])=>`<option value="${esc(k)}" ${k===chosen?'selected':''}>${esc(v)}</option>`).join('')}</select></label>`;
 const metric=(name,val)=>`<div><small>${esc(name)}</small><strong>${val}</strong></div>`;
 const grid=(...items)=>`<div class="lot-grid">${items.join('')}</div>`;
 const msg=s=>`<p class="lot-note">${esc(s)}</p>`;
 const entries=()=>state.accounts.filter(a=>reportAccount(a)&&isInvestmentAccount(a)).map(a=>{
  const p=(state.imports||[]).filter(i=>!i.undone&&i.account_id===a.id&&i.positions).map(i=>i.positions).sort((x,y)=>y.date.localeCompare(x.date))[0];
  if(p?.taxReport&&p.taxReport.date===p.date&&((a.bank_type==='ira'&&p.taxReport.role==='roth')||(a.bank_type==='brokerage'&&p.taxReport.role==='taxable')))return {a,p,r:p.taxReport};
 }).filter(Boolean).sort((x,y)=>y.r.role.localeCompare(x.r.role));
 const methods=[['oldest','Oldest first'],['newest','Newest first'],['highest','Highest basis first'],['specific','Choose lots']];
 function context(){
  const all=entries();
  if(!all.length)return;
  const info=all.find(i=>i.a.id===account)||all[0];
  const {a,p,r}=info;
  if(r.openOnly&&!['Scenario','Open lots'].includes(tab))tab='Scenario';
  if(a.id!==account||draft.snapshot!==r.date){account=a.id;symbol='';draft={};specific={};year='';}
  const positions=p.securities.filter(s=>r.open[s.symbol]).sort((x,y)=>x.symbol.localeCompare(y.symbol));
  const pos=positions.find(s=>s.symbol===symbol)||positions.find(s=>!special(s)&&Number(s.price)>0)||positions[0];
  if(!pos)return;
  symbol=pos.symbol;
  if(draft.symbol!==symbol){
   const {date,st,lt,stateRate,niit,otherS,otherL}=draft;
   draft={symbol,snapshot:r.date,date:date||[r.date,localDate()].sort()[1],st,lt,stateRate,niit,otherS,otherL,price:pos.price,mode:'shares',amount:pos.quantity,method:'oldest'};
   specific={};
  }
  return {all,a,p,r,pos,positions,book:r.open[symbol],roth:r.role==='roth',average:pos.asset_type==='Mutual Fund'};
 }
 const special=p=>p.asset_type==='Partnership'||/\b(LP|L\.P\.|PARTNERSHIP|MLP)\b/i.test(p.description);
 function archive(r){
  const conversions=r.role==='roth'?state.transactions.filter(t=>t.account_id===account&&t.status==='posted'&&t.brokerage?.action==='Journal'&&/ROTH CONV/i.test(t.description)).sort((a,b)=>b.date.localeCompare(a.date)):[];
  const timeline=conversions.length?`<details><summary>Roth conversions · ${conversions.length} posted</summary>${conversions.map(t=>`<div class="lot-compare"><b>${esc(t.date)}</b>${cash(t.amount)}</div>`).join('')}${msg('Ledger activity overlaps annual forms. Check Form 8606 and prior records for taxable portions and basis.')}</details>`:'';
  return timeline+r.forms.map(f=>{
   let body='';
   if(f.form==='1099'){
    body=grid(...f.boxes.map(b=>metric(b.form+' · '+b.box+' '+b.description,cash(b.amount))));
    if(f.sales.length)body+=`<h4>1099-B · ${f.sales.length} reported rows</h4>`+f.sales.map(x=>`<article>${privateText(x.description)}<small>${esc(x.opened)} → ${esc(x.closed)} · ${esc(x.term)} · 8949 ${esc(x.code)} · Basis reported to IRS ${esc(x.reported||'unspecified')}</small>${grid(metric('Proceeds',cash(x.proceeds)),metric('Basis',cash(x.basis)),metric('Wash loss disallowed',cash(x.disallowed||0)))}</article>`).join('');
   }
   if(f.form==='5498'){
    const fields=[['conversion','Box 3 · Roth conversion'],['fmv','Box 5 · Year-end value'],['contribution','Box 10 · Roth contributions']];
    body=grid(...fields.filter(([key])=>f[key]!=null&&f[key]!=='').map(([key,label])=>metric(label,cash(f[key]))));
    if(f.conversion!=null)body+=msg('Conversion amounts do not determine the taxable portion or your withdrawal basis.');
   }
   if(f.form==='8868')body=msg('UBTI extension document on file locally. Check with the custodian for the final 990-T status and any payment. This notice alone does not establish either.');
   if(f.items)body=f.items.map(x=>closedRow(x)).join('');
   return `<details><summary>${esc(f.year)} · ${esc(f.form)}${f.form==='8868'?' · UBTI extension':''}</summary>${body}</details>`;
  }).join('');
 }
 function closedRow(x){
  return `<article><b>${esc(x.symbol||x.name)}</b> · ${privateText(x.qty)} shares · ${esc(x.term)}
   <small>${esc(x.opened)} → ${esc(x.closed)}${x.line?' · Source row '+esc(x.line):''}</small>
   ${grid(metric('Proceeds',cash(x.proceeds)),metric('Basis',cash(x.basis)),metric('Gain / loss',cash(x.gain)))}
   ${x.line?`<small>${esc(x.name)} · Unit cost ${privateText(x.unit)} · Proceeds/share ${privateText(x.sale_unit)} · Unadjusted basis ${cash(x.original)} · Wash sale ${esc(x.wash)} · Disallowed ${cash(x.disallowed||0)}</small>`:''}</article>`;
 }
 function history(r,roth){
  const years=Array.from({length:Number(r.date.slice(0,4))-Number(r.start.slice(0,4))+1},(_,i)=>String(Number(r.date.slice(0,4))-i));
  if(!years.includes(year))year=years[0];
  const rows=r.closed.filter(x=>x.closed.startsWith(year));
  const totals=rollup(rows);
  return select('Year','year',years.map(y=>[y,y]),year)+grid(metric('Closed lots',rows.length),metric('Short term',usd(totals.short)),metric('Long term',usd(totals.long)),metric('Net realized',usd(totals.short+totals.long)))+
   msg((roth?'Roth performance only. ':'')+'Schwab closed lots from '+r.start+' through '+r.date+'. Earlier reports appear under Tax records.')+
   (rows.length?rows.map(closedRow).join(''):msg('No closed lots reported for this period.'));
 }
 function lotRows(book,choose=false){
  return msg('Rows refer to '+(book.filename||'the Schwab lot export')+'. Row numbers identify lots in this file.')+book.records.map(x=>`<article>
   <strong>${esc(x.opened)}</strong> · Row ${esc(x.line)} · ${esc(x.term)}
   ${grid(metric('Shares',privateText(x.qty)),metric('Basis per share',privateText('$'+x.unit)),metric('Basis',cash(x.basis)),metric('Gain / loss',cash(x.gain)))}
   <small>Market value ${cash(x.value)} · Long term from ${esc(longOn(x.opened))}</small>
   ${choose?`<div class="lot-pick">${field('Shares to model','row-'+x.line,specific[x.line]||'')}<button type="button" class="secondary" data-lot-all="${x.line}">All shares</button></div>`:''}
  </article>`).join('');
 }
 function scenario({r,pos,book,roth,average}){
  const manual=draft.method==='specific';
  const tax=!roth&&!special(pos);
  return `${typeof investmentMarket==='undefined'?'':investmentMarket.slot(pos.symbol,true)}<div class="lot-fields">
   ${field('Hypothetical price ($)','price',draft.price)}
   ${field('Sale date','date',draft.date,'date')}
   ${average?'<p>Average basis · oldest first</p>':select('Lot selection','method',methods,draft.method)}
   ${manual?'':select('Model by','mode',[['shares','Shares'],['usd','Gross proceeds ($)']],draft.mode)+field(draft.mode==='usd'?'Dollar target':'Shares','amount',draft.amount)}
  </div>
  ${average?msg('Mutual fund estimate using pooled average cost. Confirm your actual basis election with Schwab.'):''}
  ${tax?`<details class="lot-assumptions" open><summary>Tax assumptions · percent</summary>
   <div class="lot-fields">${field('Federal short term %','st',draft.st)}${field('Federal long term %','lt',draft.lt)}${field('State / local %','stateRate',draft.stateRate)}${select('NIIT assumption','niit',[['','Choose'],['0','Excluded'],['3.8','Full 3.8%']],draft.niit)}</div>
   <div class="lot-fields">${field('Other short-term net ($)','otherS',draft.otherS)}${field('Other long-term net ($)','otherL',draft.otherL)}</div>
   <small>Enter your marginal rates, including 0 where applicable. Other net amounts default to zero. Include other realized amounts, distributions and carryovers. With an open-lots CSV, enter all realized amounts separately.</small></details>`:''}
  ${manual?`<details open><summary>Select shares by acquisition</summary>${lotRows(book,true)}</details>`:''}
  <div data-lot-result aria-live="polite">${results({r,pos,book,roth,average})}</div>`;
 }
 function results({r,pos,book,roth,average}){
  try{
   const req={...draft,custom:specific,asof:r.date,average};
   const x=calc(book,req), yr=req.date.slice(0,4);
   const prior=rollup(r.closed.filter(t=>t.closed.startsWith(yr)&&t.closed<=req.date));
   let rates=null,otherS=0n,otherL=0n;
   const taxRate=v=>{
    const n=cents(v);
    if(n<0n||n>10000n)throw Error('Use a percentage between 0 and 100.');
    return n;
   };
   const delta=t=>{
    const cost=(s,l)=>taxation(prior.short+otherS+s,prior.long+otherL+l,rates);
    return cost(t.short,t.long)-cost(0n,0n);
   };
   let note='';
   if(roth)note=msg('Roth IRA · performance only. No taxable-account gain or withdrawal calculation.'+((r.forms||[]).some(f=>f.form==='8868')?' Review the UBTI notice in Tax records.':''));
   else if(special(pos))note=msg('Partnership · broker basis only. Tax estimates are disabled. Review the K-1 sales schedule, adjusted basis and ordinary income allocation.');
   else if([draft.st,draft.lt,draft.stateRate,draft.niit].every(v=>v!==undefined&&v!=='')){
    rates={short:taxRate(draft.st),long:taxRate(draft.lt),extra:taxRate(draft.stateRate)+taxRate(draft.niit)};
    otherS=cents(draft.otherS||'0');otherL=cents(draft.otherL||'0');
    note=grid(metric('Estimated tax change',usd(delta(x))),metric('After estimated tax',usd(x.proceeds-delta(x))))+
     msg('Flat marginal rates on positive net gains. Excludes bracket changes, ordinary-income loss deductions, special rates and fees. NIIT is a scenario assumption. Loss offsets assume eligibility.');
   }else note=msg('Enter all three rates and choose NIIT to estimate the tax change.');
   const net=x.short+x.long;
   let out=grid(metric('Gross proceeds',usd(x.proceeds)),metric('Basis',usd(x.basis)),metric('Gain / loss',usd(net)),metric('Shares',privateText(quantity(x.qty))))+
    grid(metric('Short term',usd(x.short)),metric('Long term',usd(x.long)),metric(yr+' realized before',usd(prior.short+prior.long)),metric('With scenario',usd(prior.short+prior.long+net)))+note;
   if(!roth&&x.loss){
    const from=shift(req.date,-30),until=shift(req.date,30);
    const hits=state.transactions.filter(t=>transactionInScope(t)&&t.status==='posted'&&t.brokerage?.symbol===symbol&&['Buy','Reinvest Shares'].includes(t.brokerage.action))
     .map(t=>t.brokerage.activity_date||t.date).filter(d=>from<=d&&d<=until);
    out+=`<p class="lot-warning">Loss lots · review ${esc(from)} through ${esc(until)}. ${hits.length?'Same-symbol purchases in visible accounts on '+esc([...new Set(hits)].sort().join(', '))+'.':'No matching purchases found in visible activity.'} Check reinvestments, hidden, spouse and IRA accounts, substantially identical securities and later purchases. No automatic wash-sale adjustment.</p>`;
   }
   if(!average){
    out+='<h4>Compare the same shares</h4>'+methods.slice(0,3).map(([method,name])=>{
     const t=calc(book,{...req,method,amount:quantity(x.qty),mode:'shares'});
     return `<div class="lot-compare"><b>${name}</b><span>Gain / loss ${usd(t.short+t.long)}</span>${rates?`<span>Tax change ${usd(delta(t))}</span>`:''}${t.loss&&!roth?'<small>Check wash sales</small>':''}</div>`;
    }).join('');
   }
   return out+`<details><summary>Modeled lots · ${x.parts.length}</summary>${x.parts.map(p=>`<article>${esc(p.row.opened)} · Row ${esc(p.row.line)} · ${p.lt?'Long term':'Short term'}${grid(metric('Shares',privateText(quantity(p.q))),metric('Basis',usd(p.cost)),metric('Gain / loss',usd(p.gain)))}</article>`).join('')}</details>`;
  }catch(err){return `<p class="lot-warning">${esc(err.message)}</p>`;}
 }
 function panel(){
  const c=context();if(!c)return '';
  const {a,r,all,positions,pos,book,roth}=c;
  const current=tab==='Scenario'||tab==='Open lots';
  const change=state.transactions.some(t=>t.account_id===a.id&&t.date>r.date);
  const losses=positions.filter(p=>Number(p.gain)<0);
  return `<div class="lot-toolbar">${select('Account','account',all.map(i=>[i.a.id,i.a.name]),account)}
   ${current?select('Holding','symbol',positions.map(s=>[s.symbol,s.symbol+' · '+s.description]),symbol):''}</div>
   <nav class="lot-nav" aria-label="Investment planning">${(r.openOnly?['Scenario','Open lots']:['Scenario','Open lots','Realized','Tax records']).map(x=>`<button type="button" aria-pressed="${tab===x}" data-lot-tab="${x}">${x}</button>`).join('')}</nav>
   <p class="lot-note">${roth?'Roth IRA':'Taxable brokerage'} · ${r.openOnly?'Open lots only':'Schwab snapshot'} ${esc(r.date)} · Simulation only</p>
   ${state.portfolios?.[a.id]?.changed?.length?`<p class="lot-warning">Lot refresh needed · ${esc(state.portfolios[a.id].changed.join(', '))}. Scenarios still use the dated Schwab lots.</p>`:''}
   ${change?'<p class="lot-warning">New activity since this snapshot. Verify current shares and basis before relying on this model.</p>':''}
   ${current?grid(metric('Shares',privateText(pos.quantity)),metric('Snapshot price',cash(pos.price)),metric('Open lots',book.records.length),metric('Unrealized',cash(pos.gain))):''}
   ${current&&!roth&&losses.length?`<details><summary>Positions showing losses · ${losses.length}</summary>${losses.map(s=>`<button type="button" class="secondary" data-lot-symbol="${esc(s.symbol)}">${esc(s.symbol)} ${cash(s.gain)}</button>`).join('')}${msg('Snapshot values only. Confirm tradability and wash-sale exposure.')}</details>`:''}
   ${tab==='Scenario'?scenario(c):tab==='Open lots'?lotRows(book):tab==='Realized'?history(r,roth):msg('Annual documents are separate from closed lots and never added to the ledger. Selected fields only. Originals remain in your downloads.')+archive(r)}
   <small>Prices are hypothetical. Rounding may differ from the broker. Verify basis, holding periods, account elections and specific-lot confirmation with the broker. See <a href="https://www.irs.gov/publications/p550" target="_blank" rel="noreferrer">IRS Publication 550</a>.</small>`;
 }
 function view(){
  if(!entries().length)return '';
  return `<details class="lot-planner card"><summary>Tax &amp; Sale Planner</summary><div class="lot-body">${panel()}</div></details>`;
 }
 function repaint(b){b.innerHTML=panel();}
 document.addEventListener('change',e=>{
  const k=e.target.dataset?.lotField;
  if(!k||e.target.tagName!=='SELECT')return;
  const v=e.target.value;
  if(k==='account'){account=v;symbol='';specific={};draft={};year='';}
  else if(k==='symbol')symbol=v;
  else if(k==='year')year=v;
  else {draft[k]=v;if(k==='mode')draft.amount='';}
  repaint(e.target.closest('.lot-body'));
 });
 document.addEventListener('input',e=>{
  const k=e.target.dataset?.lotField;if(!k||e.target.tagName!=='INPUT')return;
  if(k.startsWith('row-'))specific[k.slice(4)]=e.target.value;
  else draft[k]=e.target.value;
  const c=context();
  if(c)e.target.closest('.lot-body').querySelector('[data-lot-result]').innerHTML=results(c);
 });
 document.addEventListener('click',e=>{
  const btn=e.target.closest?.('[data-lot-tab],[data-lot-symbol],[data-lot-all]');if(!btn)return;
  const b=btn.closest('.lot-body'),d=btn.dataset;
  if(d.lotAll){
   const row=context().book.records.find(x=>String(x.line)===d.lotAll);
   const input=btn.closest('.lot-pick').querySelector('input');
   input.value=input.value===row.qty?'':row.qty;input.dispatchEvent(new Event('input',{bubbles:true}));return;
  }
  if(d.lotTab)tab=d.lotTab;
  if(d.lotSymbol){symbol=d.lotSymbol;tab='Scenario';}
  repaint(b);
  b.querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});
 });
 return {view};
})();
