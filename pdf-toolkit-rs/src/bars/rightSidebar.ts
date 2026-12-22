import { invoke } from "@tauri-apps/api/core";
import { appState } from "../state";
import type { DocumentSearchResult } from "../types";

export interface RightSidebarCallbacks {
  onSelectResult: (results: DocumentSearchResult[], index: number) => void;
  onClearSearch: () => void;
}

export interface RightSidebarController {
  focusSearch: (selectedText?: string) => void;
}

export function initRightSidebar(callbacks: RightSidebarCallbacks): RightSidebarController {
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
