// Stars, hides and shows rooms without loading a new page. The server still keeps
// the two lists (favorite and hidden room ids, in cookies) and renders the result:
// this posts the form in the background and swaps in what comes back. Without
// JavaScript the forms submit normally.
(() => {
  const main = document.querySelector("main");
  let queue = Promise.resolve(); // one at a time: each answer rewrites the lists
  let pending = 0;

  // Show the tap at once; the server's answer follows.
  const preview = (form) => {
    const button = form.querySelector("button");
    const action = form.elements.namedItem("action"); // form.action is the address
    const was = action.value;
    if (was === "fav" || was === "unfav") {
      const on = was === "fav";
      action.value = on ? "unfav" : "fav";
      button.classList.toggle("on", on);
      button.setAttribute("aria-pressed", String(on));
      if (form.matches(".star")) button.textContent = on ? "★" : "☆";
      else button.textContent = on ? "★ Favorite" : "☆ Add to favorites";
    } else {
      button.disabled = true;
      form.closest("li")?.style.setProperty("opacity", ".4");
    }
  };

  const update = (html) => {
    const next = new DOMParser().parseFromString(html, "text/html").querySelector("main");
    const actions = main.querySelector("#actions");
    if (actions) {
      // Room page: only the buttons, so a live sPlan check stays where it is.
      actions.replaceWith(next.querySelector("#actions"));
      return;
    }
    // List: keep the map photo and a half-filled time form, replace the rest.
    for (const keep of [".map svg", ".range"]) {
      const old = main.querySelector(keep);
      if (old) next.querySelector(keep)?.replaceWith(old);
    }
    const open = main.querySelector(".hidden-rooms")?.open;
    const hidden = next.querySelector(".hidden-rooms");
    if (hidden && open) hidden.open = true;
    main.replaceChildren(...next.childNodes);
  };

  main.addEventListener("submit", (event) => {
    const form = event.target;
    if (form.getAttribute("method") !== "post") return;
    event.preventDefault();
    const body = new URLSearchParams(new FormData(form));
    // Come back to the page we are on (hiding from a room page would go to the list).
    body.set("next", location.pathname + location.search);
    const from = location.href;
    preview(form);
    pending += 1;
    queue = queue
      .then(async () => {
        const resp = await fetch(form.getAttribute("action"), { method: "POST", body });
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const html = await resp.text();
        pending -= 1;
        document.dispatchEvent(new Event("prefs-changed"));
        // Skip if another tap is waiting or the visitor has moved to another building.
        if (!pending && location.href === from) update(html);
      })
      .catch(() => location.reload()); // shows what the server really saved
  });
})();
