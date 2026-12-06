// Light/dark theme. Loaded in <head> (not deferred) so the page never flashes
// the wrong colors. Follows the browser setting until the visitor uses the
// switch; their choice is then remembered in localStorage.
(function () {
  var KEY = "theme";
  var media = window.matchMedia("(prefers-color-scheme: dark)");
  var root = document.documentElement;

  function saved() {
    try { return localStorage.getItem(KEY); } catch (e) { return null; }
  }

  function apply(theme) {
    root.setAttribute("data-theme", theme);
    var btn = document.querySelector("[data-theme-toggle]");
    if (btn) {
      btn.setAttribute("aria-label", theme === "dark" ? "Switch to light mode" : "Switch to dark mode");
    }
    window.dispatchEvent(new CustomEvent("themechange", { detail: { dark: theme === "dark" } }));
  }

  window.isDarkTheme = function () {
    return root.getAttribute("data-theme") === "dark";
  };

  root.setAttribute("data-theme", saved() || (media.matches ? "dark" : "light"));

  // browser setting changed: follow it unless the visitor picked a theme
  media.addEventListener("change", function (e) {
    if (!saved()) apply(e.matches ? "dark" : "light");
  });

  document.addEventListener("click", function (e) {
    if (!e.target.closest("[data-theme-toggle]")) return;
    var next = window.isDarkTheme() ? "light" : "dark";
    try { localStorage.setItem(KEY, next); } catch (err) {}
    apply(next);
  });

  document.addEventListener("DOMContentLoaded", function () {
    apply(root.getAttribute("data-theme"));
  });
})();
