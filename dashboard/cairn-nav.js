/* Shared top-nav dropdown outside-click and Escape handling. */
(() => {
"use strict";
function groups(){
  return [...document.querySelectorAll("details.cairn-nav-group")];
}
document.addEventListener("click",event=>{
  const target=event.target;
  const active=target&&target.closest?target.closest("details.cairn-nav-group"):null;
  if(active&&target.closest(".cairn-dropdown a")){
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
