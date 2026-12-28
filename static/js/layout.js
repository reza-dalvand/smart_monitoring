// رفتارهای Layout — جداشده از base.html قدیمی. ساعت با offset سرور (نه ساعت خام مرورگر).
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const menuToggle = $("menuToggle"), sidebar = $("sidebar"),
        overlay = $("sidebarOverlay"), main = document.querySelector(".main-content"),
        loadingBar = $("loadingBar");

  function closeSidebar() {
    menuToggle?.classList.remove("active");
    sidebar?.classList.remove("open");
    overlay?.classList.remove("show");
    main?.classList.remove("sidebar-open");
  }
  menuToggle?.addEventListener("click", () => {
    menuToggle.classList.toggle("active");
    sidebar.classList.toggle("open");
    overlay.classList.toggle("show");
    main.classList.toggle("sidebar-open");
  });
  overlay?.addEventListener("click", closeSidebar);

  const userBtn = $("userMenuToggle"), userMenu = $("userDropdownMenu");
  userBtn?.addEventListener("click", (e) => { e.stopPropagation(); userMenu.classList.toggle("show"); });
  document.addEventListener("click", (e) => {
    if (userMenu && !userBtn.contains(e.target) && !userMenu.contains(e.target)) userMenu.classList.remove("show");
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { userMenu?.classList.remove("show"); closeSidebar(); }
  });

  // خروج امن فقط با POST
  document.querySelectorAll("[data-logout]").forEach((el) =>
    el.addEventListener("click", (e) => { e.preventDefault(); $("logout-form").submit(); }));

  // تأیید اکشن‌های حساس
  document.querySelectorAll("form[data-confirm]").forEach((f) =>
    f.addEventListener("submit", (e) => { if (!confirm(f.dataset.confirm)) e.preventDefault(); }));

  // ساعت هدر: مبنا = زمان سرور؛ اختلاف ساعت مرورگر خنثی می‌شود (فقط نمایشی).
  const serverNow = Date.parse(document.body.dataset.serverNow || "");
  const offset = isNaN(serverNow) ? 0 : serverNow - Date.now();
  const t = document.querySelector(".clock-time"), d = document.querySelector(".clock-date");
  function tick() {
    const now = new Date(Date.now() + offset);
    if (t) t.textContent = now.toLocaleTimeString("fa-IR", { hour: "2-digit", minute: "2-digit" });
    if (d) d.textContent = now.toLocaleDateString("fa-IR");
  }
  if (t || d) { tick(); setInterval(tick, 1000); }

  // Loading bar هنگام ناوبری
  document.querySelectorAll("a[href]").forEach((a) => {
    const href = a.getAttribute("href");
    if (!href || href.startsWith("#") || href.startsWith("javascript:")) return;
    a.addEventListener("click", () => loadingBar?.classList.add("active"));
  });
  window.addEventListener("load", () => loadingBar?.classList.remove("active"));
})();