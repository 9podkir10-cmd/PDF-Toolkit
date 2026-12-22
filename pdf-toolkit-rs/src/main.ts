import "./styles.css";
import { invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";
import { appState, setSource, setMode, setNormalizedPath } from "./state";
import type { DedupResult } from "./types";
import { initTitleBar } from "./bars/titleBar";
import { initActivityBar } from "./bars/activityBar";
import { initPrimarySidebar } from "./bars/primarySidebar";
import { initRightSidebar } from "./bars/rightSidebar";
import { initSplitDialog } from "./dialogs/split";
import { initExportDialog } from "./dialogs/export";
import { initViewer } from "./pages/viewer";
import { initSettingsPage } from "./pages/config";

window.addEventListener("DOMContentLoaded", () => {
  const viewer = initViewer();
  const settingsPage = initSettingsPage();
  const splitDialog = initSplitDialog();
  const exportDialog = initExportDialog();

  document.getElementById("nav-settings")?.addEventListener("click", () => settingsPage.show());
  document.getElementById("nav-explorer")?.addEventListener("click", () => settingsPage.hide());

  // 1. При выборе файла вызываем setSource("file", ...)
  async function browseAndOpenPdf() {
    const selected = await open({
      multiple: false,
      directory: false,
      filters: [{ name: "PDF Documents", extensions: ["pdf"] }],
    });
    if (typeof selected === "string") {
      setSource("file", selected);
      settingsPage.hide();
      await viewer.openPdf(selected);
    }
  }

  const primarySidebar = initPrimarySidebar({
    onOpenFile: browseAndOpenPdf,
    onOpenFolder: pickFolderAndDedup,
    // 3. При обновлении используем appState.originalPath
    onRefresh: () => {
      if (appState.originalPath) return runDedupFor(appState.originalPath, "Refresh");
    },
    onSelectPdf: viewer.openPdf,
  });

  // 2. Внутри runDedupFor вызываем setNormalizedPath и сбрасываем isNormalizing в catch
  async function runDedupFor(dir: string, label = "Deduplication") {
    try {
      const result = await invoke<DedupResult>("run_dedup", { inputPath: dir });
      appState.lastSourceDir = result.structure.source_dir;
      setNormalizedPath(result.structure.source_dir);
      primarySidebar.renderRecords(result);
    } catch (e) {
      appState.isNormalizing = false;
      alert(`${label} error: ${e}`);
    }
  }

  // 1. При выборе папки вызываем setSource("folder", ...)
  async function pickFolderAndDedup() {
    const selected = await open({ directory: true, multiple: false });
    if (typeof selected === "string") {
      setSource("folder", selected);
      await runDedupFor(selected);
    }
  }

  // 2. Переключение режимов (read / index) через setMode
  const viewReadBtn = document.getElementById("action-view-read");
  const viewIndexBtn = document.getElementById("action-view-index");

  viewReadBtn?.addEventListener("click", () => {
    setMode("read", (dir) => void runDedupFor(dir));
    document.body.classList.add("view-read");
    viewReadBtn?.classList.add("active");
    viewIndexBtn?.classList.remove("active");
  });

  viewIndexBtn?.addEventListener("click", () => {
    setMode("index", (dir) => void runDedupFor(dir));
    document.body.classList.remove("view-read");
    viewIndexBtn?.classList.add("active");
    viewReadBtn?.classList.remove("active");
  });

  // 3. Передаем appState.originalPath в диалоги Split и Export
  initTitleBar({
    onOpenFile: browseAndOpenPdf,
    onOpenFolder: pickFolderAndDedup,
    onSplitPdf: () => splitDialog.openDialog(appState.originalPath || appState.lastSourceDir),
    onExport: () => exportDialog.openDialog(appState.originalPath || appState.lastSourceDir),
  });
  
  const rightSidebar = initRightSidebar({
    onSelectResult: (results, index) => {
      settingsPage.hide();
      void viewer.showSearchResult(results, index);
    },
    onClearSearch: viewer.clearHighlights,
  });

  window.addEventListener(
    "keydown",
    (e) => {
      const isFind = (e.ctrlKey || e.metaKey) && e.code === "KeyF";
      if (!isFind) return;
      const sidebarEl = document.querySelector<HTMLElement>(".right-sidebar");
      if (!sidebarEl || getComputedStyle(sidebarEl).display === "none") return;
      e.preventDefault();
      e.stopPropagation();
      const raw = window.getSelection()?.toString() ?? "";
      const selected = raw.trim().replace(/\s+/g, " ");
      rightSidebar.focusSearch(selected);
    },
    { capture: true },
  );
});