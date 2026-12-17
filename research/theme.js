/* Light/dark theme toggle for the research pages.
   Shares the "theme" localStorage key with the Docusaurus docs site on the
   same origin, so a choice made on either carries across. With no stored
   choice the page follows prefers-color-scheme. */
(function () {
  var KEY = 'theme';
  var root = document.documentElement;
  var media = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;

  function stored() {
    try { var v = localStorage.getItem(KEY); return v === 'light' || v === 'dark' ? v : null; } catch (e) { return null; }
  }
  function system() { return media && media.matches ? 'dark' : 'light'; }
  function current() { return root.getAttribute('data-theme') === 'dark' ? 'dark' : 'light'; }

  function render() {
    var dark = current() === 'dark';
    var buttons = document.querySelectorAll('.theme-toggle');
    for (var i = 0; i < buttons.length; i++) {
      var label = dark ? 'Switch to light mode' : 'Switch to dark mode';
      buttons[i].setAttribute('aria-label', label + ' (currently ' + (dark ? 'dark' : 'light') + ' mode)');
      buttons[i].setAttribute('title', label);
    }
  }
  function apply(theme) { root.setAttribute('data-theme', theme); render(); }

  document.addEventListener('click', function (event) {
    var button = event.target.closest && event.target.closest('.theme-toggle');
    if (!button) return;
    var next = current() === 'dark' ? 'light' : 'dark';
    try { localStorage.setItem(KEY, next); } catch (e) {}
    apply(next);
  });
  if (media) {
    var follow = function () { if (!stored()) apply(system()); };
    if (media.addEventListener) media.addEventListener('change', follow); else if (media.addListener) media.addListener(follow);
  }
  window.addEventListener('storage', function (event) { if (event.key === KEY) apply(stored() || system()); });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', render); else render();
})();
