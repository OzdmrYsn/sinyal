// SİNYAL — arayüz davranışları (ana sayfa + haber sayfaları)
// 1) Arama ve kaynak filtresi + paylaşılabilir adres
// 2) Göreli zamanlar ("3 saat önce", "Bugün") ve sayaçlar
// 3) Küçük efektler: çözülen başlık, kaydırınca beliren kartlar, kart ışığı
// 4) Haber sayfası: bağlantıyı kopyala / paylaş
(function () {
  "use strict";

  var reduceMotion = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var $ = function (s, root) { return (root || document).querySelector(s); };
  var $$ = function (s, root) { return Array.prototype.slice.call((root || document).querySelectorAll(s)); };

  var items = $$(".timeline .item");
  var days = $$(".day");

  /* =========================================================
     0) Eski "#h-<id>" bağlantıları yeni haber sayfasına gitsin
     ========================================================= */
  var oldLink = location.hash.match(/^#h-([0-9a-f]+)$/);
  if (oldLink) {
    var target = $('.item[data-id="' + oldLink[1] + '"] h3 a');
    if (target) { location.replace(target.href); return; }
  }

  /* =========================================================
     1) Arama ve kaynak filtresi (yalnızca ana sayfada)
     ========================================================= */
  var q = $("#q");
  var source = $("#source");
  var countEl = $("#count");
  var emptyEl = $("#empty");

  function norm(s) {
    return s.toLocaleLowerCase("tr").replace(/ı/g, "i").normalize("NFD").replace(/[̀-ͯ]/g, "");
  }

  function apply() {
    var words = norm(q.value.trim()).split(/\s+/).filter(Boolean);
    var src = source.value;
    var shown = 0;
    items.forEach(function (el) {
      var ok = (!src || el.dataset.src === src) &&
        words.every(function (w) { return el._text.indexOf(w) !== -1; });
      el.hidden = !ok;
      if (ok) shown++;
    });
    days.forEach(function (day) { day.hidden = !$(".item:not([hidden])", day); });
    countEl.textContent = shown;
    emptyEl.hidden = shown !== 0;
    saveToUrl();
  }

  // Filtreler adreste tutulur: ?kaynak=webrazzi&ara=chatgpt
  function saveToUrl() {
    if (!history.replaceState) return;
    var p = new URLSearchParams();
    if (source.value) p.set("kaynak", source.value);
    if (q.value.trim()) p.set("ara", q.value.trim());
    var s = p.toString();
    history.replaceState(null, "", location.pathname + (s ? "?" + s : "") + location.hash);
  }

  function loadFromUrl() {
    var p = new URLSearchParams(location.search);
    var k = p.get("kaynak");
    if (k && $$("#source option").some(function (o) { return o.value === k; })) source.value = k;
    if (p.get("ara")) q.value = p.get("ara");
  }

  if (q && source) {
    items.forEach(function (el) { el._text = norm($(".item-body", el).textContent); });
    var timer;
    q.addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(apply, 120); });
    source.addEventListener("change", apply);
    document.addEventListener("keydown", function (e) {
      var tag = (document.activeElement && document.activeElement.tagName) || "";
      if (e.key === "/" && tag !== "INPUT" && tag !== "SELECT" && tag !== "TEXTAREA") {
        e.preventDefault();
        q.focus();
        q.scrollIntoView({ block: "center", behavior: reduceMotion ? "auto" : "smooth" });
      }
    });
    loadFromUrl();
    apply();
  }

  /* =========================================================
     2) Göreli zamanlar ve sayaçlar
     ========================================================= */
  var dayFmt = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Istanbul" });
  function istanbulDate(offsetDays) { return dayFmt.format(new Date(Date.now() - offsetDays * 86400000)); }

  function relativeTimes() {
    var today = istanbulDate(0), yesterday = istanbulDate(1);
    days.forEach(function (day) {
      var rel = $(".rel", day);
      var label = day.dataset.date === today ? "Bugün" : day.dataset.date === yesterday ? "Dün" : "";
      rel.textContent = label;
      rel.hidden = !label;
      if (day.dataset.date === today) day.setAttribute("data-today", ""); else day.removeAttribute("data-today");
    });

    $$(".meta time[data-rel]").forEach(function (t) {
      var m = Math.floor((Date.now() - new Date(t.getAttribute("datetime")).getTime()) / 60000);
      if (!t.dataset.clock) t.dataset.clock = t.textContent;
      t.textContent = m < 1 ? "az önce" : m < 60 ? m + " dk önce" : m < 1440 ? Math.floor(m / 60) + " saat önce" : t.dataset.clock;
    });

    var last = $('[data-stat="last"]');
    if (last && last.dataset.time) {
      var m = Math.floor((Date.now() - new Date(last.dataset.time).getTime()) / 60000);
      last.textContent = m < 1 ? "az" : m < 60 ? m + " dk" : m < 1440 ? Math.floor(m / 60) + " sa" : Math.floor(m / 1440) + " gün";
    }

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
     3b) Kaydırınca beliren kartlar
     ========================================================= */
  function reveal() {
    if (reduceMotion || !("IntersectionObserver" in window)) return;
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
      });
    }, { rootMargin: "0px 0px -6% 0px" });
    items.forEach(function (el) {
      if (el.getBoundingClientRect().top > innerHeight) { el.classList.add("reveal"); io.observe(el); }
    });
  }

  /* =========================================================
     3c) Kartlarda imleci takip eden ışık
     ========================================================= */
  document.addEventListener("pointermove", function (e) {
    var card = e.target.closest && e.target.closest(".card");
    if (!card) return;
    var r = card.getBoundingClientRect();
    card.style.setProperty("--mx", e.clientX - r.left + "px");
    card.style.setProperty("--my", e.clientY - r.top + "px");
  }, { passive: true });

  /* =========================================================
     4) Haber sayfası: paylaş / bağlantıyı kopyala
     ========================================================= */
  function shareButton() {
    var btn = $("#share");
    if (!btn) return;
    var canShare = !!navigator.share && matchMedia("(pointer: coarse)").matches;
    var label = canShare ? "Paylaş" : "Bağlantıyı kopyala";
    btn.textContent = label;
    btn.addEventListener("click", function () {
      var url = location.href.split("#")[0];
      if (canShare) {
        navigator.share({ title: document.title, url: url }).catch(function () {});
      } else if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(function () {
          btn.textContent = "Kopyalandı ✓";
          setTimeout(function () { btn.textContent = label; }, 1800);
        }, function () { window.prompt("Bağlantı:", url); });
      } else {
        window.prompt("Bağlantı:", url);
      }
    });
  }

  /* =========================================================
     Başlat
     ========================================================= */
  relativeTimes();
  countUp();
  setInterval(relativeTimes, 60000);
  var s = $("[data-scramble]");
  if (s) setTimeout(function () { scramble(s); }, 250);
  reveal();
  shareButton();
})();
