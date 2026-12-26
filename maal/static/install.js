'use strict';
// Installation only. No service-worker cache, offline ledger, or extra permissions.
let maalInstallPrompt=null,maalInstallAccepted=false;
function maalStandalone(){return maalInstallAccepted||window.matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;}
function maalInstallButtons(){
 for(const b of document.querySelectorAll('[data-install-maal]')){
  b.hidden=maalStandalone();b.disabled=false;
 }
}
function maalInstallHelp(){
 modal('Install Maal',`<div class="install-help"><p>Keep Maal on your home screen and open it in its own app window.</p><h3>Android · Chrome</h3><p>Open Chrome’s ⋮ menu → <strong>Install and create shortcut → Install</strong>. Some versions call this <strong>Add to Home screen → Install</strong>.</p><h3>iPhone · Safari</h3><p>Tap <strong>Share → Add to Home Screen</strong>, enable <strong>Open as Web App</strong> if shown, then tap <strong>Add</strong>.</p><p class="help">Use your phone’s regular browser, not a private tab or an in-app browser. For another device, use your own authenticated HTTPS server.</p><button class="primary" data-action="close">Got it</button></div>`);
}
window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();maalInstallPrompt=e;maalInstallButtons();});
window.addEventListener('appinstalled',()=>{maalInstallPrompt=null;maalInstallAccepted=true;maalInstallButtons();});
window.matchMedia('(display-mode: standalone)').addEventListener('change',maalInstallButtons);
document.addEventListener('DOMContentLoaded',maalInstallButtons);
document.addEventListener('click',async e=>{
 const button=e.target.closest('[data-install-maal]');if(!button)return;
 if(maalStandalone()){maalInstallButtons();return;}
 if(!maalInstallPrompt){maalInstallHelp();return;}
 const prompt=maalInstallPrompt;maalInstallPrompt=null;button.disabled=true;
 try{
  await prompt.prompt();
  const choice=await prompt.userChoice;
  // Only appinstalled confirms completion; accepting a prompt can still fail.
  if(choice.outcome==='dismissed')announce('Installation dismissed. You can try again from your browser menu.');
 }catch{maalInstallHelp();}
 finally{maalInstallButtons();}
});
