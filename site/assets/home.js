// Home page glue: counts the reactions you found, opens a pretend app window, the "busy Mac" slider,
// and on phones copies this page's address so it can be opened on a Mac. Sends nothing, stores nothing.
(function () {
  "use strict";
  var TOTAL = 6;
  var dots = document.querySelectorAll(".dots i");
  var count = document.querySelector("[data-count]");
  var unlock = document.querySelector("[data-unlock]");
  var topCta = document.querySelector("[data-top-cta]");
  document.addEventListener("ro:found", function (e) {
    var n = e.detail.count, card = document.querySelector('[data-try="' + e.detail.key + '"]');
    if (card) card.classList.add("done");
    for (var i = 0; i < dots.length; i++) dots[i].classList.toggle("on", i < n);
    if (count) count.textContent = n;
    if (n >= 3) {
      if (unlock) unlock.hidden = false;
      if (topCta && topCta.dataset.after) topCta.textContent = topCta.dataset.after;
    }
  });

  var app = document.querySelector("[data-act=app]");
  if (app) app.addEventListener("click", function () {
    var r = app.getBoundingClientRect(), w = document.createElement("div");
    w.className = "popwin";
    w.style.left = Math.max(12, Math.min(window.innerWidth - 232, r.left)) + "px";
    w.style.top = Math.max(80, r.top - 160) + "px";
    document.body.appendChild(w);
    setTimeout(function () { w.remove(); }, 2700);
    if (window.RO_HOME) window.RO_HOME.appOpened();
  });
  var cpu = document.querySelector("[data-act=cpu]");
  var cpuOut = document.querySelector("[data-cpu]");
  if (cpu) cpu.addEventListener("input", function () {
    if (cpuOut) cpuOut.textContent = cpu.value + "%";
    if (window.RO_HOME) window.RO_HOME.setBusy(+cpu.value);
  });

  var copies = document.querySelectorAll("[data-copy]");
  Array.prototype.forEach.call(copies, function (copy) {
    var label = copy.querySelector("[data-label]"), idle = label.textContent;
    copy.addEventListener("click", function () {
      var url = location.origin + location.pathname;
      var done = function () { label.textContent = copy.dataset.done; setTimeout(function () { label.textContent = idle; }, 2500); };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(url).then(done, function () { window.prompt(copy.dataset.manual, url); });
      else window.prompt(copy.dataset.manual, url);
    });
  });
})();
