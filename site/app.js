// SİNYAL — arayüz davranışları
// 1) Filtreler (arama, dil, kaynak) + paylaşılabilir adres
// 2) Göreli zamanlar ("3 saat önce", "Bugün") ve sayaçlar
// 3) Görsel efektler: sinir ağı arka planı, çözülen başlık, kayan bant, kart ışığı
(function () {
  "use strict";

  var reduceMotion = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var $ = function (s, root) { return (root || document).querySelector(s); };
  var $$ = function (s, root) { return Array.prototype.slice.call((root || document).querySelectorAll(s)); };

  /* =========================================================
     1) Filtreler
     ========================================================= */
  var items = $$(".timeline .item");
  var days = $$(".day");
  var q = $("#q");
  var source = $("#source");
  var countEl = $("#count");
  var emptyEl = $("#empty");
  var langButtons = $$("[data-lang-btn]");
  var lang = "all";

  function norm(s) {
    return s.toLocaleLowerCase("tr").replace(/ı/g, "i").normalize("NFD").replace(/[̀-ͯ]/g, "");
  }
  items.forEach(function (el) { el._text = norm($(".item-body", el).textContent); });

  function setLang(value) {
    lang = value;
    langButtons.forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute("data-lang-btn") === value));
    });
  }

  function apply() {
    var words = norm(q.value.trim()).split(/\s+/).filter(Boolean);
    var src = source.value;
    var shown = 0;
    items.forEach(function (el) {
      var ok = (lang === "all" || el.dataset.lang === lang) &&
        (!src || el.dataset.src === src) &&
        words.every(function (w) { return el._text.indexOf(w) !== -1; });
      el.hidden = !ok;
      if (ok) shown++;
    });
    days.forEach(function (day) { day.hidden = !$(".item:not([hidden])", day); });
    countEl.textContent = shown;
    emptyEl.hidden = shown !== 0;
    saveToUrl();
  }

  // Filtreler adreste tutulur: ?dil=tr&kaynak=webrazzi&ara=chatgpt
  function saveToUrl() {
    if (!history.replaceState) return;
    var p = new URLSearchParams();
    if (lang !== "all") p.set("dil", lang);
    if (source.value) p.set("kaynak", source.value);
    if (q.value.trim()) p.set("ara", q.value.trim());
    var s = p.toString();
    history.replaceState(null, "", location.pathname + (s ? "?" + s : "") + location.hash);
  }

  function loadFromUrl() {
    var p = new URLSearchParams(location.search);
    var d = p.get("dil");
    if (d === "tr" || d === "en") setLang(d);
    var k = p.get("kaynak");
    if (k && $$("#source option").some(function (o) { return o.value === k; })) source.value = k;
    if (p.get("ara")) q.value = p.get("ara");
  }

  var timer;
  q.addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(apply, 120); });
  source.addEventListener("change", apply);
  langButtons.forEach(function (b) {
    b.addEventListener("click", function () { setLang(b.getAttribute("data-lang-btn")); apply(); });
  });
  document.addEventListener("keydown", function (e) {
    var tag = (document.activeElement && document.activeElement.tagName) || "";
    if (e.key === "/" && tag !== "INPUT" && tag !== "SELECT" && tag !== "TEXTAREA") {
      e.preventDefault();
      q.focus();
      q.scrollIntoView({ block: "center", behavior: reduceMotion ? "auto" : "smooth" });
    }
  });

  /* =========================================================
     2) Göreli zamanlar ve sayaçlar
     ========================================================= */
  var dayFmt = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Istanbul" });
  function istanbulDate(offsetDays) { return dayFmt.format(new Date(Date.now() - offsetDays * 86400000)); }

  function ago(iso) {
    var m = Math.floor((Date.now() - new Date(iso).getTime()) / 60000);
    if (m < 1) return ["az", "önce"];
    if (m < 60) return [m + " dk", "önce"];
    if (m < 1440) return [Math.floor(m / 60) + " sa", "önce"];
    return [Math.floor(m / 1440) + " gün", "önce"];
  }

  function relativeTimes() {
    var today = istanbulDate(0), yesterday = istanbulDate(1);
    days.forEach(function (day) {
      var rel = $(".rel", day);
      var label = day.dataset.date === today ? "Bugün" : day.dataset.date === yesterday ? "Dün" : "";
      rel.textContent = label;
      rel.hidden = !label;
      if (day.dataset.date === today) day.setAttribute("data-today", ""); else day.removeAttribute("data-today");
    });

    $$(".meta time").forEach(function (t) {
      var m = Math.floor((Date.now() - new Date(t.getAttribute("datetime")).getTime()) / 60000);
      if (!t.dataset.clock) t.dataset.clock = t.textContent;
      t.textContent = m < 1 ? "az önce" : m < 60 ? m + " dk önce" : m < 1440 ? Math.floor(m / 60) + " saat önce" : t.dataset.clock;
    });

    var last = $('[data-stat="last"]');
    if (last && last.dataset.time) last.textContent = ago(last.dataset.time)[0];

    var dayStat = $('[data-stat="day"]');
    if (dayStat) {
      var cutoff = Date.now() - 86400000;
      var n = items.filter(function (el) {
        var t = $("time", el);
        return t && new Date(t.getAttribute("datetime")).getTime() >= cutoff;
      }).length;
      dayStat.dataset.count = n;
      dayStat.textContent = n;
    }
  }

  function countUp() {
    $$(".stat-num[data-count]").forEach(function (el) {
      var target = parseInt(el.dataset.count, 10) || 0;
      if (reduceMotion || target === 0) { el.textContent = target; return; }
      var start = performance.now(), dur = 1400;
      (function frame(now) {
        var p = Math.min(1, (now - start) / dur);
        el.textContent = Math.round(target * (1 - Math.pow(1 - p, 3)));
        if (p < 1) requestAnimationFrame(frame);
      })(start);
    });
  }

  /* =========================================================
     3a) Çözülen başlık: "Gürültüsüz." harf harf netleşir
     ========================================================= */
  function scramble(el) {
    var final = el.textContent;
    if (reduceMotion) return;
    var glyphs = "ABCÇDEFGĞHIİJKLMNOÖPRSŞTUÜVYZ01#%&*/<>_";
    var frame = 0, total = 46;
    el.setAttribute("aria-label", final);
    (function tick() {
      var out = "";
      for (var i = 0; i < final.length; i++) {
        var revealAt = (i / final.length) * total * 0.8 + 8;
        if (final[i] === " " || frame >= revealAt) out += final[i];
        else out += glyphs[Math.floor(Math.random() * glyphs.length)];
      }
      el.textContent = out;
      if (++frame <= total) setTimeout(tick, 34);
      else el.textContent = final;
    })();
  }

  /* =========================================================
     3b) Kayan bant hızı (uzunluğa göre sabit okuma hızı)
     ========================================================= */
  function tickerSpeed() {
    var track = $(".ticker-track");
    if (!track) return;
    var half = track.scrollWidth / 2;
    track.style.setProperty("--dur", Math.max(40, half / 55) + "s");
  }

  /* =========================================================
     3c) Kaydırınca beliren kartlar
     ========================================================= */
  function reveal() {
    if (reduceMotion || !("IntersectionObserver" in window)) return;
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
      });
    }, { rootMargin: "0px 0px -6% 0px" });
    items.forEach(function (el) {
      var r = el.getBoundingClientRect();
      if (r.top > innerHeight) { el.classList.add("reveal"); io.observe(el); }
    });
  }

  /* =========================================================
     3d) Kartlarda imleci takip eden ışık
     ========================================================= */
  document.addEventListener("pointermove", function (e) {
    var card = e.target.closest && e.target.closest(".card");
    if (!card) return;
    var r = card.getBoundingClientRect();
    card.style.setProperty("--mx", e.clientX - r.left + "px");
    card.style.setProperty("--my", e.clientY - r.top + "px");
  }, { passive: true });

  /* =========================================================
     3e) Arka plan: yaşayan sinir ağı + akan sinyaller
     ========================================================= */
  function neuralNet() {
    var canvas = $("#net");
    if (!canvas || !canvas.getContext) return;
    var ctx = canvas.getContext("2d");
    var W, H, nodes = [], pulses = [], raf = 0;
    var mouse = { x: -9999, y: -9999 };
    var LINK = 150;
    var HUES = [262, 188, 92]; // mor, camgöbeği, fosfor yeşili

    function resize() {
      var dpr = Math.min(window.devicePixelRatio || 1, 2);
      W = innerWidth; H = innerHeight;
      canvas.width = W * dpr; canvas.height = H * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      var n = Math.round(Math.max(28, Math.min(95, (W * H) / 15000)));
      nodes = [];
      for (var i = 0; i < n; i++) {
        nodes.push({
          x: Math.random() * W, y: Math.random() * H,
          vx: (Math.random() - 0.5) * 0.28, vy: (Math.random() - 0.5) * 0.28,
          r: Math.random() * 1.4 + 0.8,
          hue: HUES[i % 3]
        });
      }
      pulses = [];
    }

    function spawnPulse() {
      var a = nodes[Math.floor(Math.random() * nodes.length)];
      var best = null, bestD = LINK;
      for (var i = 0; i < nodes.length; i++) {
        var b = nodes[i];
        if (b === a) continue;
        var d = Math.hypot(a.x - b.x, a.y - b.y);
        if (d < bestD && Math.random() > 0.3) { best = b; bestD = d; }
      }
      if (best) pulses.push({ a: a, b: best, t: 0, hue: a.hue, hops: 3 });
    }

    function draw() {
      ctx.clearRect(0, 0, W, H);
      var i, j, a, b, d, dx, dy;

      for (i = 0; i < nodes.length; i++) {
        a = nodes[i];
        a.x += a.vx; a.y += a.vy;
        if (a.x < -20) a.x = W + 20; else if (a.x > W + 20) a.x = -20;
        if (a.y < -20) a.y = H + 20; else if (a.y > H + 20) a.y = -20;
        dx = mouse.x - a.x; dy = mouse.y - a.y; d = Math.hypot(dx, dy);
        if (d < 200) { a.x += dx * 0.006; a.y += dy * 0.006; }
      }

      ctx.lineWidth = 1;
      for (i = 0; i < nodes.length; i++) {
        a = nodes[i];
        for (j = i + 1; j < nodes.length; j++) {
          b = nodes[j];
          dx = a.x - b.x; dy = a.y - b.y;
          if (Math.abs(dx) > LINK || Math.abs(dy) > LINK) continue;
          d = Math.sqrt(dx * dx + dy * dy);
          if (d < LINK) {
            ctx.strokeStyle = "hsla(" + a.hue + ",90%,70%," + (1 - d / LINK) * 0.16 + ")";
            ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
          }
        }
        d = Math.hypot(mouse.x - a.x, mouse.y - a.y);
        if (d < 200) {
          ctx.strokeStyle = "hsla(188,95%,70%," + (1 - d / 200) * 0.45 + ")";
          ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(mouse.x, mouse.y); ctx.stroke();
        }
      }

      for (i = 0; i < nodes.length; i++) {
        a = nodes[i];
        ctx.fillStyle = "hsla(" + a.hue + ",95%,72%,0.75)";
        ctx.beginPath(); ctx.arc(a.x, a.y, a.r, 0, 6.283); ctx.fill();
      }

      // Sinyaller: düğümden düğüme sıçrayan parlak noktalar
      if (pulses.length < 14 && Math.random() < 0.08) spawnPulse();
      for (i = pulses.length - 1; i >= 0; i--) {
        var p = pulses[i];
        p.t += 0.022;
        var x = p.a.x + (p.b.x - p.a.x) * p.t;
        var y = p.a.y + (p.b.y - p.a.y) * p.t;
        var g = ctx.createRadialGradient(x, y, 0, x, y, 12);
        g.addColorStop(0, "hsla(" + p.hue + ",100%,80%,0.95)");
        g.addColorStop(1, "hsla(" + p.hue + ",100%,60%,0)");
        ctx.fillStyle = g;
        ctx.beginPath(); ctx.arc(x, y, 12, 0, 6.283); ctx.fill();
        ctx.strokeStyle = "hsla(" + p.hue + ",100%,75%,0.5)";
        ctx.beginPath(); ctx.moveTo(p.a.x, p.a.y); ctx.lineTo(x, y); ctx.stroke();
        if (p.t >= 1) {
          // Bir sonraki komşuya atla
          var next = null, nd = LINK;
          for (j = 0; j < nodes.length; j++) {
            b = nodes[j];
            if (b === p.a || b === p.b) continue;
            d = Math.hypot(p.b.x - b.x, p.b.y - b.y);
            if (d < nd && Math.random() > 0.4) { next = b; nd = d; }
          }
          if (next && --p.hops > 0) { p.a = p.b; p.b = next; p.t = 0; }
          else pulses.splice(i, 1);
        }
      }
    }

    function loop() { draw(); raf = requestAnimationFrame(loop); }
    function start() { if (!raf && !reduceMotion) loop(); }
    function stop() { cancelAnimationFrame(raf); raf = 0; }

    resize();
    if (reduceMotion) draw(); else start();

    var rt;
    addEventListener("resize", function () {
      clearTimeout(rt);
      rt = setTimeout(function () { resize(); if (reduceMotion) draw(); }, 150);
    });
    addEventListener("pointermove", function (e) { mouse.x = e.clientX; mouse.y = e.clientY; }, { passive: true });
    document.addEventListener("pointerleave", function () { mouse.x = mouse.y = -9999; });
    document.addEventListener("visibilitychange", function () { document.hidden ? stop() : start(); });
  }

  /* =========================================================
     Başlat
     ========================================================= */
  loadFromUrl();
  apply();
  relativeTimes();
  countUp();
  setInterval(relativeTimes, 60000);
  var s = $("[data-scramble]");
  if (s) setTimeout(function () { scramble(s); }, 250);
  tickerSpeed();
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(tickerSpeed);
  reveal();
  neuralNet();
})();
