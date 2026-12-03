(function () {
  "use strict";

  var pushPanel = document.getElementById("push-controls");
  if (!pushPanel) {
    return;
  }

  var enableBtn = document.getElementById("push-enable-btn");
  var disableBtn = document.getElementById("push-disable-btn");
  var statusEl = document.getElementById("push-device-status");
  var vapidPublicKey = pushPanel.getAttribute("data-vapid-key") || "";
  var subscribeUrl = pushPanel.getAttribute("data-subscribe-url") || "";
  var unsubscribeUrl = pushPanel.getAttribute("data-unsubscribe-url") || "";

  function getCookie(name) {
    var parts = document.cookie ? document.cookie.split("; ") : [];
    for (var i = 0; i < parts.length; i++) {
      var idx = parts[i].indexOf("=");
      if (parts[i].slice(0, idx) === name) {
        return decodeURIComponent(parts[i].slice(idx + 1));
      }
    }
    return "";
  }

  function urlBase64ToUint8Array(base64String) {
    var padding = "=".repeat((4 - (base64String.length % 4)) % 4);
    var base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
    var rawData = window.atob(base64);
    var outputArray = new Uint8Array(rawData.length);
    for (var i = 0; i < rawData.length; ++i) {
      outputArray[i] = rawData.charCodeAt(i);
    }
    return outputArray;
  }

  function setStatus(text) {
    if (statusEl) {
      statusEl.textContent = text;
    }
  }

  async function refreshState() {
    if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) {
      setStatus("Web Push is not supported in this browser.");
      if (enableBtn) enableBtn.disabled = true;
      if (disableBtn) disableBtn.disabled = true;
      return;
    }
    if (!vapidPublicKey) {
      setStatus("Server VAPID keys are not configured.");
      if (enableBtn) enableBtn.disabled = true;
      if (disableBtn) disableBtn.disabled = true;
      return;
    }

    try {
      var reg = await navigator.serviceWorker.ready;
      var sub = await reg.pushManager.getSubscription();
      if (sub) {
        setStatus("Notifications are enabled on this browser.");
        if (enableBtn) enableBtn.hidden = true;
        if (disableBtn) disableBtn.hidden = false;
      } else if (Notification.permission === "denied") {
        setStatus("Browser notification permission is blocked. You can change it in site settings.");
        if (enableBtn) enableBtn.hidden = false;
        if (disableBtn) disableBtn.hidden = true;
      } else {
        setStatus("Notifications are not enabled on this browser.");
        if (enableBtn) enableBtn.hidden = false;
        if (disableBtn) disableBtn.hidden = true;
      }
    } catch (err) {
      setStatus("Unable to inspect push subscription state.");
    }
  }

  if (enableBtn) {
    enableBtn.addEventListener("click", async function () {
      if (!vapidPublicKey) return;
      var permission = await Notification.requestPermission();
      if (permission !== "granted") {
        setStatus("Notification permission was not granted.");
        return;
      }
      try {
        var reg = await navigator.serviceWorker.ready;
        var sub = await reg.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: urlBase64ToUint8Array(vapidPublicKey),
        });
        var json = sub.toJSON();
        var resp = await fetch(subscribeUrl, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": getCookie("csrftoken"),
          },
          body: JSON.stringify({
            endpoint: json.endpoint,
            keys: json.keys,
            device_label: navigator.platform || "Browser",
          }),
        });
        if (!resp.ok) {
          var errData = await resp.json().catch(function () {
            return {};
          });
          setStatus(errData.error || "Could not register push subscription.");
          return;
        }
        await refreshState();
      } catch (err) {
        setStatus("Push registration failed on this browser.");
      }
    });
  }

  if (disableBtn) {
    disableBtn.addEventListener("click", async function () {
      try {
        var reg = await navigator.serviceWorker.ready;
        var sub = await reg.pushManager.getSubscription();
        if (sub) {
          var endpoint = sub.endpoint;
          await sub.unsubscribe();
          await fetch(unsubscribeUrl, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-CSRFToken": getCookie("csrftoken"),
            },
            body: JSON.stringify({ endpoint: endpoint }),
          });
        }
        await refreshState();
      } catch (err) {
        setStatus("Could not unsubscribe this device.");
      }
    });
  }

  refreshState();
})();
