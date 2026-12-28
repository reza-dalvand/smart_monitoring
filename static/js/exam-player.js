(function () {
  "use strict";
  const root = document.getElementById("examPlayer");
  if (!root) return;
  const cfg = root.dataset;
  const csrf = root.querySelector("[name=csrfmiddlewaretoken]").value;
  const $ = (id) => document.getElementById(id);

  // ── ضدکپی روی محتوای سؤال/گزینه (نه روی textarea پاسخ) ──
  const isProtected = (el) => el && el.closest && el.closest(".exam-protect");
  ["copy", "cut", "contextmenu"].forEach((ev) =>
    document.addEventListener(ev, (e) => { if (isProtected(e.target)) e.preventDefault(); }));
  document.addEventListener("keydown", (e) => {
    const tag = (e.target.tagName || "").toLowerCase();
    if (tag === "textarea" || tag === "input") return;
    if ((e.ctrlKey || e.metaKey) && ["c", "x", "p", "s", "u"].includes(e.key.toLowerCase())) e.preventDefault();
  });
  window.print = () => alert("چاپ صفحه آزمون مجاز نیست.");

  const post = (url, body) => fetch(url, { method: "POST", headers: { "X-CSRFToken": csrf }, body })
    .then(async (r) => ({ status: r.status, data: await r.json() }));
  const handle = (res) => {
    if (res.data && res.data.expired) { alert("زمان آزمون پایان یافت."); location.href = res.data.redirect; return false; }
    if (!res.data || !res.data.ok) { alert((res.data && res.data.error) || "خطا در ثبت پاسخ."); return false; }
    return true;
  };

  // ── چهارگزینه‌ای: فقط یک گزینه در هر لحظه ──
  if (cfg.kind === "mcq") {
    let current = parseInt(cfg.selected || "1", 10);
    const counter = $("optionCounter"), text = $("optionText");
    function loadOption(n) {
      current = Math.max(1, Math.min(4, n));
      fetch(cfg.optionUrl.replace("/0/", "/" + current + "/"))
        .then((r) => r.json()).then((d) => {
          if (d.expired) { location.href = d.redirect; return; }
          if (d.ok) {
            text.textContent = d.text;
            text.classList.toggle("selected", String(current) === cfg.selected);
            counter.textContent = "گزینه " + current + " از ۴";
          }
        });
    }
    $("optPrev").addEventListener("click", () => loadOption(current - 1));
    $("optNext").addEventListener("click", () => loadOption(current + 1));
    $("optSelect").addEventListener("click", () => {
      const fd = new FormData(); fd.append("selected_option", current);
      post(cfg.saveUrl, fd).then((res) => {
        if (handle(res)) { cfg.selected = String(current); text.classList.add("selected"); $("saveIndicator").textContent = "پاسخ ثبت شد ✓"; }
      });
    });
    loadOption(current);
  }

  // ── تشریحی ──
  if (cfg.kind === "essay") {
    const ta = $("essayText"), file = $("essayFile");
    const saveEssay = () => {
      const fd = new FormData();
      if (ta) fd.append("text", ta.value);
      if (file && file.files[0]) fd.append("file", file.files[0]);
      post(cfg.saveUrl, fd).then((res) => { if (handle(res)) $("saveIndicator").textContent = "پاسخ ثبت شد ✓"; });
    };
    if (ta) ta.addEventListener("blur", saveEssay);
    if (file) file.addEventListener("change", saveEssay);
  }

  // ── شمارش معکوس + ثبت نهایی ──
  let remaining = parseInt(cfg.remaining, 10);
  const clock = $("countdown");
  const submit = () => post(cfg.submitUrl, new FormData()).then((res) => { if (res.data && res.data.redirect) location.href = res.data.redirect; });
  const tick = () => {
    const m = Math.floor(remaining / 60), s = remaining % 60;
    clock.textContent = String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
    clock.classList.toggle("danger", remaining < 60);
    if (remaining <= 0) { clearInterval(timer); submit(); return; }
    remaining--;
  };
  const timer = setInterval(tick, 1000); tick();
  $("submitBtn").addEventListener("click", () => { if (confirm("پاسخ‌ها نهایی ثبت شوند؟ پس از ثبت امکان ویرایش نیست.")) submit(); });
})();