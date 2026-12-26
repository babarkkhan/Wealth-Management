'use strict';
(()=>{
 const base=investmentsView;
 investmentsView=function(){
  const button='<div class="section-actions"><button class="secondary" type="button" data-invest-file>Import lots or balances</button></div>';
  return button+base();
 };
 document.addEventListener('click',e=>{
  if(!e.target.closest('[data-invest-file]'))return;
  const accounts=state.accounts.filter(a=>reportAccount(a)&&isInvestmentAccount(a)&&a.currency==='USD'&&!a.hidden&&!a.archived);
  if(!accounts.length){
   modal('Add an investment account','<p>Create or link a USD brokerage or IRA first.</p><button class="primary" data-action="account">Add account</button>');
   return;
  }
  modal('Import investment records',`<form id="upload-investment-records">
  <label>Account<select name="account_id">${accounts.map(a=>`<option value="${esc(a.id)}">${esc(a.name)}</option>`).join('')}</select></label>
  <label>File type<select name="format"><option value="lots">Open lots</option><option value="history">Schwab Account Value History</option><option value="performance">Schwab Portfolio Performance</option></select></label>
  <div data-lot-options><label>Snapshot date<input type="date" name="date" required value="${localDate()}"></label>
  <label class="inline-check" data-is-roth><input name="roth" type="checkbox">I verified this is a Roth IRA</label>
  <p>Include all open lots in one CSV. Use adjusted total basis per lot, the same price per symbol, and Equity, ETF, Mutual Fund or Partnership. This updates the planner only. Record a separate balance for net worth.</p>
  <p><code>symbol,description,asset_type,opened,quantity,basis,price</code></p></div>
  <p data-value-options>Use <code>date,value</code> for completed days only. Confirm the source above matches the report.</p>
  <label>CSV file · ISO dates · 1 MiB maximum<input type="file" name="file" accept=".csv" required></label>
  <div role="status" data-proposal></div>${formFooter('Check file')}</form>`);
  const form=$('#upload-investment-records'),fields=form.elements,button=form.querySelector('[type=submit]'),result=form.querySelector('[data-proposal]');
  let pending=null,generation=0;
  function reset(){
   pending=null;generation++;button.textContent='Check file';result.textContent='';
   const lots=fields.format.value==='lots',ira=accounts.find(a=>a.id===fields.account_id.value)?.bank_type==='ira';
   form.querySelector('[data-value-options]').hidden=lots;
   form.querySelector('[data-lot-options]').hidden=!lots;
   form.querySelector('[data-is-roth]').hidden=!ira;
   fields.roth.required=lots&&ira;fields.roth.checked=false;fields.date.required=lots;
  }
  reset();
  form.addEventListener('change',event=>{if(event.target!==fields.roth)reset();else{pending=null;generation++;result.textContent='';button.textContent='Check file';}});
  form.addEventListener('submit',async event=>{
   event.preventDefault();event.stopPropagation();button.disabled=true;
   const version=generation;
   try{
    if(pending){
     if(state.revision!==pending.preview_revision)throw Error('The workspace changed. Check the file again.');
     await api('/api/investments/save','POST',pending);
     closeModal();await refresh();announce('Investment records saved.');return;
    }
    const file=fields.file.files[0];
    if(!file||file.size>1024*1024)throw Error('Choose a CSV up to 1 MiB.');
    const values={account_id:fields.account_id.value,format:fields.format.value,date:fields.date.value,roth:fields.roth.checked,csv:new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer())};
    const p=await api('/api/investments/check','POST',values);
    if(version!==generation||!form.isConnected)return;
    pending={...values,preview_revision:p.revision};
    result.innerHTML=values.format==='lots'?`<p>${p.count} lots · ${p.symbols} symbols · ${cash(p.total)} in securities</p>${p.repeated?'<p class="warning">Identical rows detected. Confirm all lots are distinct before saving.</p>':''}`:`<p>${p.count} new balances · ${p.skipped} already recorded</p>`;
    button.textContent='Save verified records';
   }catch(error){pending=null;button.textContent='Check file';formError(error);}
   finally{button.disabled=false;}
  });
 });
})();
