// The room page arrives with the saved plan. This asks sPlan for the current one
// and swaps it in when it answers.
(() => {
  const status = document.getElementById("status");
  if (!status?.dataset.live) return;

  fetch(status.dataset.live)
    .then((resp) => {
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      return resp.text();
    })
    .then((html) => {
      const live = new DOMParser().parseFromString(html, "text/html");
      ["status", "plan"].forEach((id) => document.getElementById(id).replaceWith(live.getElementById(id)));
    })
    .catch(() => {
      status.querySelector(".checking").textContent = "Could not check sPlan. Reload to try again.";
    });
})();
