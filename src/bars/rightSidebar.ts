import { invoke } from "@tauri-apps/api/core";
import { appState } from "../state";
import type { DocumentSearchResult } from "../types";

export interface RightSidebarCallbacks {
  onSelectResult: (results: DocumentSearchResult[], index: number) => void;
  onClearSearch: () => void;
  onNextPdf?: (nextPath: string | null, isFinished: boolean) => void;
  onZonesUpdated?: () => void;
  getTemplates?: () => TemplateOption[];
}

export interface RightSidebarController {
  focusSearch: (selectedText?: string) => void;
}

interface RecognizedZoneDto {
  region: { page: number; x: number; y: number; w: number; h: number };
  text: string;
  storage_id: string | null;
}

interface ApplyActionPayload {
  next_pdf_path: string | null;
  is_finished: boolean;
}

export interface TemplateOption {
  name: string;
  pattern: string;
  structure: string | null;
}

export function initIndexInspector(callbacks: {
  onZonesUpdated: () => void;
  onNextPdf: (nextPath: string | null, isFinished: boolean) => void;
  getTemplates: () => TemplateOption[];
}) {
  const recognizeBtn = document.getElementById("btn-recognize") as HTMLButtonElement | null;
  const autoCheck = document.getElementById("chk-auto-recognize") as HTMLInputElement | null;
  const deselectBtn = document.getElementById("btn-deselect") as HTMLButtonElement | null;
  const counterEl = document.getElementById("zones-counter");
  const textarea = document.getElementById("recognized-text") as HTMLTextAreaElement | null;
  const templateSelect = document.getElementById("template-select") as HTMLSelectElement | null;
  const filenameInput = document.getElementById("filename-input") as HTMLInputElement | null;
  const applyBtn = document.getElementById("btn-apply") as HTMLButtonElement | null;

  let zoneCount = 0;
  let ocrRunning = false;

  function ensureNoneOption() {
    if (!templateSelect) return;
    const first = templateSelect.options[0];
    if (!first || first.value !== "-1") {
      const noneOpt = document.createElement("option");
      noneOpt.value = "-1";
      noneOpt.textContent = "None";
      templateSelect.insertBefore(noneOpt, templateSelect.firstChild);
    }
  }

  function syncButtons() {
    if (counterEl) {
      counterEl.textContent = `Number of selected zones: ${zoneCount}`;
    }
    if (recognizeBtn) {
      recognizeBtn.disabled = ocrRunning || zoneCount === 0;
    }
    if (applyBtn) {
      applyBtn.disabled = ocrRunning;
    }
  }

  async function runOcr() {
    if (ocrRunning || zoneCount === 0) return;
    ocrRunning = true;
    syncButtons();
    try {
      const results = await invoke<RecognizedZoneDto[]>("index_run_ocr");
      if (textarea) {
        textarea.value = results.map((z, i) => `{zone${i}} ${z.text}`).join("\n");
      }
    } catch (e) {
      alert(`OCR error: ${e}`);
    } finally {
      ocrRunning = false;
      syncButtons();
    }
  }

  async function removeLastZone() {
    try {
      zoneCount = await invoke<number>("index_remove_last_zone");
      syncButtons();
      callbacks.onZonesUpdated();
    } catch (e) {
      console.error(`Remove zone error: ${e}`);
    }
  }

  async function applyAction() {
    if (ocrRunning) return;
    const templates = callbacks.getTemplates();
    const selectedValue = templateSelect?.value ?? "-1";
    const matchedTemplate =
      selectedValue === "-1"
        ? undefined
        : templates.find((t) => t.pattern === selectedValue);

    try {
      const payload = await invoke<ApplyActionPayload>("index_apply_action", {
        currentText: textarea?.value ?? "",
        manualName: filenameInput?.value.trim() ?? "",
        templatePattern: matchedTemplate ? matchedTemplate.pattern : null,
        structurePattern: matchedTemplate?.structure ?? null,
      });
      zoneCount = 0;
      if (textarea) textarea.value = "";
      syncButtons();
      callbacks.onZonesUpdated();
      callbacks.onNextPdf(payload.next_pdf_path, payload.is_finished);
    } catch (e) {
      alert(`Apply error: ${e}`);
    }
  }

  window.addEventListener("zones-changed", (e) => {
    const detail = (e as CustomEvent<{ count: number }>).detail;
    zoneCount = detail?.count ?? 0;
    syncButtons();
    if (autoCheck?.checked && zoneCount > 0) {
      void runOcr();
    }
  });

  recognizeBtn?.addEventListener("click", () => void runOcr());
  deselectBtn?.addEventListener("click", () => void removeLastZone());
  applyBtn?.addEventListener("click", () => void applyAction());

  window.addEventListener("keydown", (e) => {
    const target = e.target as HTMLElement | null;
    const inEditable =
      target &&
      (target.tagName === "INPUT" ||
        target.tagName === "TEXTAREA" ||
        target.tagName === "SELECT" ||
        target.isContentEditable);

    if (e.key === "Escape") {
      e.preventDefault();
      void removeLastZone();
      return;
    }

    if (e.key === "Enter" && !inEditable && !e.ctrlKey && !e.metaKey && !e.altKey) {
      e.preventDefault();
      void applyAction();
    }
  });

  ensureNoneOption();
  syncButtons();
}

