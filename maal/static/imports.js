'use strict';
let fileJob=null;
let selectedFiles=[];
let returnedImport=null;
function importNav(stage){return `<button type="button" class="secondary" data-upload-back="${stage}">Back${stage==='files'?' to files':''}</button><button type="button" class="link-button" data-upload-remove-current>Remove attachment</button>`;}
function rememberImportFile(job){
 const file=job.files[job.index];if(!file)return;
 job.drafts??={};job.drafts[fileKey(file)]={current:{...job.current},mapping:job.mapping?{...job.mapping}:null,columnInfo:job.columnInfo,optionsInfo:job.optionsInfo};
}
function rememberImportForm(job){
 const form=$('#upload-columns')||$('#upload-options');if(!form?.elements)return;
 const values=Object.fromEntries(new FormData(form));
 if(form.id==='upload-columns'){
  job.mapping={...values,reverse_sign:values.reverse_sign==='on'};
  Object.assign(job.current,{mapping:{date:values.date,description:values.description,amount:values.amount,debit:values.debit,credit:values.credit},date_format:values.date_format,amount_mode:values.amount_mode,reverse_sign:values.reverse_sign==='on'});
 }else Object.assign(job.current,values,{header_row:Number(values.header_row||1),delimiter:values.delimiter==='tab'?'\t':values.delimiter||','});
 rememberImportFile(job);
}
async function importBackToFiles(job,preserveForm=true){
 if(preserveForm)rememberImportForm(job);const files=[...job.files];fileJob=null;
 if(job.ids.length)await api('/api/import/cancel','POST',{ids:job.ids});
 returnedImport={drafts:job.drafts||{},accountId:job.accountId,autoPdf:job.autoPdf};
 importModal(files,true);
}
async function editImportFile(job,id){
 captureImportReview(job);
 const key=job.previewFiles?.[id],index=job.files.findIndex(f=>fileKey(f)===key);
 if(index<0)throw new Error('Return to files to check this attachment again.');
 await api('/api/import/cancel','POST',{ids:[id]});
 if(fileJob!==job)return;
 job.ids=job.ids.filter(x=>x!==id);delete job.previewFiles[id];
 job.index=index;job.returnToReview=true;
 await prepareFile(job,true);
}
async function removeImportAttachment(job,index,review=false){
 const file=job.files[index];if(!file)return;
 if(job.pendingAccount?.index===index)job.pendingAccount=null;
 captureImportReview(job);
 const key=fileKey(file),ids=job.ids.filter(id=>job.previewFiles?.[id]===key);
 if(ids.length)await api('/api/import/cancel','POST',{ids});
 if(fileJob!==job)return;
 job.ids=job.ids.filter(id=>!ids.includes(id));ids.forEach(id=>{delete job.previewFiles[id];});
 job.failures=(job.failures||[]).filter(f=>f.index!==index).map(f=>({...f,index:f.index>index?f.index-1:f.index}));
 job.files.splice(index,1);selectedFiles=selectedFiles.filter(f=>fileKey(f)!==key);
 if(job.drafts)delete job.drafts[key];
 if(review){job.index=job.files.length;await batchReview(job);}
 else if(job.returnToReview){job.index=job.files.length;job.returnToReview=false;await batchReview(job);}
 else{job.index=Math.min(index,job.files.length);await prepareFile(job);}
}
function captureImportReview(job){
 const form=$('#upload-commit');if(!form?.querySelectorAll||!job.review)return;
 job.choices??={};
 job.review.files.forEach((file,n)=>{job.choices[file.id]={rows:[...form.querySelectorAll(`.batch-row[data-file="${n}"]:checked`)].map(x=>Number(x.value)),links:[...form.querySelectorAll(`.batch-link[data-file="${n}"]`)].filter(x=>x.value).map(x=>({row:Number(x.dataset.row),target:x.value})),duplicates:file.rows.map(importNeedsReview),balance:!!form.querySelector(`.batch-balance[data-file="${n}"]:checked`)};});
}
function importNeedsReview(row){return row.duplicate_review_required??!!row.possible_duplicate;}
function importRowChecked(job,file,i){const old=job.choices?.[file.id];return old?old.rows.includes(i)&&(!importNeedsReview(file.rows[i])||old.duplicates[i]):!importNeedsReview(file.rows[i]);}
function importSelectionCounts(job,form){
 let selected=0,linked=0,total=0,strong=0;
 job.review.files.forEach((file,n)=>{total+=file.rows.length;const rows=[...form.querySelectorAll(`.batch-row[data-file="${n}"]:checked`)];selected+=rows.length;strong+=rows.filter(x=>importNeedsReview(file.rows[Number(x.value)])).length;linked+=[...form.querySelectorAll(`.batch-link[data-file="${n}"]`)].filter(x=>x.value).length;});
 return {selected,linked,excluded:total-selected-linked,strong};
}
function updateImportSelection(reset=false){
 const job=fileJob,form=$('#upload-commit');if(!job?.review||!form?.querySelectorAll)return;
 const counts=importSelectionCounts(job,form),summary=$('#import-selection-summary'),label=$('#import-excluded-label'),ack=form.querySelector('[name="confirm_excluded"]'),allow=form.querySelector('[name="allow_duplicates"]');
 if(summary)summary.textContent=`${counts.selected} selected · ${counts.linked} linked to existing entries · ${counts.excluded} excluded`;
 if(label)label.textContent=`I reviewed the ${counts.excluded} excluded rows; they will not be imported`;
 if(ack){ack.required=counts.excluded>0;ack.closest('label').classList.toggle('hidden',!counts.excluded);if(reset)ack.checked=false;}
 if(allow){allow.required=counts.strong>0;if(reset)allow.checked=false;}
}
function importSavedLink(job,file,i){const target=job.choices?.[file.id]?.links.find(l=>l.row===i)?.target;return file.rows[i].duplicate_candidates?.some(c=>c.id===target)&&state.transactions.some(t=>t.id===target)?target:'';}
function importDuplicateEvidence(row,file,review){
 const matches=row.duplicate_candidates||[];
 if(!matches.length)return '<small>Possible overlap — recheck before saving.</small>';
 const likely=matches.some(c=>c.confidence==='likely');
 return `<details class="duplicate-evidence"><summary>${likely?'Exact fields match':matches.some(c=>c.confidence==='possible')?'Matching description, nearby date':'Weak amount/date match'} · ${matches.length} candidate(s)</summary><p class="help">${likely?'Matching account, amount, merchant and purchase or posting date. Repeated purchases can still be separate transactions.':matches.some(c=>c.confidence==='possible')?'Same account, amount and normalized description on nearby dates. Check whether this is a posting-date shift or a separate purchase.':'Amount/date only; description or reference differs. This alone does not prove a duplicate. Kept selected by default.'}</p>${matches.map(c=>{const existing=state.transactions.some(t=>t.id===c.id),source=review.files.find(f=>f.rows.some(t=>t.id===c.id)),position=source?.rows.findIndex(t=>t.id===c.id);return `<div class="duplicate-match"><strong>${existing?'Existing ledger':source?.id===file.id?'Earlier row in this attachment':'Another attachment'}</strong>${source?`<small>${esc(source.filename)} · source row ${source.rows[position].row??position+1}</small>`:''}<span>${esc(c.date)} · ${esc(c.description)}</span><small>${esc(c.reason)}</small></div>`;}).join('')}<p class="help">Leave unchecked to exclude; link to an existing entry to preserve this source; or select Import and confirm it is separate.</p></details>`;
}
const fileLimit=48,byteLimit=2*1024*1024;
function fileKey(file){return `${file.name}:${file.size}:${file.lastModified||0}`;}
function validateFiles(incoming,existing=[]){
 const files=[...existing],errors=[],seen=new Set(files.map(fileKey));
 for(const file of incoming){
  if(!/\.(pdf|xlsx|xls|csv|tsv)$/i.test(file.name)){errors.push(`${file.name}: use PDF, Excel, CSV or TSV.`);continue;}
  if(!file.size){errors.push(`${file.name}: this file is empty.`);continue;}
  if(file.size>byteLimit){errors.push(`${file.name}: exceeds the 2 MiB limit.`);continue;}
  if(seen.has(fileKey(file))){errors.push(`${file.name}: already in this selection.`);continue;}
  if(files.length>=fileLimit){errors.push(`${file.name}: choose at most 48 files per batch.`);continue;}
  seen.add(fileKey(file));files.push(file);
 }
 return {files,errors};
}
function renderFileSelection(errors=[]){
 const list=$('#selected-files');if(!list)return;
 list.innerHTML=selectedFiles.map((file,i)=>`<li><div><strong>${esc(file.name)}</strong><small>${esc(file.name.split('.').pop().toUpperCase())} · ${Math.max(1,Math.ceil(file.size/1024))} KiB</small></div><button type="button" class="link-button" data-file-remove="${i}" aria-label="Remove ${esc(file.name)}">Remove</button></li>`).join('');
 $('#file-selection-status').textContent=selectedFiles.length?`${selectedFiles.length} of 48 files selected. Nothing saved yet.`:'No files selected.';
 $('#file-errors').textContent=errors.join('\n');
 const button=$('#upload-files [type="submit"]');if(button)button.disabled=!selectedFiles.length;
}
function addSelectedFiles(files){const result=validateFiles(files,selectedFiles);selectedFiles=result.files;renderFileSelection(result.errors);}
importModal=function(files=[],returning=false){
 if(!state?.accounts){announce('Accounts are still loading. Try Import files again in a moment.');return;}
 if(!returning)returnedImport=null;
 if(!state.accounts.length){announce('Add or link an account first so imported records have a destination.');accountModal();return;}
 if(!accountOptions()){announce('No accounts in this view. Choose Household or add an account.',true);return;}
 selectedFiles=[];
 modal('Import files',`<form id="upload-files"><ol class="import-steps" aria-label="Import steps"><li class="current">1. Select files</li><li>2. Check statements</li><li>3. Review & save</li></ol><label>Destination account<select name="account_id"><option value="" ${returnedImport?.accountId?'':'selected'}>Detect per file</option>${accountOptions(returnedImport?.accountId)}</select></label>${returning?'<p class="help">Attachments and mappings are kept. Previews will be checked again before saving.</p>':''}<p class="help">Mix accounts in one batch. Maal asks when a file has no clear match.</p><section class="drop-zone" data-file-drop aria-label="File upload">${typeof icon==='function'?icon('imports'):''}<h2>Add statements</h2><p>Choose files or drop them here.</p><label class="secondary" for="statement-files">Choose files</label><input id="statement-files" type="file" name="files" accept=".pdf,.xlsx,.xls,.csv,.tsv" multiple aria-label="Choose statement files" aria-describedby="file-limits"><p id="file-limits">PDF, Excel, CSV or TSV · up to 48 files · 2 MiB each</p></section><div id="file-errors" class="file-errors" role="alert"></div><p id="file-selection-status" class="file-selection-status" role="status"></p><ul id="selected-files" class="file-list" aria-label="Selected files"></ul><details class="rule-options"><summary>Supported statements & checking options</summary><p class="help">PDF reading supports verified HSBC Premier USA checking, Schwab Investor Checking and Schwab Roth Contributory IRA layouts. For other layouts, use a bank CSV or Excel export. Only reviewed records are saved; original files are not retained.</p><label class="inline-check"><input name="auto_pdf" type="checkbox" ${returnedImport?.autoPdf===false?'':'checked'}>Check all PDF statements automatically</label></details><div class="form-actions"><button type="button" class="secondary" data-action="close">Back</button><button class="primary" type="submit">Check selected files</button></div></form>`);
 addSelectedFiles(Array.isArray(files)?files:[]);
};
function isFileDrag(e){return Array.from(e.dataTransfer?.types||[]).includes('Files');}
document.addEventListener('dragover',e=>{
 if(!isFileDrag(e))return;e.preventDefault();
 const zone=e.target.closest?.('[data-file-drop]');if(zone)zone.classList.add('drag-over');
 if(e.dataTransfer)e.dataTransfer.dropEffect=zone?'copy':'none';
});
document.addEventListener('dragleave',e=>{const zone=e.target.closest?.('[data-file-drop]');if(zone&&!zone.contains(e.relatedTarget))zone.classList.remove('drag-over');});
document.addEventListener('drop',e=>{
 if(!isFileDrag(e))return;e.preventDefault();
 document.querySelectorAll('[data-file-drop]').forEach(x=>x.classList.remove('drag-over'));
 const zone=e.target.closest?.('[data-file-drop]');
 if(!zone){announce('Drop statements in the Import files area.',true);return;}
 if(fileJob){formError(new Error('Finish or cancel the current batch before adding more files.'));return;}
 const files=Array.from(e.dataTransfer.files||[]),directories=Array.from(e.dataTransfer.items||[]).some(x=>x.webkitGetAsEntry?.()?.isDirectory);
 if(!$('#upload-files')){
  if($('#modal').open){formError(new Error('Close this dialog before importing files.'));return;}
  importModal();
 }
 if(!$('#upload-files'))return;
 addSelectedFiles(files);
 if(directories)$('#file-errors').textContent+='\nFolders cannot be imported. Select the files inside them.';
});
document.addEventListener('change',e=>{if(e.target.name==='amount_mode'){document.querySelectorAll('[data-amount-layout]').forEach(x=>x.classList.toggle('hidden',x.dataset.amountLayout!==e.target.value));}if(e.target.id==='statement-files'){addSelectedFiles(Array.from(e.target.files||[]));e.target.value='';}});
document.addEventListener('click',e=>{const button=e.target.closest('[data-file-remove]');if(button){selectedFiles.splice(Number(button.dataset.fileRemove),1);renderFileSelection();const next=$('[data-file-remove]')||$('#statement-files');next?.focus();}});
async function fileBytes(file){
 const bytes=new Uint8Array(await file.arrayBuffer());let binary='';
 for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
 return btoa(binary);
}
async function prepareFile(job,edit=false){
 if(fileJob!==job)return;
 if(job.index>=job.files.length){await batchReview(job);return;}
 const file=job.files[job.index];
 if(job.autoPdf&&!job.returnToReview&&file.name.toLowerCase().endsWith('.pdf')){await checkRemainingPdfs(job);return;}
 modal(`Prepare file ${job.index+1} of ${job.files.length}`,`<p>${esc(file.name)}</p><p role="status">Reading file information…</p><button type="button" class="secondary" data-upload-back="files">Back to files</button>`);
 try{
  const draft=job.drafts?.[fileKey(file)];
  job.current=draft?{...draft.current}:{name:file.name,content:await fileBytes(file),account_id:job.accountId};
  job.mapping=draft?.mapping||null;job.columnInfo=draft?.columnInfo;
  if(fileJob!==job)return;
  const suffix=file.name.split('.').pop().toLowerCase();
  const isExcel=['xlsx','xls'].includes(suffix),isPdf=suffix==='pdf';
  const info=draft?.optionsInfo||(isExcel?await api('/api/import/file/inspect','POST',job.current):{});
  job.optionsInfo=info;
  if(fileJob!==job)return;
  if(edit&&job.columnInfo&&!isPdf)columnsForFile(job,job.columnInfo);else importFileOptions(job);
 }catch(error){fileFailure(job,error);}
}
function importFileOptions(job){
 const file=job.files[job.index],suffix=file.name.split('.').pop().toLowerCase(),isExcel=['xlsx','xls'].includes(suffix),isPdf=suffix==='pdf',info=job.optionsInfo||{};
  modal(`Prepare file ${job.index+1} of ${job.files.length}`,`<form id="upload-options"><p><strong>${esc(file.name)}</strong></p><label>Destination account<select name="account_id"><option value="" ${job.current.account_id?'':'selected'}>Detect automatically</option>${accountOptions(job.current.account_id)}</select></label>${isExcel?`<label>Transaction sheet<select name="sheet">${info.sheets.map(n=>`<option ${n===job.current.sheet?'selected':''}>${esc(n)}</option>`).join('')}</select></label><p class="help">Only the selected sheet is imported. Select the workbook again in a later batch for another sheet. Excel date cells become YYYY-MM-DD; formulas are never calculated. XLS uses stored values.</p>`:''}${isPdf?'<p class="help">Choose the matching checking account for HSBC or Schwab bank statements, or Investment / IRA account for Schwab Roth. Statement totals must reconcile.</p>':`<label>Header row<input name="header_row" type="number" min="1" max="50" value="${job.current.header_row||1}" required></label>${isExcel?'':`<label>Separator<select name="delimiter"><option value="," ${job.current.delimiter===','?'selected':''}>Comma</option><option value=";" ${job.current.delimiter===';'?'selected':''}>Semicolon</option><option value="tab" ${job.current.delimiter==='\t'||(!job.current.delimiter&&suffix==='tsv')?'selected':''}>Tab</option></select></label>`}`}<div class="form-actions">${importNav('files')}${isPdf?'<button class="primary" type="button" data-upload-check-all>Check all remaining PDFs</button>':''}<button class="${isPdf?'secondary':'primary'}" type="submit">${isPdf?'Check statement':'Read columns'}</button></div></form>`);
}
function importFailureMessage(f){
 const destination=state.accounts.find(a=>a.id===f.accountId)?.name||'the selected account';
 if(!f.error.includes('previous PDF-to-account mapping'))return `${f.error} Destination: ${destination}.`;
 const linked=state.imports?.find(b=>!b.undone&&b.account_id===f.accountId&&b.statement?.last4);
 const bank=linked?.statement?.institution||({hsbc_pdf:'HSBC',schwab_pdf:'Schwab Roth',schwab_checking_pdf:'Schwab Checking'}[linked?.source_type]||'a bank');
 return linked?`${destination} is already linked to ${bank} statements ending ${linked.statement.last4}. This file belongs to a different account. Choose its matching destination using Back to files.`:`${destination} conflicts with an existing statement account link. Choose the matching destination using Back to files.`;
}
function failedFilesPanel(job){
 const failed=job.failures||[];
 return failed.length?`<section class="warning" aria-label="Files needing attention"><h3>${failed.length} file${failed.length===1?' needs':'s need'} attention</h3><p>These files are excluded from the ready-to-import set. Use Back to files to change the destination; your attachments will be kept.</p><ul>${failed.map(f=>`<li><strong>${esc(f.name)}</strong>: ${esc(importFailureMessage(f))} <button type="button" class="link-button" data-upload-remove-failed="${f.index}">Remove attachment</button></li>`).join('')}</ul><button type="button" class="secondary" data-upload-retry-failed>Retry failed PDFs</button></section>`:'';
}
function chooseStatementAccount(job,result,index,resume='next'){
 job.pendingAccount={index,resume};job.index=index;
 const s=result.statement||{},ids=result.account_ids||[];
 const accounts=state.accounts.filter(a=>ids.includes(a.id));
 modal('Choose statement account',`<form id="upload-account"><p><strong>${esc(job.files[index].name)}</strong></p><p>${s.last4?`${esc(s.institution||'Bank')} ${esc(s.account_type||'')} &middot; account ending ${esc(s.last4)}`:'Account details could not be verified'}${s.end?` &middot; ${esc(s.start)} to ${esc(s.end)}`:''}</p><p>${esc(result.message)} ${result.remember_account===false?'Your choice will not be reused for unrelated exports.':'Once confirmed, other files with this account identifier in this batch will use your choice. Saving remembers it for future uploads.'}</p>${accounts.length?`<label>Destination account<select name="account_id" required><option value="" selected disabled>Choose the matching account</option>${accounts.map(a=>`<option value="${esc(a.id)}">${esc(a.name)}</option>`).join('')}</select></label>`:'<p class="warning">No compatible destination is available. Go back and add or correct the account before retrying.</p>'}<p class="help">Nothing has been saved. Account names or the last four digits alone are not enough for automatic matching.</p><div class="form-actions">${importNav('files')}${accounts.length?'<button class="primary" type="submit">Use this account & continue</button>':''}</div></form>`);
}
async function checkPdf(job,index,accountId){
 const file=job.files[index];
 modal('Checking statements',`<ol class="import-steps" aria-label="Import steps"><li>1. Select files</li><li class="current">2. Check statements</li><li>3. Review & save</li></ol><progress class="import-progress" max="${job.files.length}" value="${index}" aria-label="Statements checked"></progress><p role="status">Checking file ${index+1} of ${job.files.length}: <strong>${esc(file.name)}</strong></p><p>${job.ids.length} files ready · ${(job.failures||[]).length} need attention</p><p>Nothing is written to the ledger during these checks. You can go back to change attachments without saving.</p><button type="button" class="secondary" data-upload-back="files">Back to files</button>`);
 try{
  const content=await fileBytes(file);
  if(fileJob!==job)return;
  const result=await api('/api/import/file/preview','POST',{name:file.name,content,account_id:accountId,batch_ids:job.ids});
  if(fileJob!==job){if(result.id)await api('/api/import/cancel','POST',{ids:[result.id]});return;}
  if(result.needs_account){chooseStatementAccount(job,result,index);return;}
  job.ids.push(result.id);job.previewFiles??={};job.previewFiles[result.id]=fileKey(file);
  job.drafts??={};job.drafts[fileKey(file)]={current:{name:file.name,content,account_id:result.account_id||accountId}};
  job.failures=(job.failures||[]).filter(f=>f.index!==index);
 }catch(error){
  if(fileJob!==job)return;
  job.failures=(job.failures||[]).filter(f=>f.index!==index);
  job.failures.push({index,name:file.name,accountId,error:error.message});
 }
}
async function checkRemainingPdfs(job){
 if(fileJob!==job||job.checking)return;
 job.checking=true;
 try{
  while(fileJob===job&&job.index<job.files.length&&job.files[job.index].name.toLowerCase().endsWith('.pdf')){
   await checkPdf(job,job.index,job.accountId||job.drafts?.[fileKey(job.files[job.index])]?.current.account_id||'');
   if(fileJob!==job||job.pendingAccount)return;
   job.index++;
  }
 }finally{job.checking=false;}
 if(fileJob===job)await prepareFile(job);
}
async function retryFailedPdfs(job){
 if(fileJob!==job||job.checking)return;
 job.checking=true;
 try{for(const failure of [...(job.failures||[])]){if(fileJob!==job)return;await checkPdf(job,failure.index,failure.accountId);if(job.pendingAccount){job.pendingAccount.resume='retry';return;}}}
 finally{job.checking=false;}
 if(fileJob===job)await batchReview(job);
}
function fileFailure(job,error){
 if(fileJob!==job)return;
 modal('File needs attention',`<p>${esc(job.files[job.index]?.name||'Batch')}</p><p class="form-error">${esc(error.message)}</p><p>Nothing in this batch has been written to the ledger.</p><div class="form-actions">${importNav('files')}<button type="button" class="primary" data-upload-retry>Try this file again</button></div>`);
}
const importDateFormats=[['%Y-%m-%d','YYYY-MM-DD'],['%m/%d/%Y','MM/DD/YYYY'],['%d/%m/%Y','DD/MM/YYYY']];
function detectImportDateFormat(sample,column){
 const dates=sample.map(r=>String(r[column]??'').trim()).filter(Boolean);
 if(!dates.length)return '';
 const fits=(text,format)=>{
  const parts=text.match(format==='%Y-%m-%d'?/^(\d{4})-(\d{1,2})-(\d{1,2})$/:/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  if(!parts)return false;
  const [a,b,c]=parts.slice(1).map(Number),year=format==='%Y-%m-%d'?a:c,month=format==='%Y-%m-%d'?b:format==='%m/%d/%Y'?a:b,day=format==='%Y-%m-%d'?c:format==='%m/%d/%Y'?b:a;
  const leap=year%4===0&&(year%100!==0||year%400===0),days=[31,leap?29:28,31,30,31,30,31,31,30,31,30,31];
  return year>=1&&month>=1&&month<=12&&day>=1&&day<=days[month-1];
 };
 const candidates=importDateFormats.filter(([f])=>dates.every(d=>fits(d,f)));
 return candidates.length===1?candidates[0][0]:'';
}
function importDateHint(format){return format?'Detected '+importDateFormats.find(([f])=>f===format)[1]+' from the preview dates. Check the format before continuing.':'Date format is unclear or day/month order is ambiguous in the preview. Choose the format used by this file.';}
function columnsForFile(job,info){
 const cols=info.columns,guess=terms=>cols.find(c=>terms.some(t=>c.toLowerCase().includes(t)))||cols[0];
 const colOptions=s=>cols.map(c=>`<option ${c===s?'selected':''}>${esc(c)}</option>`).join('');
 const last=job.mapping||{};
 const dateColumn=cols.includes(last.date)?last.date:guess(['date']),dateFormat=job.current.date_format&&dateColumn===last.date?job.current.date_format:detectImportDateFormat(info.sample,dateColumn);
 job.columnInfo=info;
 modal('Match transaction columns',`<form id="upload-columns"><p>${esc(job.current.name)} · ${info.count} rows · ${esc(accountName(job.current.account_id))}${job.current.auto_account?' &middot; Account matched':''}</p><div class="preview-table"><table><thead><tr>${cols.map(c=>`<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${info.sample.map(r=>`<tr>${cols.map(c=>`<td>${privateText(r[c])}</td>`).join('')}</tr>`).join('')}</tbody></table></div><div class="form-grid"><label>Date column<select name="date">${colOptions(dateColumn)}</select></label><label>Date format<select name="date_format" required aria-describedby="import-date-hint"><option value="" ${!dateFormat?'selected':''}>Choose date format</option>${importDateFormats.map(([v,l])=>`<option value="${v}" ${dateFormat===v?'selected':''}>${l}</option>`).join('')}</select><small id="import-date-hint" class="help">${importDateHint(dateFormat)}</small></label><label>Description column<select name="description">${colOptions(last.description||guess(['description','memo','payee']))}</select></label><label>Amount layout<select name="amount_mode"><option value="signed">One signed amount</option><option value="debit_credit" ${last.amount_mode==='debit_credit'?'selected':''}>Separate debit / credit</option></select></label><label data-amount-layout="signed" class="${last.amount_mode==='debit_credit'?'hidden':''}">Amount column<select name="amount">${colOptions(last.amount||guess(['amount']))}</select></label><label data-amount-layout="debit_credit" class="${last.amount_mode==='debit_credit'?'':'hidden'}">Debit column<select name="debit">${colOptions(last.debit||guess(['debit','withdrawal']))}</select></label><label data-amount-layout="debit_credit" class="${last.amount_mode==='debit_credit'?'':'hidden'}">Credit column<select name="credit">${colOptions(last.credit||guess(['credit','deposit']))}</select></label></div><label class="inline-check"><input name="reverse_sign" type="checkbox" ${last.reverse_sign?'checked':''}>Signed amounts show outflows as positive: reverse signs</label><div class="form-actions">${importNav('options')}<button class="primary" type="submit">Add to batch preview</button></div></form>`);
}
async function stageFile(job){
 rememberImportFile(job);
 const result=await api('/api/import/file/preview','POST',{...job.current,batch_ids:job.ids});
 if(fileJob!==job){if(result.id)await api('/api/import/cancel','POST',{ids:[result.id]});return;}
 if(result.needs_account){chooseStatementAccount(job,result,job.index,'stage');return;}
 job.ids.push(result.id);job.previewFiles??={};job.previewFiles[result.id]=fileKey(job.files[job.index]);
 if(job.returnToReview){job.returnToReview=false;job.index=job.files.length;await batchReview(job);}else{job.index++;await prepareFile(job);}
}
async function batchReview(job){
 if(fileJob!==job)return;
 captureImportReview(job);
 if(!job.ids.length){if(job.failures?.length){modal('No statements ready',`${failedFilesPanel(job)}<p>Nothing has been saved. Retry these files or cancel and select corrected statements.</p><button type="button" class="secondary" data-upload-back="files">Back to files</button>`);return;}await importBackToFiles(job);return;}
 modal('Checking batch','<p role="status">Refreshing duplicate checks…</p><button type="button" class="secondary" data-upload-back="files">Back to files</button>');
 await refresh();
 if(fileJob!==job)return;
 const review=await api('/api/import/batch/preview','POST',{ids:job.ids});
 if(fileJob!==job)return;
 if(state.revision!==review.revision){
  modal('Records changed','<p>Refresh the duplicate checks before importing. Your files are still attached.</p><div class="form-actions"><button type="button" data-upload-back="files">Back to files</button><button type="button" class="primary" data-upload-recheck>Recheck duplicates</button></div>');
  return;
 }
 job.review=review;
 modal('Review and import batch',`<form id="upload-commit">${failedFilesPanel(job)}<p>${review.files.length} file${review.files.length===1?'':'s'} · ${review.files.reduce((n,f)=>n+f.rows.length,0)} transactions · nothing saved yet.</p><p id="import-selection-summary" class="warning" role="status"></p><label>Show rows<select id="import-row-filter"><option value="all">All rows</option><option value="overlaps">Possible overlaps only</option><option value="new">Rows without overlap warnings</option></select></label><p class="help">Matches start unchecked. Each existing entry can cover one row per file. Additional repeats stay selected. When a file includes purchase and posting dates, Maal checks both against the matching merchant and signed amount. If every row matches, confirm the exclusions to save the activity check without importing the rows again.</p>${review.files.map((file,n)=>`<details class="import-file" ${n===0?'open':''}><summary><strong>${esc(file.filename)}</strong> · ${esc(accountName(file.account_id))}${file.account_match==='statement_link'?' &middot; Account matched':''} · ${file.rows.length} rows · ${file.rows.filter(t=>t.possible_duplicate).length} overlaps</summary><div class="section-actions"><button type="button" class="secondary" data-upload-edit="${n}">Edit mapping</button><button type="button" class="link-button" data-upload-remove="${n}">Remove attachment</button></div>${statementDetails(file.statement)}<div class="preview-table"><table><thead><tr><th>Import</th><th>Date</th><th>Description</th><th>Amount</th></tr></thead><tbody>${file.rows.map((t,i)=>`<tr data-import-overlap="${!!t.possible_duplicate}"><td><input class="batch-row" data-file="${n}" value="${i}" type="checkbox" ${importRowChecked(job,file,i)?'checked':''} aria-label="File ${n+1} row ${i+1}"></td><td>${esc(t.date)}</td><td>${esc(t.description)}${typeof brokerageDetails==='function'?brokerageDetails(t):''}${t.possible_duplicate?`${importDuplicateEvidence(t,file,review)}${(t.duplicate_candidates||[]).filter(c=>state.transactions.some(x=>x.id===c.id)).length?`<label>Or link this row to an existing entry<select class="batch-link" data-file="${n}" data-row="${i}"><option value="">Do not link</option>${t.duplicate_candidates.filter(c=>state.transactions.some(x=>x.id===c.id)).map(c=>`<option value="${c.id}" ${importSavedLink(job,file,i)===c.id?'selected':''}>${esc(c.date)} · ${esc(c.description)} · ${esc(c.reason)}</option>`).join('')}</select></label>`:''}`:''}</td><td class="amount">${privateText(t.amount)}</td></tr>`).join('')}</tbody></table></div>${file.statement.end?`<label class="inline-check"><input class="batch-balance" data-file="${n}" type="checkbox" ${file.balance_conflict?'disabled':job.choices?.[file.id]?.balance===false?'':'checked'}>Record ${statementIsRoth(file.statement)?'total account value (cash + securities)':'closing balance'} on ${esc(file.statement.end)}</label>${file.balance_conflict?'<p class="warning">Conflicting balance already exists. Review separately.</p>':''}`:''}</details>`).join('')}${job.failures?.length?'<label class="inline-check"><input name="confirm_failed" type="checkbox" required>I understand the failed files listed above will not be imported.</label>':''}<label class="inline-check"><input name="allow_duplicates" type="checkbox">I confirm any selected matches are separate transactions; remember this decision</label><label class="inline-check hidden"><input name="confirm_excluded" type="checkbox"><span id="import-excluded-label"></span></label><label class="inline-check"><input required type="checkbox">I checked all destination accounts, dates, signs and selected rows, including PDF account numbers</label><p class="help">Saving is atomic: either all selected files are saved, or none are. Each file has its own Undo in Import history. Saved classification rules apply automatically.</p><div class="form-actions"><button type="button" class="secondary" data-upload-back="review">Back</button><button type="button" class="secondary" data-upload-back="files">Manage attachments</button><button type="button" class="secondary" data-upload-recheck>Recheck duplicates</button><button class="primary" type="submit">Import selected files</button></div></form>`);
 updateImportSelection();
}
document.addEventListener('click',async e=>{
 const job=fileJob;if(!job)return;const moving=job.navigating;
 if(moving&&!e.target.closest('[data-upload-back]'))return;job.navigating=true;
 try{
  const back=e.target.closest('[data-upload-back]');
  if(back){if(back.dataset.uploadBack==='files'||job.busy||job.checking||moving)await importBackToFiles(job);else if(back.dataset.uploadBack==='options'){rememberImportForm(job);importFileOptions(job);}else await editImportFile(job,job.ids[job.ids.length-1]);return;}
  if(e.target.closest('[data-upload-remove-current]')){if(job.busy){rememberImportForm(job);job.files.splice(job.index,1);await importBackToFiles(job,false);}else await removeImportAttachment(job,job.index);return;}
  const failed=e.target.closest('[data-upload-remove-failed]');if(failed){await removeImportAttachment(job,Number(failed.dataset.uploadRemoveFailed),true);return;}
  const edit=e.target.closest('[data-upload-edit]');if(edit){await editImportFile(job,job.ids[Number(edit.dataset.uploadEdit)]);return;}
  if(e.target.closest('[data-upload-check-all]')){const f=$('#upload-options');job.accountId=f.elements.account_id.value;job.autoPdf=true;await checkRemainingPdfs(job);return;}
  if(e.target.closest('[data-upload-retry-failed]')){await retryFailedPdfs(job);return;}
  if(e.target.closest('[data-upload-skip]')){await removeImportAttachment(job,job.index);return;}
  if(e.target.closest('[data-upload-retry]'))await prepareFile(job);
  if(e.target.closest('[data-upload-recheck]'))await batchReview(job);
  const remove=e.target.closest('[data-upload-remove]');
  if(remove){const id=job.ids[Number(remove.dataset.uploadRemove)],index=job.files.findIndex(f=>fileKey(f)===job.previewFiles?.[id]);await removeImportAttachment(job,index,true);}
 }catch(error){formError(error);}finally{job.navigating=false;}
});
$('#modal').addEventListener('close',()=>{
 const job=fileJob;fileJob=null;selectedFiles=[];returnedImport=null;
 if(job?.ids.length)api('/api/import/cancel','POST',{ids:job.ids}).catch(()=>{});
});
document.addEventListener('submit',async e=>{
 const f=e.target;if(!f.id.startsWith('upload-'))return;e.preventDefault();if(fileJob?.navigating)return;
 const button=f.querySelector('[type="submit"]');button.disabled=true;const activeJob=fileJob;if(activeJob)activeJob.busy=true;
 try{
  const values=Object.fromEntries(new FormData(f));
  if(f.id==='upload-files'){
   const files=[...selectedFiles].sort((a,b)=>a.name.localeCompare(b.name));
   if(!files.length||validateFiles(files).errors.length)throw new Error('Choose 1–48 files, each at most 2 MiB.');
   fileJob={files,accountId:values.account_id||'',index:0,ids:[],mapping:null,autoPdf:values.auto_pdf==='on',failures:[],drafts:returnedImport?.drafts||{},previewFiles:{},choices:{}};returnedImport=null;await prepareFile(fileJob);
  }else if(f.id==='upload-account'){
   if(!values.account_id)throw new Error('Choose the matching account before continuing.');
   const job=fileJob,pending=job.pendingAccount;if(!pending)return;
   job.pendingAccount=null;
   if(pending.resume==='columns'){job.current.account_id=values.account_id;job.current.auto_account=false;columnsForFile(job,job.columnInfo);rememberImportFile(job);}
   else if(pending.resume==='stage'){job.current.account_id=values.account_id;job.current.auto_account=false;await stageFile(job);}
   else{
    await checkPdf(job,pending.index,values.account_id);
    if(fileJob!==job||job.pendingAccount)return;
    if(pending.resume==='retry')await retryFailedPdfs(job);
    else{job.index=pending.index+1;await prepareFile(job);}
   }
  }else if(f.id==='upload-options'){
   const job=fileJob;Object.assign(job.current,values,{auto_account:false,header_row:Number(values.header_row||1),delimiter:values.delimiter==='tab'?'\t':values.delimiter||','});
   if(job.current.name.toLowerCase().endsWith('.pdf'))await stageFile(job);
   else{const info=await api('/api/import/file/inspect','POST',{...job.current,batch_ids:job.ids});if(fileJob!==job)return;
    job.columnInfo=info;
    if(info.needs_account){chooseStatementAccount(job,info,job.index,'columns');return;}
    job.current.account_id=info.account_id;job.current.auto_account=info.account_match==='statement_link';
    columnsForFile(job,info);rememberImportFile(job);
   }
  }else if(f.id==='upload-columns'){
   const job=fileJob;job.mapping={...values,reverse_sign:values.reverse_sign==='on'};
   Object.assign(job.current,{mapping:{date:values.date,description:values.description,amount:values.amount,debit:values.debit,credit:values.credit},date_format:values.date_format,amount_mode:values.amount_mode,reverse_sign:values.reverse_sign==='on'});
   await stageFile(job);
  }else if(f.id==='upload-commit'){
   const job=fileJob;
   if(job.failures?.length&&values.confirm_failed!=='on')throw new Error('Acknowledge the failed files before importing the successful set.');
   const counts=importSelectionCounts(job,f);
   if(counts.excluded&&values.confirm_excluded!=='on')throw new Error(`Review and confirm the ${counts.excluded} excluded rows before saving.`);
   const selections=job.ids.map((id,n)=>({rows:[...f.querySelectorAll(`.batch-row[data-file="${n}"]:checked`)].map(x=>Number(x.value)),links:[...f.querySelectorAll(`.batch-link[data-file="${n}"]`)].filter(x=>x.value).map(x=>({row:Number(x.dataset.row),target:x.value})),add_balance:!!f.querySelector(`.batch-balance[data-file="${n}"]:checked`),confirmed_account:true}));
   const result=await api('/api/import/batch/commit','POST',{ids:job.ids,selections,allow_duplicates:values.allow_duplicates==='on',confirm_excluded:values.confirm_excluded==='on'});
   fileJob=null;closeModal();page='imports';await refresh();announce(`Imported ${result.result} transactions across ${job.ids.length} file${job.ids.length===1?'':'s'}. Review everyday activity in Transactions and investment accounts in Investments.`);
  }
 }catch(error){formError(error);}finally{button.disabled=false;if(activeJob)activeJob.busy=false;}
});

document.addEventListener('change',e=>{if(e.target.classList?.contains('batch-link')&&e.target.value){const f=e.target.closest('form');const checkbox=f.querySelector(`.batch-row[data-file="${e.target.dataset.file}"][value="${e.target.dataset.row}"]`);if(checkbox)checkbox.checked=false;}});

// Re-evaluate when the user maps a different date column; never carry a date format
// from another file into an ambiguous preview. Explicit choices remain editable.
document.addEventListener('change',e=>{
 if(e.target.matches?.('#upload-columns [name="date"]')&&fileJob?.columnInfo){
  const format=detectImportDateFormat(fileJob.columnInfo.sample,e.target.value);
  e.target.form.elements.date_format.value=format;
  $('#import-date-hint').textContent=importDateHint(format);
 }
 if(e.target.matches?.('#upload-columns [name="date_format"]'))$('#import-date-hint').textContent='Date format selected for this file. Verify the dates in the batch preview.';
});

document.addEventListener('change',e=>{
 if(e.target.id==='import-row-filter')document.querySelectorAll('[data-import-overlap]').forEach(row=>row.classList.toggle('hidden',e.target.value!=='all'&&(row.dataset.importOverlap==='true')!==(e.target.value==='overlaps')));
 if(e.target.classList?.contains('batch-row')&&e.target.checked){const form=e.target.closest('form'),link=form.querySelector(`.batch-link[data-file="${e.target.dataset.file}"][data-row="${e.target.value}"]`);if(link)link.value='';}
 if(e.target.classList?.contains('batch-row')||e.target.classList?.contains('batch-link'))updateImportSelection(true);
});

function statementIsRoth(s){return s?.institution==='Schwab'&&s.account_type!=='Investor Checking'&&!(s.credits!==undefined&&s.debits!==undefined);}
function statementDetails(s){
 if(!s?.end)return '';
 if(!statementIsRoth(s))return `<p>${s.institution==='Schwab'?'Schwab Checking':'HSBC'} •••• ${esc(s.last4)} · ${esc(s.start)} to ${esc(s.end)}<br>Reconciled: ${cash(s.opening)} + ${cash(s.credits)} − ${cash(s.debits)} = ${cash(s.closing)}</p>`;
 const holdings=Array.isArray(s.holdings)?s.holdings:[],noncash=Array.isArray(s.noncash_activity)?s.noncash_activity:[];
 const missing=!Array.isArray(s.holdings)||!Array.isArray(s.noncash_activity);
 return `<section class="statement-detail"><p><strong>Schwab Roth IRA •••• ${esc(s.last4)}</strong> · ${esc(s.start)} to ${esc(s.end)}</p><p>Total account value ${cash(s.closing)} = cash ${cash(s.cash_closing)} + investments ${cash(s.investments_closing)}.<br>Account reconciliation: ${cash(s.opening)} + activity/income ${cash(s.transactions_income)} + market change ${cash(s.investment_change)} = ${cash(s.closing)}.</p>${(Array.isArray(s.warnings)?s.warnings:[]).map(w=>`<p class="help">${esc(w)}</p>`).join('')}${missing?'<p class="warning">Some statement details are unavailable. Recheck the original PDF before saving.</p>':''}<details><summary>${Array.isArray(s.holdings)?`Statement holdings (${holdings.length})`:'Holdings unavailable'} and ${Array.isArray(s.noncash_activity)?`noncash activity (${noncash.length})`:'noncash details unavailable'}</summary><div class="preview-table"><table><thead><tr><th>Holding</th><th>Quantity</th><th>Market value</th></tr></thead><tbody>${holdings.map(p=>`<tr><td>${esc(p.symbol)} · ${esc(p.description)}</td><td>${privateText(p.quantity)}</td><td>${cash(p.market_value)}</td></tr>`).join('')}</tbody></table></div>${noncash.map(p=>`<p>${esc(p.date)} · ${esc(p.description)} · ${privateText(p.quantity)} shares · reference value ${cash(p.reference_value)}. No cash ledger entry.</p>`).join('')}</details></section>`;
}
