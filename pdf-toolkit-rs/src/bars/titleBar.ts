import { getCurrentWindow } from "@tauri-apps/api/window";

import { $ } from "../state";

export interface TitleBarCallbacks {
  onOpenFile: () => void | Promise<void>;
  onOpenFolder: () => void | Promise<void>;
  onSplitPdf: () => void;
  onExport: () => void;
}

export function initTitleBar(callbacks: TitleBarCallbacks): void {
  const appWindow = getCurrentWindow();
  const maxBtn = $<HTMLButtonElement>("win-maximize");

  async function syncMaximizeIcon() {
    if (!maxBtn) return;
    try {
      const isMax = await appWindow.isMaximized();
      maxBtn.classList.toggle("maximized", isMax);
      maxBtn.title = isMax ? "Restore Down" : "Maximize";
      maxBtn.setAttribute("aria-label", maxBtn.title);
    } catch (e) {
      console.error("isMaximized error:", e);
    }
  }

  document.querySelector<HTMLElement>(".titlebar")?.addEventListener("mousedown", (e) => {
    if (e.buttons !== 1 || (e.target as HTMLElement | null)?.closest("button, input, select, textarea, a")) {
      return;
    }
    if (e.detail === 2) void appWindow.toggleMaximize().then(syncMaximizeIcon);
    else void appWindow.startDragging();
  });

  $("win-minimize")?.addEventListener("click", () => void appWindow.minimize());
  maxBtn?.addEventListener("click", async () => {
    await appWindow.toggleMaximize();
    await syncMaximizeIcon();
  });
  $("win-close")?.addEventListener("click", () => void appWindow.close());
  void syncMaximizeIcon();
  void appWindow.onResized(() => void syncMaximizeIcon());

  const menuGroups = Array.from(document.querySelectorAll<HTMLElement>(".menu-group"));
  const setMenuOpen = (group: HTMLElement, state: boolean) => {
    group.querySelector(".menu-btn")?.setAttribute("aria-expanded", String(state));
    const dropdown = group.querySelector<HTMLElement>(".menu-dropdown");
    if (dropdown) dropdown.hidden = !state;
  };
  const closeAllMenus = () => menuGroups.forEach((g) => setMenuOpen(g, false));
  const openMenu = (group: HTMLElement) => {
    closeAllMenus();
    setMenuOpen(group, true);
  };

  menuGroups.forEach((group) => {
    const trigger = group.querySelector<HTMLButtonElement>(".menu-btn");
    trigger?.addEventListener("click", (e) => {
      e.stopPropagation();
      if (trigger.getAttribute("aria-expanded") === "true") closeAllMenus();
      else openMenu(group);
    });
    trigger?.addEventListener("mouseenter", () => {
      if (menuGroups.some((g) => g.querySelector(".menu-btn")?.getAttribute("aria-expanded") === "true")) {
        openMenu(group);
      }
    });
  });

  document.addEventListener("click", (e) => {
    if (!(e.target as HTMLElement | null)?.closest(".menu-group")) closeAllMenus();
  });
  document.addEventListener("keydown", (e) => e.key === "Escape" && closeAllMenus());

  $("action-open-file")?.addEventListener("click", () => {
    closeAllMenus();
    void callbacks.onOpenFile();
  });
  $("action-open-folder")?.addEventListener("click", () => {
    closeAllMenus();
    void callbacks.onOpenFolder();
  });
  $("action-split-pdf")?.addEventListener("click", () => {
    closeAllMenus();
    callbacks.onSplitPdf();
  });
  $("action-export")?.addEventListener("click", () => {
    closeAllMenus();
    callbacks.onExport();
  });

  const viewReadBtn = $<HTMLButtonElement>("action-view-read");
  const viewIndexBtn = $<HTMLButtonElement>("action-view-index");
  const setReadMode = (read: boolean) => {
    closeAllMenus();
    document.body.classList.toggle("view-read", read);
    viewReadBtn?.classList.toggle("active", read);
    viewIndexBtn?.classList.toggle("active", !read);
  };
  viewReadBtn?.addEventListener("click", () => setReadMode(true));
  viewIndexBtn?.addEventListener("click", () => setReadMode(false));
}