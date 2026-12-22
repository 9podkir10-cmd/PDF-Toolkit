export function initActivityBar() {
  const buttons = Array.from(
    document.querySelectorAll<HTMLButtonElement>(".activity-btn"),
  );

  buttons.forEach((btn) => {
    btn.addEventListener("click", () => {
      buttons.forEach((other) => other.classList.toggle("active", other === btn));
    });
  });
}
