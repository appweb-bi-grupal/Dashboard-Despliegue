(function () {
  var esLocal = ["localhost", "127.0.0.1", "app.local"].indexOf(window.location.hostname) >= 0 || window.location.port === "8000" || !!window.__PDF_CONFIG__;
  var apiProd = "__SIDPOL_API_BASE__";
  if (apiProd.indexOf("__SIDPOL_") === 0) apiProd = "";
  window.SIDPOL_CONFIG = {
    API_BASE: esLocal ? "" : apiProd
  };
  if (!window.__PDF_CONFIG__) {
    var st = document.createElement("style");
    st.id = "sidpol_antifouc";
    st.textContent =
      "body[data-vista]:not(.sidpol-listo) #contenido_vista{opacity:0!important;visibility:hidden!important;pointer-events:none!important}" +
      "body[data-vista].sidpol-listo #contenido_vista{opacity:1;visibility:visible;transition:opacity .15s ease}" +
      "body[data-vista]:not(.sidpol-shell)::after{content:'';position:fixed;inset:0;margin:auto;width:36px;height:36px;border:4px solid rgba(120,120,120,.25);border-top-color:#1E5B34;border-radius:9999px;animation:sidpolSpin .7s linear infinite;z-index:60}" +
      "@keyframes sidpolSpin{to{transform:rotate(360deg)}}";
    document.head.appendChild(st);
  }
})();