(function () {
  "use strict";

  var LIB = JSON.parse(document.getElementById("library-data").textContent);
  var BOOKS = LIB.books;
  var KINDLE_KEY = "calibre-html.kindle-email";
  var KINDLE_OK = ["EPUB", "PDF", "DOCX", "DOC", "RTF", "TXT", "HTML", "HTM"];
  var KINDLE_MAX = 50 * 1024 * 1024; // limite d'Amazon par e-mail
  var server = { smtp: false };      // rempli par serve.py s'il est utilisé

  var $ = function (sel) { return document.querySelector(sel); };
  var esc = function (s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  };
  var norm = function (s) {
    return String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  };
  var size = function (n) {
    if (n > 1048576) return (n / 1048576).toFixed(1).replace(".", ",") + " Mo";
    return Math.max(1, Math.round(n / 1024)) + " Ko";
  };
  var seriesLabel = function (b) {
    if (!b.series) return "";
    var i = b.series_index;
    return b.series + (i != null ? " #" + (i % 1 ? i : Math.round(i)) : "");
  };

  BOOKS.forEach(function (b) {
    b._search = norm([b.title, b.authors.join(" "), b.series, b.tags.join(" "),
      b.publisher].join(" "));
  });

  // ---------- filtres ----------
  function fillSelect(sel, values) {
    var counts = {};
    values.forEach(function (v) { counts[v] = (counts[v] || 0) + 1; });
    Object.keys(counts).sort(function (a, b) { return a.localeCompare(b, "fr"); })
      .forEach(function (v) {
        var o = document.createElement("option");
        o.value = v; o.textContent = v + " (" + counts[v] + ")";
        sel.appendChild(o);
      });
  }
  fillSelect($("#f-author"), [].concat.apply([], BOOKS.map(function (b) { return b.authors; })));
  fillSelect($("#f-series"), BOOKS.filter(function (b) { return b.series; }).map(function (b) { return b.series; }));
  fillSelect($("#f-tag"), [].concat.apply([], BOOKS.map(function (b) { return b.tags; })));

  var sorters = {
    title: function (a, b) { return a.sort.localeCompare(b.sort, "fr"); },
    author: function (a, b) { return a.author_sort.localeCompare(b.author_sort, "fr") || sorters.series(a, b); },
    series: function (a, b) {
      if (!a.series !== !b.series) return a.series ? -1 : 1;
      return (a.series || "").localeCompare(b.series || "", "fr") ||
        (a.series_index || 0) - (b.series_index || 0) || sorters.title(a, b);
    },
    added: function (a, b) { return b.added.localeCompare(a.added); },
    year: function (a, b) { return (b.year || "0").localeCompare(a.year || "0"); }
  };

  function coverHtml(b, cls) {
    if (b.cover) return '<img class="cover ' + (cls || "") + '" loading="lazy" src="' + esc(b.cover) + '" alt="">';
    return '<div class="cover placeholder ' + (cls || "") + '">' + esc(b.title) + "</div>";
  }

  function render() {
    var q = norm($("#q").value).split(/\s+/).filter(Boolean);
    var fa = $("#f-author").value, fs = $("#f-series").value, ft = $("#f-tag").value;
    var list = BOOKS.filter(function (b) {
      if (fa && b.authors.indexOf(fa) < 0) return false;
      if (fs && b.series !== fs) return false;
      if (ft && b.tags.indexOf(ft) < 0) return false;
      return q.every(function (w) { return b._search.indexOf(w) >= 0; });
    }).sort(sorters[$("#sort").value]);

    $("#count").textContent = list.length + " livre" + (list.length > 1 ? "s" : "") +
      (list.length !== BOOKS.length ? " sur " + BOOKS.length : "");
    $("#grid").innerHTML = list.map(function (b) {
      return '<button class="card" data-id="' + b.id + '">' + coverHtml(b) +
        '<div class="meta"><div class="t">' + esc(b.title) + "</div>" +
        '<div class="a">' + esc(b.authors.join(", ")) + "</div>" +
        (b.series ? '<div class="s">' + esc(seriesLabel(b)) + "</div>" : "") +
        "</div></button>";
    }).join("");
  }

  ["#q", "#f-author", "#f-series", "#f-tag", "#sort"].forEach(function (s) {
    $(s).addEventListener(s === "#q" ? "input" : "change", render);
  });

  $("#grid").addEventListener("click", function (e) {
    var card = e.target.closest(".card");
    if (card) openBook(+card.dataset.id);
  });

  // ---------- fiche détaillée ----------
  function byId(id) { return BOOKS.filter(function (b) { return b.id === id; })[0]; }

  function openBook(id) {
    var b = byId(id);
    if (!b) return;
    var dl = [];
    if (b.authors.length) dl.push(["Auteur" + (b.authors.length > 1 ? "s" : ""),
      b.authors.map(function (a) { return '<button class="chip" data-f="author" data-v="' + esc(a) + '">' + esc(a) + "</button>"; }).join("")]);
    if (b.series) dl.push(["Série", '<button class="chip" data-f="series" data-v="' + esc(b.series) + '">' + esc(seriesLabel(b)) + "</button>"]);
    if (b.tags.length) dl.push(["Tags", b.tags.map(function (t) {
      return '<button class="chip" data-f="tag" data-v="' + esc(t) + '">' + esc(t) + "</button>"; }).join("")]);
    if (b.publisher) dl.push(["Éditeur", esc(b.publisher)]);
    if (b.year) dl.push(["Parution", esc(b.year)]);
    if (b.languages.length) dl.push(["Langue", esc(b.languages.join(", "))]);
    if (b.rating) dl.push(["Note", "★★★★★".slice(0, Math.round(b.rating)) + "☆☆☆☆☆".slice(0, 5 - Math.round(b.rating))]);
    if (b.identifiers.isbn) dl.push(["ISBN", esc(b.identifiers.isbn)]);

    var formats = b.formats.map(function (f) {
      var readable = f.format === "EPUB" || f.format === "PDF" || f.format === "TXT" || f.format === "HTML" || f.format === "HTM";
      var readUrl = f.format === "EPUB" ? "reader.html#" + encodeURIComponent(f.url) : f.url;
      return '<div class="fmt-row"><span class="label">' + esc(f.format) + ' <span class="muted">' + size(f.size) + "</span></span>" +
        '<a class="btn" href="' + esc(f.url) + '" download="' + esc(f.file) + '">⬇ Télécharger</a>' +
        (readable ? '<a class="btn ghost" href="' + esc(readUrl) + '" target="_blank" rel="noopener">📖 Lire</a>' : "") +
        "</div>";
    }).join("");
    var kindleBtn = b.kindle_format
      ? '<button class="kindle-btn" data-id="' + b.id + '">📮 Envoyer sur Kindle (' + esc(b.kindle_format) + ")</button>"
      : '<span class="muted">Aucun format compatible Kindle (EPUB, PDF…)</span>';

    var d = $("#detail");
    d.innerHTML = '<div class="dlg" style="position:relative">' +
      '<button class="close" aria-label="Fermer">×</button>' +
      '<div class="detail"><div>' + coverHtml(b) + "</div><div>" +
      "<h2>" + esc(b.title) + "</h2>" +
      "<dl>" + dl.map(function (r) { return "<dt>" + r[0] + "</dt><dd>" + r[1] + "</dd>"; }).join("") + "</dl>" +
      '<div class="formats">' + (formats || '<span class="muted">Aucun fichier disponible.</span>') + "</div>" +
      '<div class="actions" style="justify-content:flex-start">' + kindleBtn + "</div>" +
      "</div></div>" +
      (b.description ? '<div class="desc">' + b.description + "</div>" : "") +
      "</div>";
    if (!d.open) d.showModal();
    d.scrollTop = 0;
  }

  $("#detail").addEventListener("click", function (e) {
    var d = $("#detail");
    if (e.target === d || e.target.closest(".close")) return d.close();
    var chip = e.target.closest(".chip");
    if (chip) {
      $("#q").value = "";
      ["author", "series", "tag"].forEach(function (k) { $("#f-" + k).value = ""; });
      $("#f-" + chip.dataset.f).value = chip.dataset.v;
      d.close();
      render();
      return;
    }
    var kb = e.target.closest(".kindle-btn");
    if (kb) sendToKindle(byId(+kb.dataset.id));
  });

  // ---------- Kindle ----------
  function kindleEmail() { try { return localStorage.getItem(KINDLE_KEY) || ""; } catch (e) { return ""; } }

  function askKindleEmail(then) {
    var s = $("#settings");
    $("#kindle-email").value = kindleEmail();
    s.onclose = function () {
      if (s.returnValue !== "ok") return;
      var v = $("#kindle-email").value.trim();
      try { localStorage.setItem(KINDLE_KEY, v); } catch (e) { /* navigation privée */ }
      if (then && v) then();
    };
    s.showModal();
  }
  $("#btn-settings").addEventListener("click", function () { askKindleEmail(); });

  function sendToKindle(b) {
    var f = b.formats.filter(function (x) { return x.format === b.kindle_format; })[0];
    var to = kindleEmail();
    if (server.smtp) {
      if (!to) return askKindleEmail(function () { sendToKindle(b); });
      return sendViaServer(b, f, to);
    }
    showKindleHelp(b, f, to);
  }

  function sendViaServer(b, f, to) {
    var k = $("#kindle");
    k.innerHTML = '<div class="dlg"><h2>Envoi vers Kindle…</h2><p>« ' + esc(b.title) + " » (" +
      esc(f.format) + ", " + size(f.size) + ") vers <code>" + esc(to) + "</code></p></div>";
    k.showModal();
    fetch("api/send-to-kindle", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ book_id: b.id, format: f.format, to: to })
    }).then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (res) {
        k.innerHTML = '<form method="dialog" class="dlg">' + (res.ok
          ? "<h2>✅ Envoyé !</h2><p>Le livre arrivera sur la Kindle dans quelques minutes. " +
            "Si rien n'arrive, vérifiez que l'adresse d'expédition <code>" + esc(res.j.from || "") +
            "</code> est bien autorisée dans les paramètres Amazon.</p>"
          : "<h2>❌ Échec de l'envoi</h2><p>" + esc(res.j.error || "Erreur inconnue") + "</p>") +
          '<div class="actions"><button>Fermer</button></div></form>';
      })
      .catch(function (err) {
        k.innerHTML = '<form method="dialog" class="dlg"><h2>❌ Échec de l\'envoi</h2><p>' + esc(err) +
          '</p><div class="actions"><button>Fermer</button></div></form>';
      });
  }

  function showKindleHelp(b, f, to) {
    var subject = encodeURIComponent(b.title);
    var body = encodeURIComponent("Pensez à joindre le fichier « " + f.file + " » avant d'envoyer.");
    var mailto = "mailto:" + encodeURI(to) + "?subject=" + subject + "&body=" + body;
    var big = f.size > KINDLE_MAX;
    var k = $("#kindle");
    k.innerHTML = '<form method="dialog" class="dlg">' +
      "<h2>Envoyer « " + esc(b.title) + " » sur Kindle</h2>" +
      '<p class="notice">Une page web ne peut pas envoyer d\'e-mail toute seule : il faut passer par l\'un des deux moyens ci-dessous (1 minute).</p>' +
      '<ol class="steps">' +
      '<li><a class="btn" href="' + esc(f.url) + '" download="' + esc(f.file) + '">⬇ Télécharger le fichier ' + esc(f.format) + "</a> (" + size(f.size) + ")</li>" +
      "<li><b>Le plus simple :</b> ouvrez <a href=\"https://www.amazon.fr/sendtokindle\" target=\"_blank\" rel=\"noopener\">amazon.fr/sendtokindle</a>, " +
      "connectez-vous et glissez-y le fichier.</li>" +
      "<li><b>Ou par e-mail :</b> " + (big ? "<em>(fichier trop gros pour un e-mail, utilisez plutôt le site ci-dessus)</em> " : "") +
      '<a href="' + esc(mailto) + '">écrivez à ' + (to ? "<code>" + esc(to) + "</code>" : "votre adresse Kindle") +
      "</a> en joignant le fichier. L'adresse d'envoi doit être dans la liste des « e-mails approuvés » de votre compte Amazon.</li>" +
      "</ol>" +
      '<div class="actions">' + (to ? "" : '<button type="button" class="ghost" id="set-kindle">Enregistrer mon adresse Kindle</button>') +
      "<button>Fermer</button></div></form>";
    k.showModal();
    var sk = $("#set-kindle");
    if (sk) sk.addEventListener("click", function () {
      k.close(); askKindleEmail(function () { sendToKindle(b); });
    });
  }

  // serve.py expose /api/config : si présent, l'envoi Kindle se fait en un clic.
  if (location.protocol.indexOf("http") === 0) {
    fetch("api/config").then(function (r) { return r.ok ? r.json() : null; })
      .then(function (c) { if (c) server = c; }).catch(function () {});
  }

  $("#footer").textContent = BOOKS.length + " livres · généré le " + LIB.generated + " depuis Calibre";
  render();
})();
