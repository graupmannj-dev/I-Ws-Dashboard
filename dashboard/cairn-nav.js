/* Shared top-nav and panel menu outside-click and Escape handling. */
(() => {
"use strict";
function groups(){
  return [...document.querySelectorAll("details.cairn-nav-group, details.panel-more-tabs")];
}
document.addEventListener("click",event=>{
  const target=event.target;
  const active=target&&target.closest?target.closest("details.cairn-nav-group, details.panel-more-tabs"):null;
  if(active&&(target.closest(".cairn-dropdown a")||target.closest(".cairn-dropdown button")||target.closest(".panel-more-menu button"))){
    active.removeAttribute("open");
    return;
  }
  for(const g of groups()){
    if(g!==active)g.removeAttribute("open");
  }
});
document.addEventListener("keydown",event=>{
  if(event.key==="Escape"){
    for(const g of groups())g.removeAttribute("open");
  }
});
})();
