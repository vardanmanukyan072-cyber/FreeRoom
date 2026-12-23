// A room arrives with the saved plan. This asks sPlan for the current one and
// swaps it in when it answers.
(() => {
  const main = document.querySelector("main");
  const asked = new WeakSet();

  const check = () => {
    const status = document.getElementById("status");
    if (!status?.dataset.live || asked.has(status)) return;
    asked.add(status);
    // Hold on to this room's blocks: the visitor may have moved on by the answer.
    const blocks = [status, document.getElementById("plan")];

    fetch(status.dataset.live)
      .then((resp) => {
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        return resp.text();
      })
      .then((html) => {
        const live = new DOMParser().parseFromString(html, "text/html");
        blocks.forEach((block) => block.replaceWith(live.getElementById(block.id)));
      })
      .catch(() => {
        status.querySelector(".checking").textContent = "Could not check sPlan. Reload to try again.";
      });
  };

  new MutationObserver(check).observe(main, { childList: true }); // nav.js opens rooms in place
  check();
})();
