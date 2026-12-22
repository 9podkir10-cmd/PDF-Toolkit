import "./styles.css";
import { invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";
import { appState } from "./state";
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

  async function browseAndOpenPdf() {
    const selected = await open({
      multiple: false,
      directory: false,
      filters: [{ name: "PDF Documents", extensions: ["pdf"] }],
    });
    if (typeof selected === "string") await viewer.openPdf(selected);
  }

  const primarySidebar = initPrimarySidebar({
    onOpenFile: browseAndOpenPdf,
    onOpenFolder: pickFolderAndDedup,
    onRefresh: () => {
      if (appState.lastSourceDir) return runDedupFor(appState.lastSourceDir, "Refresh");
    },
    onSelectPdf: viewer.openPdf,
  });

  async function runDedupFor(dir: string, label = "Deduplication") {
    try {
      const result = await invoke<DedupResult>("run_dedup", { inputPath: dir });
      appState.lastSourceDir = result.structure.source_dir;
      primarySidebar.renderRecords(result);
    } catch (e) {
      alert(`${label} error: ${e}`);
    }
  }

  async function pickFolderAndDedup() {
    const selected = await open({ directory: true, multiple: false });
    if (typeof selected === "string") await runDedupFor(selected);
  }

  initTitleBar({
    onOpenFile: browseAndOpenPdf,
    onOpenFolder: pickFolderAndDedup,
    onSplitPdf: () => splitDialog.openDialog(appState.currentPdfPath || appState.lastSourceDir),
    onExport: () => exportDialog.openDialog(appState.lastSourceDir || appState.currentPdfPath),
  });

  initActivityBar({
    onStatsClick: pickFolderAndDedup,
  });

  initRightSidebar({
    onSearch: viewer.search,
    onClearSearch: viewer.clearHighlights,
  });
});
