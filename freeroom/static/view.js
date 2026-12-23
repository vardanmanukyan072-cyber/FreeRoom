// Phones: "Show map" and "Later…" open the campus map and the time form. The
// choice is a class on <html>, so it survives the page swapping its content.
(() => {
  const root = document.documentElement;
  const main = document.querySelector("main");

  const sync = () => {
    main.querySelectorAll("[data-toggle]").forEach((button) => {
      const open = root.classList.contains(button.dataset.toggle);
      button.setAttribute("aria-expanded", String(open));
      if (button.dataset.toggle === "show-map") button.textContent = open ? "Hide map" : "Show map";
    });
  };

  main.addEventListener("click", (event) => {
    const button = event.target.closest("[data-toggle]");
    if (!button) return;
    root.classList.toggle(button.dataset.toggle);
    sync();
  });
  new MutationObserver(sync).observe(main, { childList: true });
})();
