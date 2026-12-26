'use strict';
// Only explicit view choices are saved. Review shortcuts must not replace the preferred period.
const viewPreferenceKey='maal.viewPreferences.v1';
const preferencePeriods=['last-30-days','last-3-months','month','last-month','year','last-year','all','custom'];
const preferenceGroups={balances:['account','institution','type','owner'],portfolio:['account','institution','type','owner'],activity:['category','account'],'investment-activity':['category','account']};
function validPreferenceDate(value){return typeof value==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(value)&&!Number.isNaN(Date.parse(value))&&new Date(value).toISOString().slice(0,10)===value;}
function readViewPreferences(){try{const value=JSON.parse(localStorage.getItem(viewPreferenceKey));return value&&typeof value==='object'&&!Array.isArray(value)?value:{};}catch{return {};}}
let viewPreferences=readViewPreferences(),preferencesReady=false;
function saveViewPreferences(patch){viewPreferences={...viewPreferences,...patch};try{localStorage.setItem(viewPreferenceKey,JSON.stringify(viewPreferences));}catch{/* View controls also work when storage is unavailable. */}}
function restoreViewPreferences(){
 // Adopt the requested default once, then remember every later explicit choice.
 if(viewPreferences.periodDefaultVersion!==2)saveViewPreferences({period:'last-30-days',start:null,end:null,periodDefaultVersion:2});
 const p=viewPreferences;
 let period=preferencePeriods.includes(p.period)?p.period:'last-30-days';
 if(period==='custom'&&(!validPreferenceDate(p.start)||!validPreferenceDate(p.end)||p.start>p.end))period='last-30-days';
 if(period==='custom'){$('#period').value=period;$('#start').value=p.start;$('#end').value=p.end;}else setPeriod(period);
 if(['household','primary','partner'].includes(p.owner))reportScope=p.owner;
 showHiddenAccounts=p.showHidden===true;
 if(Object.hasOwn(pageLabels,p.page))page=p.page;
 for(const [id,values] of Object.entries(preferenceGroups))if(values.includes(p.groups?.[id]))exploreGroups[id]=p.groups[id];
 updateReportControls();preferencesReady=true;
}
const preferenceRender=render;
render=function(){preferenceRender();if(preferencesReady&&viewPreferences.page!==page)saveViewPreferences({page});};
document.addEventListener('change',e=>{
 const t=e.target;
 if(t.matches?.('[data-time-zone]')&&['America/New_York','UTC'].includes(t.value)){
  saveViewPreferences({timeZone:t.value});
  const panel=t.closest?.('.transaction-times'),tx=state?.transactions.find(x=>x.id===$('#transaction-form')?.dataset.id);
  if(panel&&tx)panel.outerHTML=uiTransactionTimes(tx);else render();
  return;
 }
 if(t.id==='period'&&preferencePeriods.includes(t.value)&&t.value!=='custom')saveViewPreferences({period:t.value,start:null,end:null});
 if(t.id==='owner-scope'&&['household','primary','partner'].includes(t.value))saveViewPreferences({owner:t.value});
 if(t.id==='show-hidden-accounts')saveViewPreferences({showHidden:t.checked});
 const group=t.dataset?.exploreGroup;
 if(preferenceGroups[group]?.includes(t.value))saveViewPreferences({groups:{...(viewPreferences.groups||{}),[group]:t.value}});
});
document.addEventListener('click',e=>{
 if(e.target.closest?.('#apply-period')&&$('#period').value==='custom'){
  const start=$('#start').value,end=$('#end').value;
  if(validPreferenceDate(start)&&validPreferenceDate(end)&&start<=end)saveViewPreferences({period:'custom',start,end});
 }
});
