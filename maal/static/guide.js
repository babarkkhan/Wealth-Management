'use strict';
pageLabels.guide=['LEARN MAAL','Help & rules','Set up accounts once, teach recurring transactions, and review exceptions.'];
function guideView(){
 const rules=(state.rules||[]).filter(r=>reportAccount(state.accounts.find(a=>a.id===r.account_id)));
 const topic=(title,body)=>`<details class="card guide-topic"><summary>${title}</summary><div class="card-body">${body}</div></details>`;
 return `${typeof aiPanel==='function'?aiPanel():''}${topic('Connect a bank or add an account',`
  <p>Link each feed to its own Maal account. Choose an existing account or create one while linking. Checking, savings and brokerage accounts are assets. Credit cards are liabilities. Reverse the sign if the bank sends debt as a negative balance.</p>
  <p>Hidden accounts keep syncing. They stay out of reports, transaction lists and CSV exports. To restore one, go to Accounts and select Show hidden accounts.</p>
  <button class="secondary" data-page="banks">Bank connections</button> <button class="link-button" data-page="accounts">Manage accounts</button>`)}
 ${topic('Import statements and check for gaps',`
  <p>Drop PDF, Excel or CSV files together. Verify any unclear accounts or columns, then review duplicates before saving. Coverage shows the history available for each month.</p>
  <p>SimpleFIN checks for updates about every two hours. Banks may update less frequently. Automatic import handles linked accounts and holds exceptions for review.</p>
  <button class="secondary" data-page="imports">Import history</button> <button class="link-button" data-page="coverage">Check coverage</button>`)}
 ${topic('Categorize purchases, refunds and transfers',`
  <p>Tap a category or select several transactions and choose <strong>Assign category</strong>. Preview changes before applying them. Matching history can replace older manual choices for the same account, description and direction.</p>
  <p>Use the purchase category for refunds. Mark both sides of your own transfers and credit card payments as Transfers. Security trades belong in Investments.</p>
  <p>For duplicate checks, compare the account, amount, date and description. Keep distinct purchases even if they look alike.</p>
  <button class="secondary" data-page="review">Review by merchant</button> <button class="link-button" data-page="matching">Transfers & duplicates</button>`)}
 ${topic('Understand balances and spending',`
  <p>Net worth uses the latest recorded balances through the end of the period. Net spending is posted expenses less refunds. Pending and unresolved transactions stay out of these spending totals.</p>
  <p>For older activity, choose All history. Investment balances count toward net worth. Holdings, returns and tax lots are not calculated.</p>
  <button class="secondary" data-page="reports">View reports</button>`)}
 <section class="card rule-list"><div class="card-head"><h2>Saved rules</h2><span class="pill">${rules.length}</span></div><div class="card-body">
 ${rules.length?`<label class="search-field">${icon('search')}<input type="search" id="rule-filter" aria-label="Search saved rules" placeholder="Search rules"></label>
 ${rules.map(r=>`<div class="row" data-rule-row><div><strong>${esc(r.pattern)}</strong><div class="subtle">${esc(accountName(r.account_id))} · ${esc(r.direction)} · ${esc(r.match)}</div>
 ${r.exclude_patterns?.length?`<small>Except ${r.exclude_patterns.map(esc).join(', ')}</small>`:''}
 <div>${esc(label(r.kind))} · ${categoryDisplay(r.category)}</div></div>
 <button class="link-button" data-rule-delete="${esc(r.id)}">Remove rule</button></div>`).join('')}<p hidden id="no-rules">No matching rules.</p>`:state.ai?.enabled?'<p>Rule creation is paused while AI is on.</p>':'<p>No rules in this view. Choose “Remember” when assigning a category to reuse it next time.</p>'}</div></section>`;
}
document.addEventListener('input',e=>{
 if(e.target.id!=='rule-filter')return;
 let count=0;
 for(const row of document.querySelectorAll('[data-rule-row]')){
  row.hidden=!row.textContent.toLowerCase().includes(e.target.value.trim().toLowerCase());
  if(!row.hidden)count++;
 }
 $('#no-rules').hidden=count>0;
});
document.addEventListener('click',async e=>{
 const button=e.target.closest('[data-rule-delete]');if(!button)return;
 const rule=state.rules.find(r=>r.id===button.dataset.ruleDelete);
 if(!rule||!window.confirm(`Remove the rule for “${rule.pattern}” on ${accountName(rule.account_id)}? Existing classifications will stay the same.`))return;
 try{await api(`/api/rules/${button.dataset.ruleDelete}/delete`,'POST',{});await refresh();announce('Rule removed. Existing classifications remain.');}catch(error){announce(error.message,true);}
});
