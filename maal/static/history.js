'use strict';
const periods={'1M':1,'3M':3,'6M':6,YTD:0,'1Y':12,'2Y':24};
let range='2Y', display='Chart', indexPage=0;
try{
  const prefs=JSON.parse(localStorage.getItem('maal.demo.history')||'{}');
  if(Object.hasOwn(periods,prefs.range))range=prefs.range;
  if(prefs.display==='Table')display=prefs.display;
}catch{}
const labelDate=(day,year=true)=>new Intl.DateTimeFormat('en-US',{
  timeZone:'UTC',month:'short',...(year?{year:'numeric'}:{day:'numeric'})
}).format(Date.parse(day));

function historyStart(end,key){
  const [y,m,d]=end.split('-').map(Number);
  if(key==='YTD')return (y-1)+'-12-31';
  const month=m-1-periods[key];
  const last=new Date(Date.UTC(y,month+1,0)).getUTCDate();
  return new Date(Date.UTC(y,month,Math.min(last,d))).toISOString().slice(0,10);
}

function points(){
  const dates=state.history||[];
  if(!dates.length)return [];
  const start=historyStart(dates.at(-1).date,range);
  const days=dates.filter(row=>row.date>=start);
  const ids=state.accounts.filter(a=>!a.hidden).map(a=>a.id);
  // A missing account should never look like a drawdown to zero.
  if(!ids.length)return [];
  const complete=days.filter(row=>ids.every(id=>Number.isSafeInteger(row.balances[id])));
  return complete.map(row=>({date:row.date,value:ids.reduce((sum,id)=>sum+row.balances[id],0)}));
}

function plot(data){
  const values=data.map(p=>p.value),min=Math.min(...values),max=Math.max(...values);
  const path=values.map((v,i)=>(i?'L':'M')+(i*900/(values.length-1)).toFixed(1)+' '+(155-140*(v-min)/(max-min||1)).toFixed(1)).join(' ');
  const ticks=[0,.25,.5,.75,1].map(t=>labelDate(data[Math.round(t*(data.length-1))].date,data.length>300));
  return `<div class="plot"><svg viewBox="0 0 900 174" preserveAspectRatio="none" role="img" aria-label="Fictional account balance trend">
  <defs><linearGradient id="wash" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#0b967a" stop-opacity=".22"/><stop offset="1" stop-color="#0b967a" stop-opacity=".01"/></linearGradient></defs>
  <path d="M0 25H900 M0 85H900 M0 145H900" stroke="#d5e7e4" stroke-dasharray="3 5"/>
  <path d="${path} L900 174H0Z" fill="url(#wash)"/>
  <path d="${path}" fill="none" stroke="#087660" stroke-linejoin="round" stroke-width="2.5" vector-effect="non-scaling-stroke"/></svg>
  <input aria-label="Inspect a date" type="range" min="0" max="${data.length-1}" value="${data.length-1}" id="inspect-date">
  </div><div class="ticks">${ticks.map(t=>`<span>${t}</span>`).join('')}</div>`;
}

function historyTable(data){
  const start=indexPage*8;
  const slice=data.slice().reverse().slice(start,start+8);
  return `<table><thead><tr><th>Date</th><th>Net worth</th><th>Prior change</th></tr></thead><tbody>${slice.map((p,i)=>{
    const prev=data[data.length-start-i-2];
    return `<tr><td>${p.date}</td><td>${money(p.value)}</td><td>${prev?money(p.value-prev.value):'—'}</td></tr>`;
  }).join('')}</tbody></table>
  <div class="paginator"><button data-history-step="-1" ${start?'':'disabled'}>Newer</button>
  ${start+1}–${start+slice.length} of ${data.length}
  <button data-history-step="1" ${start+slice.length>=data.length?'disabled':''}>Older</button></div>`;
}
function historyPanel(){
  const data=points();
  if(data.length<2)return '<section class="panel"><h2>Balance history</h2>Record balances for every visible account on two or more shared dates.</section>';
  const latest=data.at(-1);
  const options=(keys,selected,key)=>keys.map(k=>`<button data-history-${key}="${k}" aria-pressed="${selected===k}">${k}</button>`).join('');
  return `<section class="panel trend"><div class="trend-head"><h2>Net worth history</h2>
    <div class="options">${options(['Chart','Table'],display,'mode')}</div></div>
    <div class="trend-head"><div class="options ranges">${options(Object.keys(periods),range,'range')}</div>
    <output id="reading">${latest.date} · ${money(latest.value)}</output></div>
    ${display==='Chart'?plot(data):historyTable(data)}
    <div class="trend-foot"><span>Prior change <b>${money(latest.value-data.at(-2).value)}</b></span>
    <span>${range} change <b>${money(latest.value-data[0].value)}</b></span></div></section>`;
}

function visibleLots(){
  return (state.lots||[]).filter(l=>state.accounts.some(a=>a.id===l.account_id&&!a.hidden&&a.type==='investment'));
}
function lotPanel(){
  const lots=visibleLots();
  if(!lots.length)return '';
  return `<section class="panel trend"><h2>Illustrative sale · ${esc(lots[0].name)}</h2>
    <div class="scenario"><label>Acquired <select id="lot-choice">${lots.map((l,i)=>`<option value="${i}">${esc(l.acquired)}</option>`).join('')}</select></label>
    <label>Shares <input id="shares" type="number" min="1" max="${lots[0].shares}" step="1" value="1"></label>
    <output id="sale">${saleText(lots[0],1)}</output></div></section>`;
}
function saleText(l,n){
  if(!Number.isInteger(n)||n<1||n>l.shares)return 'Choose between 1 and '+l.shares+' shares.';
  return 'Proceeds '+money(l.price*n)+' · Gain / loss '+money((l.price-l.unit_cost)*n);
}
document.addEventListener('input',e=>{
  if(e.target.id==='inspect-date'){
    const p=points()[+e.target.value];
    $('#reading').textContent=p.date+' · '+money(p.value);
  }
  if(['shares','lot-choice'].includes(e.target.id)){
    const l=visibleLots()[+$('#lot-choice').value];
    if(e.target.id==='lot-choice'){$('#shares').max=l.shares;$('#shares').value='1';}
    $('#sale').textContent=saleText(l,Number($('#shares').value));
  }
});
document.addEventListener('click',e=>{
  const b=e.target.closest('[data-history-mode],[data-history-range],[data-history-step]');
  if(!b)return;
  const {historyMode,historyRange,historyStep}=b.dataset;
  if(historyRange)range=historyRange;
  if(historyMode)display=historyMode;
  indexPage=historyStep?Math.max(0,indexPage+Number(historyStep)):0;
  try{localStorage.setItem('maal.demo.history',JSON.stringify({range,display}));}catch{}
  render();
  const key=historyMode?'mode':historyRange?'range':'step';
  const match=document.querySelector(`[data-history-${key}="${historyMode||historyRange||historyStep}"]:enabled`);
  (match||document.querySelector('[data-history-step]:enabled'))?.focus({preventScroll:true});
});
