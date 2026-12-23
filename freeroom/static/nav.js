// Moves between views without loading a new page: buildings, times, rooms and
// back. The server still renders every view; this fetches it and swaps in its
// content. If anything goes wrong, the link simply loads normally.
(() => {
  const BUILDINGS = ".map a, .campus .filters a, .filters.buildings a";
  // The time buttons and "Back to now". Never fetched ahead: asking for a minimum
  // makes the server remember it.
  const TIMES = ".filters.minimum a, .range a";
  const ROOMS = "a.card";
  const LINKS = `${BUILDINGS}, ${TIMES}, ${ROOMS}, a.back`;
  const FRESH_MS = 60 * 1000; // "free right now" goes stale, so don't keep pages long
  const main = document.querySelector("main");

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

  // A map that is already on screen stays and only changes its highlight, so the
  // photo never flickers. Everything around it is replaced.
  const swap = (html) => {
    const next = new DOMParser().parseFromString(html, "text/html");
    const nextMain = next.querySelector("main");
    const map = main.querySelector(".map svg");
    const nextMap = nextMain.querySelector(".map svg");
    if (map && nextMap) {
      const nextParts = nextMap.querySelectorAll(".building");
      map.querySelectorAll(".building").forEach((part, i) => {
        part.setAttribute("class", nextParts[i].getAttribute("class"));
        part.setAttribute("href", nextParts[i].getAttribute("href"));
      });
      nextMap.replaceWith(map);
    }
    main.replaceChildren(...nextMain.childNodes);
    document.title = next.title;
  };

  // `scroll` is where to end up; leave it out to stay put.
  const show = async (url, { push, scroll, state = {} }) => {
    const turn = ++wanted;
    // A new minimum changes every view, so forget the fetched ones.
    const remembers = new URL(url).searchParams.has("min");
    if (remembers) pages.clear();
    try {
      const html = await load(url);
      if (turn !== wanted) return;
      const focused = [...main.querySelectorAll(".map nav a")].indexOf(document.activeElement);
      if (push) history.replaceState({ ...history.state, y: scrollY }, "");
      if (remembers) pages.clear();
      swap(html);
      if (push) history.pushState(state, "", url);
      if (scroll !== undefined) window.scrollTo(0, scroll);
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
    // "← all rooms" goes back to the list we came from, at the same spot.
    if (link.matches("a.back") && history.state?.fromList) return history.back();
    const push = url !== location.href;
    if (link.matches(ROOMS)) {
      link.classList.add("loading");
      return show(url, { push, scroll: 0, state: { fromList: true } });
    }
    // Highlight the tapped time at once; the list follows.
    if (link.matches(".filters.minimum a")) {
      link.parentElement.querySelectorAll("a").forEach((a) => a.classList.toggle("on", a === link));
    }
    show(url, { push, scroll: link.matches("a.back") ? 0 : undefined });
  });
  // "Find rooms" shows its result in place too.
  main.addEventListener("submit", (event) => {
    const form = event.target;
    if (!form.matches(".range")) return;
    event.preventDefault();
    const url = new URL(form.getAttribute("action"), location.href);
    url.search = new URLSearchParams(new FormData(form));
    pages.delete(keyOf(url.href));
    show(url.href, { push: url.href !== location.href });
  });
  // Fetch a building or a room as soon as the visitor heads for it.
  main.addEventListener("pointerover", (event) => {
    const link = event.target.closest(`${BUILDINGS}, ${ROOMS}`);
    if (link) load(address(link));
  });
  // A starred or hidden room changes every view, so forget the fetched ones.
  document.addEventListener("prefs-changed", () => pages.clear());
  history.scrollRestoration = "manual";
  addEventListener("popstate", () => show(location.href, { push: false, scroll: history.state?.y ?? 0 }));

  new Set([...main.querySelectorAll(BUILDINGS)].map(address)).forEach((url) => load(url));
})();
