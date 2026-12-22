import { $ } from "../state";
import type { DedupResult, ManifestFileRecord } from "../types";

export interface PrimarySidebarCallbacks {
  onOpenFile: () => void | Promise<void>;
  onOpenFolder: () => void | Promise<void>;
  onRefresh: () => void | Promise<void>;
  onSelectPdf: (path: string) => void | Promise<void>;
}

export interface PrimarySidebarController {
  renderRecords: (result: DedupResult) => void;
}

export function initPrimarySidebar(callbacks: PrimarySidebarCallbacks): PrimarySidebarController {
  const explorerContent = $<HTMLDivElement>("explorer-content");
  const rootToggle = $<HTMLButtonElement>("explorer-root-toggle");
  const rootLabel = $<HTMLSpanElement>("explorer-root-label");

  rootToggle?.addEventListener("click", () => {
    const expanded = rootToggle.getAttribute("aria-expanded") !== "false";
    rootToggle.setAttribute("aria-expanded", String(!expanded));
    if (explorerContent) explorerContent.hidden = expanded;
  });

  $("exp-open-file")?.addEventListener("click", () => void callbacks.onOpenFile());
  $("exp-open-folder")?.addEventListener("click", () => void callbacks.onOpenFolder());
  $("exp-refresh")?.addEventListener("click", () => void callbacks.onRefresh());
  $("exp-collapse")?.addEventListener("click", () =>
    explorerContent?.querySelectorAll<HTMLButtonElement>(".tree-folder").forEach((folder) => {
      folder.setAttribute("aria-expanded", "false");
      if (folder.nextElementSibling) (folder.nextElementSibling as HTMLElement).hidden = true;
    })
  );

  function createFileRow(rec: ManifestFileRecord, isDup: boolean): HTMLDivElement {
    const row = document.createElement("div");
    row.className = isDup ? "tree-item is-dup" : "tree-item";
    row.title = rec.original_path;
    row.innerHTML =
      `<svg class="tree-file-icon" viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true">` +
      `<path d="M9.5 1.5H4a1 1 0 0 0-1 1v11a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1V5L9.5 1.5z"/><path d="M9.5 1.5V5H13"/></svg>` +
      `<span class="tree-name"></span><span class="tree-badge">${isDup ? "D" : "U"}</span>`;
    row.querySelector(".tree-name")!.textContent = rec.filename;
    row.addEventListener("click", async () => {
      explorerContent?.querySelectorAll(".tree-item").forEach((el) => el.classList.remove("selected"));
      row.classList.add("selected");
      await callbacks.onSelectPdf(rec.original_path);
    });
    return row;
  }

  function createTreeGroup(label: string, records: ManifestFileRecord[], isDup: boolean) {
    if (!explorerContent || !records.length) return;
    const folder = document.createElement("button");
    folder.type = "button";
    folder.className = "tree-item tree-folder";
    Object.assign(folder.style, { width: "100%", background: "transparent", border: "none", textAlign: "left" });
    folder.setAttribute("aria-expanded", "true");
    folder.innerHTML =
      `<svg class="tree-chevron" viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.4" aria-hidden="true"><path d="M4.5 6l3.5 3.5L11.5 6"/></svg>` +
      `<span class="tree-name">${label} (${records.length})</span>`;

    const children = document.createElement("div");
    children.className = "tree-children";
    records.forEach((rec) => children.appendChild(createFileRow(rec, isDup)));

    folder.addEventListener("click", () => {
      const expanded = folder.getAttribute("aria-expanded") === "true";
      folder.setAttribute("aria-expanded", String(!expanded));
      children.hidden = expanded;
    });
    explorerContent.append(folder, children);
  }

  return {
    renderRecords(result: DedupResult) {
      if (!explorerContent) return;
      const folderName = result.structure.source_dir.split(/[/\\]/).filter(Boolean).pop();
      if (rootLabel && folderName) rootLabel.textContent = folderName;
      rootToggle?.setAttribute("aria-expanded", "true");
      explorerContent.hidden = false;
      explorerContent.innerHTML = "";
      createTreeGroup("unique", Object.values(result.unique), false);
      createTreeGroup("duplicates", Object.values(result.duplicates), true);
    },
  };
}