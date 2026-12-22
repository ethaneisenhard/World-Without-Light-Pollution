(() => {
  const root = document.documentElement;
  const system = matchMedia("(prefers-color-scheme: dark)");
  let mode;
  function apply(value) {
    mode = ["light", "dark"].includes(value) ? value : "system";
    root.dataset.mode = mode;
    root.classList.toggle("dark", mode === "dark" || (mode === "system" && system.matches));
    document.querySelectorAll("[data-appearance]").forEach(control => {
      control.value = mode;
      control.dispatchEvent(new Event("appearance-sync"));
    });
  }
  function restore() {
    try { apply(localStorage.getItem("appearance")); } catch { apply(mode); }
  }
  restore();
  document.addEventListener("DOMContentLoaded", restore);
  window.addEventListener("pageshow", restore);
  window.addEventListener("storage", e => { if (e.key === "appearance") apply(e.newValue); });
  system.addEventListener("change", () => apply(mode));
  document.addEventListener("change", e => {
    if (!e.target.matches("[data-appearance]")) return;
    apply(e.target.value);
    try { localStorage.setItem("appearance", mode); } catch {}
  });
})();
