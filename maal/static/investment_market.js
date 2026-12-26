'use strict';
// Transient IEX quotes never overwrite the provider's dated balances or a user's draft.
const investmentMarket=(()=>{
 let prices={},key='',last=0,busy=false,warning='';
 const stamp=t=>new Date(t).toLocaleString('en-US',{timeZone:'America/New_York',month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'});
 const stale=t=>!t||Date.now()-Date.parse(t)>15*60*1000;
 const price=p=>privateText('$'+p);
 function line(sym,plan){
  if(!state.quotes?.connected)return '';
  const q=prices[sym];
  if(!q)return '<small>No IEX quote</small>';
  const parts=[];
  if(q.last){
   parts.push(`<span>Last ${price(q.last)} · ${esc(stamp(q.trade_time))}${stale(q.trade_time)?' · Older price':''}</span>`);
   if(plan&&!stale(q.trade_time)&&!warning)parts.push('<button type="button" class="secondary" data-iex-use>Use last price</button>');
  }
  if(q.bid&&q.ask)parts.push(`<span>Bid ${price(q.bid)} / Ask ${price(q.ask)} · ${esc(stamp(q.quote_time))}${stale(q.quote_time)?' · Older quote':''}</span>`);
  return `<small class="iex-line">IEX · ${parts.join(' ')}</small>`;
 }
 function slot(sym,plan=false){
  if(!state.quotes?.connected)return '';
  return `<div class="iex-slot" data-iex="${esc(sym)}" data-model="${plan?'1':'0'}">${line(sym,plan)}</div>`;
 }
 function header(){
  if(!state.quotes||state.demo)return '';
  return `<div class="market-bar card"><div><strong>Market data</strong><small data-iex-status>${state.quotes.connected?'Alpaca · IEX only':'Optional IEX quotes for stocks and ETFs'}</small></div>
   <button type="button" class="secondary" data-iex-settings>${state.quotes.connected?'Manage Alpaca':'Connect Alpaca'}</button></div>`;
 }
 function active(){return page==='investments'&&!document.hidden&&state?.quotes?.connected;}
 function tag(){return [reportScope,state.quotes.version,state.revision].join('/');}
 function display(){
  if(!active())return;
  const label=$('[data-iex-status]');
  if(label)label.textContent=warning||(busy?'Checking IEX…':'Alpaca · IEX only · Times in Eastern');
  document.querySelectorAll('[data-iex]').forEach(el=>{el.innerHTML=line(el.dataset.iex,el.dataset.model==='1');});
 }
 function marketHours(){
  const bits=Object.fromEntries(new Intl.DateTimeFormat('en-US',{weekday:'short',hour:'2-digit',hourCycle:'h23',minute:'2-digit',timeZone:'America/New_York'}).formatToParts(new Date()).map(p=>[p.type,p.value]));
  const minutes=Number(bits.hour)*60+Number(bits.minute);
  return !['Sat','Sun'].includes(bits.weekday)&&minutes>=570&&minutes<960;
 }
 async function update(timer=false){
  if(!active()||busy)return;
  const id=tag();
  if(key!==id){prices={};last=0;key=id;warning='';}
  if(Date.now()-last<60000||timer&&last&&!marketHours()){display();return;}
  busy=true;last=Date.now();display();
  try{
   const data=await api('/api/quotes/latest','POST',{scope:reportScope});
   if(active()&&tag()===id){
    prices=data.prices||{};
    warning=!data.connected?'Alpaca disconnected. Refresh this page.':!Object.keys(prices).length?'IEX returned no prices. Showing dated holdings.':'';
   }
  }catch(e){warning='IEX unavailable. Check quote times or reconnect Alpaca.';}
  finally{
   busy=false;
   if(active()&&tag()!==id){void update();}else display();
  }
 }
 function setup(){
  const connected=state.quotes.connected;
  modal('Alpaca market data',`<form id="iex-settings" autocomplete="off">
   <p>Use a free paper account. In the <a href="https://app.alpaca.markets/" target="_blank" rel="noreferrer">Alpaca dashboard</a>, switch to Paper and open API Keys. Keep your existing keys if another app uses them.</p>
   <p>Maal encrypts these keys on this server and requests IEX quotes for visible ticker symbols only. No balances, quantities or lot history go to Alpaca.</p>
   <label>Paper key ID<input name="key" type="password" placeholder="PK…" required autocomplete="off" spellcheck="false" maxlength="64"></label>
   <label>Secret key<input name="secret" type="password" required autocomplete="new-password" spellcheck="false" maxlength="150"></label>
   <div class="form-actions">${connected?'<button class="secondary" type="button" data-iex-remove>Disconnect</button>':''}<button class="primary" type="submit">Test &amp; save</button></div>
  </form>`);
  const f=$('#iex-settings');
  const clear=()=>{f.reset();};
  $('#modal').addEventListener('close',clear,{once:true});
  async function save(remove){
   const data=remove?{disconnect:true}:Object.fromEntries(new FormData(f));
   f.querySelectorAll('button').forEach(el=>el.disabled=true);
   try{
    const result=await api('/api/quotes/settings','POST',{...data,version:state.quotes.version});
    state.quotes=result;key='';prices={};last=0;warning='';
    if(f.isConnected&&$('#modal').open)closeModal();
    render();
    announce(remove?'Alpaca disconnected.':'Alpaca IEX quotes connected.');
   }catch(error){formError(error);}
   finally{clear();f.querySelectorAll('button').forEach(el=>el.disabled=false);}
  }
  f.addEventListener('submit',e=>{e.preventDefault();e.stopPropagation();void save(false);});
  f.querySelector('[data-iex-remove]')?.addEventListener('click',()=>void save(true));
 }
 document.addEventListener('click',e=>{
  if(e.target.closest('[data-iex-settings]'))setup();
  const holder=e.target.closest('[data-iex-use]')?.closest('[data-iex]');
  if(holder){
   const q=prices[holder.dataset.iex];
   const input=holder.closest('.lot-body')?.querySelector('[data-lot-field="price"]');
   if(!input||!q||stale(q.trade_time)||warning||key!==tag()){display();return;}
   input.value=q.last;input.dispatchEvent(new Event('input',{bubbles:true}));
  }
 });
 document.addEventListener('visibilitychange',()=>void update());
 setInterval(()=>void update(true),60000);
 return {header,slot,update};
})();
