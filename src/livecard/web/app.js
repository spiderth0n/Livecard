/* Livecard PWA: editor + live preview. No dependencies. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var editor = $("editor"), preview = $("preview"), statusEl = $("status");
  var saveBtn = $("save"), refreshBtn = $("refresh"), installBtn = $("install");
  var cards = {};
  var timer = null;

  function setStatus(text) { statusEl.textContent = text; }

  /* ---- tiny markdown renderer (output is sanitised below) ---- */
  function esc(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }
  function inline(s) {
    s = s.replace(/!\[([^\]]*)\]\(([^)\s]+)\)/g, '<img alt="$1" src="$2">');
    s = s.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, '<a href="$2">$1</a>');
    s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/(^|[\s(])_([^_]+)_/g, "$1<em>$2</em>");
    s = s.replace(/`([^`]+)`/g, "<code>$1</code>");
    return s;
  }
  function markdown(src) {
    var lines = src.split("\n"), out = [], list = false, para = [], fence = false, code = [];
    function flushPara() { if (para.length) { out.push("<p>" + inline(para.join(" ")) + "</p>"); para = []; } }
    function closeList() { if (list) { out.push("</ul>"); list = false; } }
    lines.forEach(function (line) {
      if (/^```/.test(line)) {
        if (fence) { out.push("<pre><code>" + esc(code.join("\n")) + "</code></pre>"); code = []; }
        else { flushPara(); closeList(); }
        fence = !fence; return;
      }
      if (fence) { code.push(line); return; }
      var h = /^(#{1,6})\s+(.*)$/.exec(line);
      var li = /^\s*[-*]\s+(.*)$/.exec(line);
      if (h) { flushPara(); closeList(); out.push("<h" + h[1].length + ">" + inline(h[2]) + "</h" + h[1].length + ">"); }
      else if (li) { flushPara(); if (!list) { out.push("<ul>"); list = true; } out.push("<li>" + inline(li[1]) + "</li>"); }
      else if (/^\s*<[a-zA-Z/]/.test(line)) { flushPara(); closeList(); out.push(line); }
      else if (!line.trim()) { flushPara(); closeList(); }
      else { closeList(); para.push(line.trim()); }
    });
    flushPara(); closeList();
    return out.join("\n");
  }

  /* ---- allow-list sanitiser ---- */
  var TAGS = "P DIV SPAN BR HR IMG A B I EM STRONG CODE PRE UL OL LI H1 H2 H3 H4 H5 H6 SUB SUP DETAILS SUMMARY PICTURE SOURCE TABLE THEAD TBODY TR TH TD BLOCKQUOTE".split(" ");
  var ATTRS = ["href", "src", "alt", "align", "width", "height", "title"];
  function safeUrl(v) { return /^(https?:|data:image\/|#|[\w./-]+$)/i.test(v.trim()); }
  function sanitize(html) {
    var doc = new DOMParser().parseFromString("<body>" + html + "</body>", "text/html");
    (function walk(node) {
      Array.prototype.slice.call(node.children).forEach(function (el) {
        if (TAGS.indexOf(el.tagName) < 0) { el.remove(); return; }
        Array.prototype.slice.call(el.attributes).forEach(function (a) {
          var n = a.name.toLowerCase();
          if (ATTRS.indexOf(n) < 0 || ((n === "href" || n === "src") && !safeUrl(a.value))) el.removeAttribute(a.name);
        });
        if (el.tagName === "A") { el.setAttribute("target", "_blank"); el.setAttribute("rel", "noopener noreferrer"); }
        walk(el);
      });
    })(doc.body);
    return doc.body.innerHTML;
  }
  function inlineCards(html) {
    Object.keys(cards).forEach(function (path) {
      var uri = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(cards[path]);
      html = html.split('src="' + path + '"').join('src="' + uri + '"');
    });
    return html;
  }

  function show(state) {
    cards = state.cards || {};
    preview.innerHTML = inlineCards(sanitize(markdown(state.markdown)));
    var bits = [state.sample ? "sample data" : "@" + state.username + " " + state.updated_at];
    if (state.unknown && state.unknown.length) bits.push("unknown: " + state.unknown.join(", "));
    if (state.warnings && state.warnings.length) bits.push(state.warnings[0]);
    setStatus(bits.join(" · "));
  }

  function api(method, path, body) {
    return fetch(path, {
      method: method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined
    }).then(function (res) {
      return res.json().then(function (j) {
        if (!res.ok) throw new Error(j.error || res.statusText);
        return j;
      });
    });
  }

  function remember(state) { try { localStorage.setItem("livecard:last", JSON.stringify(state)); } catch (e) { /* quota */ } }
  function fallback(err) {
    try {
      var last = JSON.parse(localStorage.getItem("livecard:last") || "null");
      if (last) { editor.value = editor.value || last.template; show(last); setStatus("offline · showing last render"); return; }
    } catch (e) { /* ignore */ }
    setStatus("error: " + err.message);
  }

  function liveRender() {
    api("POST", "api/render", { template: editor.value }).then(show).catch(function () { setStatus("offline · preview not updated"); });
  }
  editor.addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(liveRender, 300); });

  function busy(btn, on) { btn.disabled = on; }
  saveBtn.addEventListener("click", function () {
    busy(saveBtn, true);
    api("PUT", "api/template", { template: editor.value }).then(function (s) { show(s); remember(s); setStatus("saved · " + statusEl.textContent); })
      .catch(function (e) { setStatus("save failed: " + e.message); }).then(function () { busy(saveBtn, false); });
  });
  refreshBtn.addEventListener("click", function () {
    busy(refreshBtn, true); setStatus("fetching live stats…");
    api("POST", "api/refresh", {}).then(function (s) { show(s); remember(s); })
      .catch(function (e) { setStatus("refresh failed: " + e.message); }).then(function () { busy(refreshBtn, false); });
  });

  /* ---- tabs (mobile) ---- */
  function selectTab(name) {
    ["edit", "preview"].forEach(function (n) {
      $("tab-" + n).setAttribute("aria-selected", String(n === name));
      $("pane-" + n).hidden = n !== name;
    });
  }
  $("tab-edit").addEventListener("click", function () { selectTab("edit"); });
  $("tab-preview").addEventListener("click", function () { selectTab("preview"); });

  /* ---- install prompt + service worker ---- */
  var deferred = null;
  window.addEventListener("beforeinstallprompt", function (e) { e.preventDefault(); deferred = e; installBtn.hidden = false; });
  installBtn.addEventListener("click", function () { if (deferred) { deferred.prompt(); deferred = null; installBtn.hidden = true; } });
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(function () { /* http on LAN: no SW */ });

  api("GET", "api/state").then(function (s) { editor.value = s.template; show(s); remember(s); }).catch(fallback);
})();
