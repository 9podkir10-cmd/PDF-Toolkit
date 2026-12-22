import { invoke } from "@tauri-apps/api/core";
import { $, appState } from "../state";
import type { SearchMatch } from "../types";

export interface ViewerController {
  openPdf: (path: string) => Promise<void>;
  search: (query: string) => Promise<void>;
  clearHighlights: () => void;
}

export function initViewer(): ViewerController {
  const pdfImage = $<HTMLImageElement>("pdf-image")!;
  const pdfContainer = $<HTMLDivElement>("pdf-container")!;
  const pageInput = $<HTMLInputElement>("page-input")!;
  const pageNumberLabel = $<HTMLSpanElement>("page-number")!;

  const clearHighlights = () => {
    pdfContainer.querySelectorAll(".search-highlight").forEach((el) => el.remove());
  };

  function applyZoom() {
    pdfImage.style.transformOrigin = "top left";
    pdfImage.style.transform = `scale(${appState.zoomFactor})`;
    pdfContainer.querySelectorAll<HTMLElement>(".search-highlight").forEach((h) => {
      const { x = "0", y = "0", w = "0", h: bh = "0" } = h.dataset;
      Object.assign(h.style, {
        left: `${parseFloat(x) * appState.zoomFactor}px`,
        top: `${parseFloat(y) * appState.zoomFactor}px`,
        width: `${parseFloat(w) * appState.zoomFactor}px`,
        height: `${parseFloat(bh) * appState.zoomFactor}px`,
      });
    });
  }

  function updatePageControls() {
    pageInput.value = appState.totalPages === 0 ? "0" : String(appState.currentPage + 1);
    pageNumberLabel.textContent = `/ ${appState.totalPages}`;
  }

  async function renderCurrentPage() {
    if (!appState.totalPages || !appState.currentPdfPath) return;
    try {
      updatePageControls();
      const b64 = await invoke<string>("render_page", {
        path: appState.currentPdfPath,
        pageIndex: appState.currentPage,
      });
      pdfImage.src = `data:image/png;base64,${b64}`;
      clearHighlights();
      applyZoom();
    } catch (e) {
      console.error(`Render error: ${e}`);
    }
  }

  async function openPdf(path: string) {
    try {
      appState.totalPages = await invoke<number>("open_pdf", { path });
      appState.currentPdfPath = path;
      appState.currentPage = 0;
      appState.zoomFactor = 1.0;
      await renderCurrentPage();
    } catch (e) {
      alert(`Failed to open PDF: ${e}`);
    }
  }

  async function search(query: string) {
    clearHighlights();
    if (!query || !appState.currentPdfPath) return;
    try {
      const matches = await invoke<SearchMatch[]>("search_pdf", {
        path: appState.currentPdfPath,
        pageIndex: appState.currentPage,
        query,
      });
      matches.forEach(({ x, y, width, height }) => {
        const el = document.createElement("div");
        el.className = "search-highlight";
        Object.assign(el.dataset, { x: String(x), y: String(y), w: String(width), h: String(height) });
        Object.assign(el.style, {
          left: `${x * appState.zoomFactor}px`,
          top: `${y * appState.zoomFactor}px`,
          width: `${width * appState.zoomFactor}px`,
          height: `${height * appState.zoomFactor}px`,
        });
        pdfContainer.appendChild(el);
      });
    } catch (e) {
      alert(`Search error: ${e}`);
    }
  }

  $("prev-page")?.addEventListener("click", async () => {
    if (appState.currentPage > 0) {
      appState.currentPage--;
      await renderCurrentPage();
    }
  });
  $("next-page")?.addEventListener("click", async () => {
    if (appState.currentPage < appState.totalPages - 1) {
      appState.currentPage++;
      await renderCurrentPage();
    }
  });
  pageInput.addEventListener("keydown", async (e) => {
    if (e.key !== "Enter" || !appState.totalPages) return;
    const parsed = parseInt(pageInput.value, 10);
    if (!Number.isNaN(parsed) && parsed >= 1 && parsed <= appState.totalPages) {
      appState.currentPage = parsed - 1;
      await renderCurrentPage();
    } else {
      updatePageControls();
    }
  });

  $("zoom-in")?.addEventListener("click", () => {
    appState.zoomFactor += 0.2;
    applyZoom();
  });
  $("zoom-out")?.addEventListener("click", () => {
    if (appState.zoomFactor > 0.4) {
      appState.zoomFactor = Math.max(0.4, Number((appState.zoomFactor - 0.2).toFixed(2)));
      applyZoom();
    }
  });

  return { openPdf, search, clearHighlights };
}
