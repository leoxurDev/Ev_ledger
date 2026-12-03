(function () {
  "use strict";

  function resolveTheme(choice) {
    if (choice === "light" || choice === "dark") {
      return choice;
    }
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light";
  }

  function applyThemeAndMode(themeChoice, modeChoice) {
    var root = document.documentElement;
    root.setAttribute("data-theme-choice", themeChoice || "system");
    root.setAttribute("data-theme", resolveTheme(themeChoice));
    root.setAttribute("data-mode", modeChoice === "dashboard" ? "dashboard" : "auto");
  }

  // Persist preference changes from Settings form into localStorage before reload
  var prefForm = document.getElementById("preferences-form");
  if (prefForm) {
    var themeSelect = prefForm.querySelector("#id_theme");
    var modeSelect = prefForm.querySelector("#id_display_mode");

    function syncFromControls() {
      var t = themeSelect ? themeSelect.value : "system";
      var m = modeSelect ? modeSelect.value : "auto";
      try {
        localStorage.setItem("evlog-theme", t);
        localStorage.setItem("evlog-mode", m);
      } catch (e) {
        // Ignore storage restrictions
      }
      applyThemeAndMode(t, m);
    }

    if (themeSelect) {
      themeSelect.addEventListener("change", syncFromControls);
    }
    if (modeSelect) {
      modeSelect.addEventListener("change", syncFromControls);
    }
    prefForm.addEventListener("submit", syncFromControls);
  }

  // Listen to OS theme changes when user choice is system
  if (window.matchMedia) {
    var mq = window.matchMedia("(prefers-color-scheme: dark)");
    var handleSystemChange = function () {
      var choice = document.documentElement.getAttribute("data-theme-choice") || "system";
      if (choice === "system") {
        document.documentElement.setAttribute("data-theme", mq.matches ? "dark" : "light");
      }
    };
    if (mq.addEventListener) {
      mq.addEventListener("change", handleSystemChange);
    }
  }

  // Toggle charging session entry fields cleanly by selected mode
  var sessionForm = document.getElementById("session-form");
  if (sessionForm) {
    var modeRadios = sessionForm.querySelectorAll('input[name="input_mode"]');
    var endGroup = document.getElementById("group-end-percent");
    var kwhGroup = document.getElementById("group-kwh-added");
    var startHint = document.getElementById("start-percent-hint");

    function updateSessionModeUI() {
      var checked = sessionForm.querySelector('input[name="input_mode"]:checked');
      var mode = checked ? checked.value : "percent";
      if (mode === "kwh") {
        if (endGroup) endGroup.classList.add("is-hidden");
        if (kwhGroup) kwhGroup.classList.remove("is-hidden");
        if (startHint) {
          startHint.textContent =
            "Optional in kWh mode. Leave blank to infer from this car's latest earlier session.";
        }
      } else {
        if (endGroup) endGroup.classList.remove("is-hidden");
        if (kwhGroup) kwhGroup.classList.add("is-hidden");
        if (startHint) {
          startHint.textContent = "Required in percent mode (0.0 to 99.9%).";
        }
      }
    }

    modeRadios.forEach(function (radio) {
      radio.addEventListener("change", updateSessionModeUI);
    });
    updateSessionModeUI();
  }

  // Register root-scoped PWA service worker
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(function () {
        // Ignore registration errors in restricted contexts
      });
    });
  }
})();
