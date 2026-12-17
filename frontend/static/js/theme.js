/* Loaded in <head> BEFORE the page paints, so there is no light/dark flash. */
(function () {
  var t = null;
  try { t = localStorage.getItem('si-theme'); } catch (e) { /* storage blocked */ }
  if (!t) t = (window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light';
  document.documentElement.setAttribute('data-bs-theme', t);
})();
