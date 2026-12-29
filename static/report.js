const filters = document.querySelector(".filters");
const keywords = document.querySelectorAll(".keyword-list li");

filters.hidden = false;
filters.addEventListener("click", event => {
  const selected = event.target.closest("button");
  if (!selected) return;
  const status = selected.dataset.filter;
  for (const button of filters.querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(button === selected));
  }
  for (const item of keywords) {
    item.hidden = status !== "all" && item.dataset.status !== status;
  }
});
