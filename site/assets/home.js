// Home only. Sends nothing anywhere and stores nothing. Words come from data-* attributes so EN and KO share this file.
(function () {
  "use strict";
  // Same threshold as the app: typing counts until 2.5 s after the last key (ro/pet_mac.swift IdleTracker.typingBelow).
  var TYPING_MS = 2500;
  var EYES_OPEN = [[57, 11.08, 12.67, 25.33, 6.33], [82.33, 14.25, 11.08, 20.58, 5.54]];
  var EYES_THINK = [[52.25, 20.58, 22.17, 7.92, 3.96], [79.17, 21.38, 17.42, 7.13, 3.56]];

  var demo = document.querySelector("[data-try]");
  if (demo) {
    var pace = demo.querySelector(".pace");
    var eyes = demo.querySelectorAll(".pace .ro-e");
    var field = demo.querySelector(".field");
    var status = demo.querySelector(".status");
    var hold = demo.querySelector(".hold");
    var flag = document.querySelector("[data-flag]");
    var typing = false, held = false, timer = 0;

    var setEyes = function (set) {
      for (var i = 0; i < eyes.length; i++) {
        var e = set[i];
        eyes[i].setAttribute("x", e[0]); eyes[i].setAttribute("y", e[1]);
        eyes[i].setAttribute("width", e[2]); eyes[i].setAttribute("height", e[3]); eyes[i].setAttribute("rx", e[4]);
      }
    };
    var render = function () {
      pace.classList.toggle("stop", typing || held);
      pace.classList.toggle("held", held);
      setEyes(typing ? EYES_THINK : EYES_OPEN);
      status.textContent = held ? demo.dataset.held : (typing ? demo.dataset.typing : demo.dataset.idle);
      if (flag) {
        flag.textContent = typing ? flag.dataset.yes : flag.dataset.no;
        flag.className = typing ? "yes" : "off";
      }
    };
    field.addEventListener("keydown", function () {
      clearTimeout(timer);
      if (!typing) { typing = true; render(); }
      timer = setTimeout(function () { typing = false; render(); }, TYPING_MS);
    });
    var grab = function (e) { e.preventDefault(); held = true; render(); };
    var drop = function () { if (held) { held = false; render(); } };
    hold.addEventListener("pointerdown", grab);
    hold.addEventListener("pointerup", drop);
    hold.addEventListener("pointerleave", drop);
    hold.addEventListener("pointercancel", drop);
    render();
  }

  // Phones: copy this page's address so it can be opened on a Mac. Only the address, never anything else.
  var copy = document.querySelector("[data-copy]");
  if (copy) {
    var label = copy.querySelector("[data-label]");
    var idle = label.textContent;
    copy.addEventListener("click", function () {
      var url = location.origin + location.pathname;
      var done = function () {
        label.textContent = copy.dataset.done;
        setTimeout(function () { label.textContent = idle; }, 2500);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(done, function () { window.prompt(copy.dataset.manual, url); });
      } else {
        window.prompt(copy.dataset.manual, url);
      }
    });
  }
})();
