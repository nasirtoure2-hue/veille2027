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
    Chart.defaults.color = "#94a3b8";
    Chart.defaults.borderColor = "rgba(148,163,184,.12)";
    Chart.defaults.animation.duration = 1100;
    Chart.defaults.animation.easing = "easeOutQuart";
    fetch(document.body.dataset.ts || "/api/timeseries?days=30", { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (ts) {
      var labels = ts.labels.map(function (d) { return d.slice(8, 10) + "/" + d.slice(5, 7); });
      new Chart(document.getElementById("chart-volume"), {
        type: "bar",
        data: { labels: labels, datasets: ts.themes.map(function (t) {
          return { label: t.code + " · " + t.label, data: t.data, backgroundColor: t.color, borderWidth: 0, borderRadius: 3, stack: "s" };
        }).concat([{ type: "line", label: "Criticité élevée ou critique", data: ts.high, borderColor: "#22d3ee", backgroundColor: "#22d3ee",
                     borderWidth: 1.5, pointRadius: 0, tension: .25 }]) },
        options: { maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
          animation: { delay: function (c) { return c.type === "data" ? c.dataIndex * 18 + c.datasetIndex * 40 : 0; } },
          scales: { x: { stacked: true, grid: { display: false } }, y: { stacked: true, beginAtZero: true, ticks: { precision: 0 } } },
          plugins: { legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 11 } } } } }
      });
      var sums = ts.themes.map(function (t) { return t.data.reduce(function (a, b) { return a + b; }, 0); });
      new Chart(document.getElementById("chart-themes"), {
        type: "doughnut",
        data: { labels: ts.themes.map(function (t) { return t.label; }), datasets: [{ data: sums, backgroundColor: ts.themes.map(function (t) { return t.color; }), borderWidth: 2, borderColor: "#0b1120", hoverOffset: 8 }] },
        options: { maintainAspectRatio: false, cutout: "68%", animation: { animateRotate: true, duration: 1400 }, plugins: { legend: { position: "right", labels: { boxWidth: 10, font: { size: 11 } } } } }
      });
    });
  }
  // ---- Mode site statique (publication publique) ----
  var built = document.body.dataset.built;
  if (built) {
    var age = Math.round((Date.now() - new Date(built).getTime()) / 60000);
    var ago = document.getElementById("built-ago");
    if (ago) ago.textContent = age < 60 ? "il y a " + Math.max(0, age) + " min" : "il y a " + Math.round(age / 60) + " h";
    var pill = document.getElementById("livepill"), ptxt = document.getElementById("livetxt");
    if (pill && ptxt) {
      if (age > 20) { pill.classList.add("stale"); ptxt.textContent = "Mise à jour il y a " + (age < 120 ? age + " min" : Math.round(age / 60) + " h"); }
      else ptxt.textContent = "En direct · maj il y a " + Math.max(0, age) + " min";
    }
    var stale = document.getElementById("stale");
    if (stale && age > 90) {
      stale.style.display = "block";
      stale.textContent = "Dernière mise à jour il y a " + (age < 120 ? age + " min" : Math.round(age / 60) + " h") +
        " : la collecte automatique est peut-être interrompue. Les informations ci-dessous peuvent être dépassées.";
    }
  }

  // « il y a 12 min » sur chaque publication, recalculé chaque minute
  var agoEls = document.querySelectorAll(".ago[data-t]");
  var tickAgo = function () {
    agoEls.forEach(function (el) {
      var t = new Date(el.dataset.t); if (isNaN(t)) return;
      var m = Math.max(0, Math.round((Date.now() - t.getTime()) / 60000));
      el.textContent = "(" + (m < 1 ? "à l'instant" : m < 60 ? "il y a " + m + " min" : m < 1440 ? "il y a " + Math.floor(m / 60) + " h " + (m % 60 ? (m % 60) + " min" : "") : "il y a " + Math.floor(m / 1440) + " j") + ")";
    });
  };
  if (agoEls.length) { tickAgo(); setInterval(tickAgo, 60000); }

  var sf = document.getElementById("sfilter");
  if (sf) {
    var norm = function (t) { return (t || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, ""); };
    var items = Array.prototype.slice.call(document.querySelectorAll("#items .item"));
    items.forEach(function (el, i) { el._t = norm(el.textContent + " " + el.dataset.actors); el._i = i; });
    var box = document.getElementById("items"), none = document.getElementById("none"), count = document.getElementById("count");
    var val = function (n) { var e = sf.elements[n]; return !e ? "" : (e.type === "checkbox" ? (e.checked ? "1" : "") : e.value.trim()); };
    var apply = function () {
      var q = norm(val("q")), terms = [], neg = [];
      (q.match(/"[^"]+"|\S+/g) || []).forEach(function (w) {
        if (w === "or" || w === "ou") return;
        var minus = w.charAt(0) === "-"; w = w.replace(/^-/, "").replace(/"/g, "");
        if (w) (minus ? neg : terms).push(w);
      });
      var f = { theme: val("theme"), risk: val("risk"), crit: val("crit"), source: val("source"), category: val("category"),
                doc: val("doc_type"), weak: val("weak"), kw: norm(val("kw")), actor: norm(val("actor")),
                pf: val("pub_from"), pt: val("pub_to"), cf: val("col_from"), ct: val("col_to") };
      var n = 0;
      items.forEach(function (el) {
        var d = el.dataset, ok =
          terms.every(function (t) { return el._t.indexOf(t) >= 0; }) && !neg.some(function (t) { return el._t.indexOf(t) >= 0; }) &&
          (!f.theme || (" " + d.themes + " ").indexOf(" " + f.theme + " ") >= 0) &&
          (!f.risk || (" " + d.risks + " ").indexOf(" " + f.risk + " ") >= 0) &&
          (!f.crit || +d.crit >= +f.crit) && (!f.source || d.src === f.source) && (!f.category || d.cat === f.category) &&
          (!f.doc || d.doc === f.doc) && (!f.weak || d.weak === "1") &&
          (!f.kw || norm(d.kw).indexOf(f.kw) >= 0) && (!f.actor || norm(d.actors).indexOf(f.actor) >= 0) &&
          (!f.pf || (d.pub && d.pub >= f.pf)) && (!f.pt || (d.pub && d.pub <= f.pt)) &&
          (!f.cf || d.col >= f.cf) && (!f.ct || d.col <= f.ct);
        el.style.display = ok ? "" : "none";
        if (ok) n++;
      });
      var sort = val("sort"), key = { criticite: "crit", pertinence: "rel" }[sort];
      var ordered = items.slice().sort(function (a, b) {
        if (key) return (+b.dataset[key] - +a.dataset[key]) || (a._i - b._i);
        if (sort === "date_col") return (b.dataset.cts || "").localeCompare(a.dataset.cts || "") || (a._i - b._i);
        return a._i - b._i;  // ordre du serveur : date de publication, plus récentes en haut
      });
      ordered.forEach(function (el) { box.insertBefore(el, none || null); });
      if (count) count.textContent = n;
      if (none) none.style.display = n ? "none" : "block";
    };
    // Préremplissage depuis l'adresse (liens « mot-clé », « risque », « source »… des autres pages)
    var qp = new URLSearchParams(location.search);
    qp.forEach(function (v, k) {
      var e = sf.elements[k];
      if (e) { if (e.type === "checkbox") e.checked = v === "1"; else e.value = v; }
    });
    sf.addEventListener("submit", function (e) {
      e.preventDefault(); apply();
      var u = new URLSearchParams();
      Array.prototype.forEach.call(sf.elements, function (el) { if (el.name && val(el.name)) u.set(el.name, val(el.name)); });
      history.replaceState(null, "", location.pathname + (u.toString() ? "?" + u : ""));
    });
    sf.addEventListener("change", function () { apply(); });
    apply();
  }

  // ---- Motion design ----
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Horloge (heure de Paris)
  var clock = document.getElementById("clock");
  if (clock) {
    var fmt = new Intl.DateTimeFormat("fr-FR", { timeZone: "Europe/Paris", hour: "2-digit", minute: "2-digit", second: "2-digit" });
    var tick = function () { clock.firstChild.nodeValue = fmt.format(new Date()); };
    tick(); setInterval(tick, 1000);
  }

  // Compteurs animés
  var countUp = function (el) {
    var target = parseInt(el.dataset.count, 10); if (isNaN(target)) return;
    var small = el.querySelector("small"), node = el.firstChild;
    if (reduce || target === 0) return;
    var t0 = null, dur = 1100 + Math.min(target, 400);
    var step = function (ts) {
      if (!t0) t0 = ts;
      var k = Math.min(1, (ts - t0) / dur), e = 1 - Math.pow(1 - k, 4);
      node.nodeValue = Math.round(target * e).toLocaleString("fr-FR");
      if (k < 1) requestAnimationFrame(step);
    };
    node.nodeValue = "0"; requestAnimationFrame(step);
  };

  // Apparition au défilement (avec décalage) + barres de la carte des risques
  var reveal = function (el) {
    el.classList.add("in");
    el.querySelectorAll("[data-count]").forEach(countUp);
    if (el.matches("[data-count]")) countUp(el);
    el.querySelectorAll(".bar i[data-w]").forEach(function (b) { b.style.width = Math.max(2, +b.dataset.w) + "%"; });
  };
  var rvs = document.querySelectorAll(".rv");
  if (reduce || !("IntersectionObserver" in window)) {
    rvs.forEach(function (el) { el.classList.add("in"); el.querySelectorAll(".bar i[data-w]").forEach(function (b) { b.style.width = Math.max(2, +b.dataset.w) + "%"; }); });
  } else {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { if (en.isIntersecting) { reveal(en.target); io.unobserve(en.target); } });
    }, { rootMargin: "0px 0px -6% 0px", threshold: 0.06 });
    var idx = 0;
    rvs.forEach(function (el) {
      if (el.classList.contains("item")) { el.style.setProperty("--i", Math.min(idx++ % 8, 7)); }
      io.observe(el);
    });
  }

  // Bandeau défilant : vitesse constante quelle que soit la longueur
  var track = document.querySelector(".ticker .track");
  if (track && !reduce) {
    var w = track.scrollWidth / 2;
    track.style.setProperty("--dur", Math.max(30, Math.round(w / 55)) + "s");
  }

  // Effet de lumière qui suit le curseur sur les cartes
  if (!reduce && window.matchMedia("(pointer:fine)").matches) {
    document.addEventListener("pointermove", function (e) {
      var c = e.target.closest && e.target.closest(".card,.item,.fam");
      if (!c) return;
      var r = c.getBoundingClientRect();
      c.style.setProperty("--mx", (e.clientX - r.left) + "px");
      c.style.setProperty("--my", (e.clientY - r.top) + "px");
    }, { passive: true });
  }
})();