export function initRightSidebar(callbacks: RightSidebarCallbacks): RightSidebarController {
  initIndexInspector({
    onZonesUpdated: () => {
      window.dispatchEvent(new CustomEvent("zones-refresh"));
      callbacks.onZonesUpdated?.();
    },
    onNextPdf: (nextPath, isFinished) => {
      callbacks.onNextPdf?.(nextPath, isFinished);
    },
    getTemplates: () => callbacks.getTemplates?.() ?? [],
  });

  const searchBox = document.querySelector<HTMLElement>(".sidebar-search");
  const input = searchBox?.querySelector<HTMLInputElement>(".sidebar-search-input");
  const clearBtn = document.getElementById("search-clear");

  if (!searchBox || !input) {
    return { focusSearch: () => {} };
  }

  let listEl = searchBox.parentElement?.querySelector<HTMLDivElement>(".search-results-list");
  if (!listEl) {
    listEl = document.createElement("div");
    listEl.className = "search-results-list";
    listEl.hidden = true;
    searchBox.parentElement?.insertBefore(listEl, searchBox);
  }

  let results: DocumentSearchResult[] = [];
  let activeIndex = -1;
  let searchToken = 0;

  function renderList() {
    listEl!.innerHTML = "";
    if (!results.length) {
      listEl!.hidden = true;
      return;
    }
    listEl!.hidden = false;

    results.forEach((item, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = idx === activeIndex ? "search-result-item active" : "search-result-item";

      const pageTag = document.createElement("span");
      pageTag.className = "search-result-page";
      pageTag.textContent = `Стр. ${item.page_num + 1}`;

      const snippet = document.createElement("span");
      snippet.className = "search-result-snippet";
      snippet.innerHTML = item.snippet;

      btn.append(pageTag, snippet);
      btn.addEventListener("click", () => {
        activeIndex = idx;
        renderList();
        callbacks.onSelectResult(results, activeIndex);
      });
      listEl!.appendChild(btn);
    });
  }

  async function runSearch(rawQuery: string) {
    const token = ++searchToken;
    const query = rawQuery.trim();
    if (!query || !appState.currentPdfPath) {
      results = [];
      activeIndex = -1;
      renderList();
      callbacks.onClearSearch();
      return;
    }

    try {
      const found = await invoke<DocumentSearchResult[]>("hybrid_search_document", {
        path: appState.currentPdfPath,
        query,
      });
      if (token !== searchToken) return;

      results = found;
      activeIndex = results.length ? 0 : -1;
      renderList();
      if (activeIndex >= 0) {
        callbacks.onSelectResult(results, activeIndex);
      } else {
        callbacks.onClearSearch();
      }
    } catch (e) {
      console.error(`Search error: ${e}`);
    }
  }

  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      void runSearch(input.value);
    }
  });

  clearBtn?.addEventListener("click", () => {
    searchToken++;
    input.value = "";
    results = [];
    activeIndex = -1;
    renderList();
    callbacks.onClearSearch();
    input.focus();
  });

  function focusSearch(selectedText = "") {
    if (selectedText) {
      input!.value = selectedText;
      void runSearch(selectedText);
    }
    input!.focus();
    input!.select();
  }

  return { focusSearch };
}