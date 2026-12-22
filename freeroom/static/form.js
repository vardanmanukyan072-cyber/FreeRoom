// Shows "now" and "till end" in the time fields while they are empty.
// campus.js replaces the form when the building changes, so listen on the document.
(() => {
  document.documentElement.classList.add("js"); // without this script the plain fields stay visible

  const sync = () => {
    const form = document.querySelector(".range");
    if (!form) return;
    form.querySelectorAll(".time").forEach((field) => {
      const input = field.querySelector("input");
      // badInput: a half-typed time, which must stay visible.
      field.classList.toggle("empty", !input.value && !input.validity.badInput);
    });
    const { today, other } = form.elements.from.parentElement.querySelector(".hint").dataset;
    const day = form.elements.day.value;
    form.querySelector(".hint").textContent = !day || day === form.dataset.today ? today : other;
  };

  ["input", "change", "focusout"].forEach((type) => document.addEventListener(type, sync));
  addEventListener("pageshow", sync); // the browser may restore typed times when going back
  sync();
})();
