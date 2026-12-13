// Progressive enhancement only. Every card is in the HTML already; this filters
// what is there and never fetches or renders external content.
(function () {
  "use strict";
  var results = document.getElementById("results");
  if (!results) return;
  var cards = Array.prototype.slice.call(results.querySelectorAll(".card"));
  var counter = document.getElementById("visible");
  var query = document.getElementById("q");
  var status = document.getElementById("status");
  var sort = document.getElementById("sort");

  function apply() {
    var needle = (query && query.value ? query.value : "").trim().toLowerCase();
    var wanted = status && status.value ? status.value : "";
    var shown = 0;
    cards.forEach(function (card) {
      var ok =
        (!wanted || card.getAttribute("data-status") === wanted) &&
        (!needle || (card.getAttribute("data-text") || "").indexOf(needle) !== -1);
      card.hidden = !ok;
      if (ok) shown += 1;
    });
    if (counter) counter.textContent = String(shown);
    if (sort && sort.value !== "deadline") {
      var key = sort.value === "title" ? "data-text" : "data-source";
      var ordered = cards
        .slice()
        .sort(function (a, b) {
          return (a.getAttribute(key) || "").localeCompare(b.getAttribute(key) || "");
        });
      ordered.forEach(function (card) {
        results.appendChild(card);
      });
    }
  }

  [query, status, sort].forEach(function (control) {
    if (control) control.addEventListener("input", apply);
  });
})();
