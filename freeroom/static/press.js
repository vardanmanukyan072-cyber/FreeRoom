// Squeezes a button or card while it is pressed, long enough to see even on a
// quick tap. The look is the .pressed rule in base.html.
(() => {
  const PRESSABLE = "button, a.card, a.back, .filters a, .map nav a, .range a, summary";
  const MIN_MS = 120;
  let down = null;
  let since = 0;

  // On the document, so it keeps working when nav.js swaps the page's content.
  document.addEventListener("pointerdown", (event) => {
    down = event.button ? null : event.target.closest(PRESSABLE);
    since = Date.now();
    down?.classList.add("pressed");
  });
  addEventListener("pointerup", () => {
    const element = down;
    down = null;
    if (element) setTimeout(() => element.classList.remove("pressed"), Math.max(0, MIN_MS - (Date.now() - since)));
  });
  // The finger started scrolling instead: that was not a press.
  addEventListener("pointercancel", () => {
    down?.classList.remove("pressed");
    down = null;
  });
})();
