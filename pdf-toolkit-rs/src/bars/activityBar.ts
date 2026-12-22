import { $ } from "../state";

export interface ActivityBarCallbacks {
  onStatsClick: () => void | Promise<void>;
}

export function initActivityBar(callbacks: ActivityBarCallbacks): void {
  const navButtons = document.querySelectorAll<HTMLButtonElement>(".activity-btn");
  navButtons.forEach((btn) =>
    btn.addEventListener("click", () => {
      navButtons.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
    })
  );

  $("nav-stats")?.addEventListener("click", () => void callbacks.onStatsClick());
}