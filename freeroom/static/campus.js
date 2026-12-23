// Switches buildings without loading a new page. The server still renders every
// view: this fetches the pages behind the building links ahead of time and swaps
// in their content. If anything goes wrong, the link simply loads normally.
(() => {
  const LINKS = ".map a, .campus .filters a";
  const FRESH_MS = 60 * 1000; // "free right now" goes stale, so don't keep pages long
  const main = document.querySelector("main");
  if (!main.querySelector(".map")) return;

  const pages = new Map(); // page -> { at, html: Promise<string> }
  let wanted = 0; // the latest switch wins if someone taps quickly

  // SVG links have no plain .href string, so resolve the attribute ourselves.
  const address = (link) => new URL(link.getAttribute("href"), location.href).href;

  // The same page can be linked with its parameters in another order.
  const keyOf = (url) => {
    const { pathname, searchParams } = new URL(url);
    searchParams.sort();
    return `${pathname}?${searchParams}`;
  };

  const load = (url) => {
    const key = keyOf(url);
    const known = pages.get(key);
    if (known && Date.now() - known.at < FRESH_MS) return known.html;
    const html = fetch(url).then((resp) => {
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      return resp.text();
    });
    pages.set(key, { at: Date.now(), html });
    html.catch(() => pages.delete(key));
    return html;
  };

  // The map itself stays on the page and only changes its highlight, so the photo
  // never flickers. Everything around it is replaced.
  const swap = (html) => {
    const next = new DOMParser().parseFromString(html, "text/html");
    const nextMain = next.querySelector("main");
    const campus = main.querySelector(".campus");
    const nextCampus = nextMain.querySelector(".campus");
    const parts = [...campus.querySelectorAll(".building, nav")];
    const nextParts = nextCampus ? [...nextCampus.querySelectorAll(".building, nav")] : [];
    if (parts.length !== nextParts.length) throw new Error("The map has changed");
    parts.forEach((part, i) => {
      if (part.matches("nav")) return part.replaceWith(nextParts[i]);
      part.setAttribute("class", nextParts[i].getAttribute("class"));
      part.setAttribute("href", nextParts[i].getAttribute("href"));
    });
    [...main.childNodes].forEach((node) => node !== campus && node.remove());
    const around = [...nextMain.childNodes];
    const at = around.indexOf(nextCampus);
    campus.before(...around.slice(0, at));
    campus.after(...around.slice(at + 1));
    document.title = next.title;
  };

  const show = async (url, { push }) => {
    const turn = ++wanted;
    try {
      const html = await load(url);
      if (turn !== wanted) return;
      const focused = [...main.querySelectorAll(".map nav a")].indexOf(document.activeElement);
      swap(html);
      if (push) history.pushState(null, "", url);
      if (focused >= 0) main.querySelectorAll(".map nav a")[focused]?.focus({ preventScroll: true });
    } catch {
      if (turn === wanted) push ? location.assign(url) : location.reload();
    }
  };

  main.addEventListener("click", (event) => {
    const link = event.target.closest(LINKS);
    if (!link || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    const url = address(link);
    show(url, { push: url !== location.href });
  });
  // Refresh a stale page as soon as the visitor heads for a building.
  main.addEventListener("pointerover", (event) => {
    const link = event.target.closest(LINKS);
    if (link) load(address(link));
  });
  // A starred or hidden room changes every view, so forget the fetched ones.
  document.addEventListener("prefs-changed", () => pages.clear());
  addEventListener("popstate", () => show(location.href, { push: false }));

  new Set([...main.querySelectorAll(LINKS)].map(address)).forEach((url) => load(url));
})();
