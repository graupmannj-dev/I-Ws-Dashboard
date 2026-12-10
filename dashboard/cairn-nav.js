/* Shared top-nav and panel menu outside-click and Escape handling. */
(() => {
"use strict";
function loadOptionalAsset(tag, attr, val) {
  if (document.querySelector(`${tag}[${attr}="${val}"]`)) return;
  const el = document.createElement(tag);
  if (tag === "link") {
    el.rel = "stylesheet";
    el.href = val;
  } else {
    el.defer = true;
    el.src = val;
  }
  document.head.appendChild(el);
}
loadOptionalAsset("link", "href", "dashboard/cairn_profile.css");
loadOptionalAsset("script", "src", "dashboard/cairn_telemetry.js");
loadOptionalAsset("script", "src", "dashboard/cairn_profile.js");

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
