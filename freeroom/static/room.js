// The room page arrives with the saved plan. This asks sPlan for the current one
// and swaps it in when it answers.
(() => {
  const plan = document.getElementById("plan");
  if (!plan?.dataset.live) return;

  fetch(plan.dataset.live)
    .then((resp) => {
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      return resp.text();
    })
    .then((html) => {
      const live = new DOMParser().parseFromString(html, "text/html").getElementById("plan");
      plan.replaceWith(live);
    })
    .catch(() => {
      plan.querySelector(".checking").textContent = "Could not check sPlan. Reload to try again.";
    });
})();
