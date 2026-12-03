/* Keeps the Activity page up to date while a call is happening in another tab: every few seconds it asks the
   server for the same page and swaps in the new #live block. The server escapes every word it prints, so the
   swapped-in HTML is safe. A "Pause" button stops it (handy while reading). No library, no key. */
(function () {
  "use strict";
  var box = document.getElementById("live");
  var toggle = document.getElementById("live-toggle");
  var text = document.getElementById("live-text");
  var dot = document.getElementById("live-dot");
  if (!box || !toggle) return;
  var seconds = parseInt(box.getAttribute("data-refresh-seconds"), 10) || 5;
  var running = true;
  var timer = null;

  function setState(on) {
    running = on;
    toggle.textContent = on ? "Pause" : "Resume";
    text.textContent = on ? "Live: this page refreshes by itself every " + seconds + " seconds."
                          : "Paused: press Resume to update again.";
    dot.classList.toggle("off", !on);
  }

  function tick() {
    if (!running) return;
    fetch(window.location.href, { headers: { "X-Requested-With": "live" } })
      .then(function (response) {
        if (response.redirected && response.url.indexOf("/login") !== -1) { window.location.href = response.url; }  // login ended
        return response.ok ? response.text() : Promise.reject(new Error("HTTP " + response.status));
      })
      .then(function (html) {
        var fresh = new DOMParser().parseFromString(html, "text/html").getElementById("live");
        if (fresh && running) box.innerHTML = fresh.innerHTML;
        dot.classList.remove("error");
      })
      .catch(function () { dot.classList.add("error"); });
  }

  toggle.addEventListener("click", function () { setState(!running); });
  timer = window.setInterval(tick, seconds * 1000);
  window.addEventListener("beforeunload", function () { window.clearInterval(timer); });
  setState(true);
})();
