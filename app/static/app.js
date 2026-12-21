(function () {
  "use strict";
  // Menu mobile
  var tg = document.getElementById("menu-toggle");
  if (tg) tg.addEventListener("click", function () { document.querySelector(".side").classList.toggle("open"); });

  // Confirmation des actions sensibles
  document.querySelectorAll("form[data-confirm]").forEach(function (f) {
    f.addEventListener("submit", function (e) { if (!confirm(f.dataset.confirm)) e.preventDefault(); });
  });

  // Sélection d'alertes à acquitter
  var ackForm = document.getElementById("ack-form");
  if (ackForm) {
    ackForm.addEventListener("submit", function () {
      var ids = Array.prototype.map.call(document.querySelectorAll("input.ack:checked"), function (c) { return c.value; });
      ackForm.querySelector("input[name=ids]").value = ids.join(",");
    });
    var all = document.getElementById("ack-all");
    if (all) all.addEventListener("change", function () {
      document.querySelectorAll("input.ack").forEach(function (c) { c.checked = all.checked; });
    });
  }

  // Mises à jour en direct (Server-Sent Events)
  var live = document.getElementById("live");
  var badge = document.getElementById("alert-badge");
  if (window.EventSource && document.body.dataset.live === "1") {
    var pending = 0;
    var es = new EventSource("/api/stream");
    es.addEventListener("update", function (ev) {
      var d = JSON.parse(ev.data);
      pending += d.new_articles;
      if (live && pending > 0) {
        live.style.display = "block";
        live.textContent = pending + " nouvelle(s) publication(s) — cliquer pour afficher";
      }
      if (badge && d.alerts && d.alerts.length) {
        badge.textContent = String((parseInt(badge.textContent, 10) || 0) + d.alerts.length);
        badge.style.display = "inline-block";
      }
      if (document.body.dataset.autorefresh === "1") { setTimeout(function () { location.reload(); }, 1500); }
    });
    if (live) live.addEventListener("click", function () { location.reload(); });
  }

  // Graphiques du tableau de bord
  if (window.Chart && document.getElementById("chart-volume")) {
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.color = "#5b6470";
    fetch("/api/timeseries?days=30", { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (ts) {
      var labels = ts.labels.map(function (d) { return d.slice(8, 10) + "/" + d.slice(5, 7); });
      new Chart(document.getElementById("chart-volume"), {
        type: "bar",
        data: { labels: labels, datasets: ts.themes.map(function (t) {
          return { label: t.code + " · " + t.label, data: t.data, backgroundColor: t.color, borderWidth: 0, stack: "s" };
        }).concat([{ type: "line", label: "Criticité élevée ou critique", data: ts.high, borderColor: "#111827", backgroundColor: "#111827",
                     borderWidth: 1.5, pointRadius: 0, tension: .25 }]) },
        options: { maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
          scales: { x: { stacked: true, grid: { display: false } }, y: { stacked: true, beginAtZero: true, ticks: { precision: 0 } } },
          plugins: { legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 11 } } } } }
      });
      var sums = ts.themes.map(function (t) { return t.data.reduce(function (a, b) { return a + b; }, 0); });
      new Chart(document.getElementById("chart-themes"), {
        type: "doughnut",
        data: { labels: ts.themes.map(function (t) { return t.label; }), datasets: [{ data: sums, backgroundColor: ts.themes.map(function (t) { return t.color; }), borderWidth: 2, borderColor: "#fff" }] },
        options: { maintainAspectRatio: false, cutout: "62%", plugins: { legend: { position: "right", labels: { boxWidth: 10, font: { size: 11 } } } } }
      });
    });
  }
})();
