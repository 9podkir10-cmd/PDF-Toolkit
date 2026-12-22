import { invoke } from "@tauri-apps/api/core";
import { $, appState } from "../state";
import type { DocumentSearchResult, SearchMatch, WordInfo } from "../types";

export interface ViewerController {
  openPdf: (path: string) => Promise<void>;
  search: (query: string) => Promise<void>;
  showSearchResult: (results: DocumentSearchResult[], activeIndex: number) => Promise<void>;
  clearHighlights: () => void;
}

interface WordEntry {
  span: HTMLSpanElement;
  word: WordInfo;
  sentenceId: number;
}

interface PagePayload {
  image_base64: string;
  words: WordInfo[];
}

interface RegionDto {
  page: number;
  x: number;
  y: number;
  w: number;
  h: number;
}

const GOLDEN_RATIO = 0.618033988749895;

export function initViewer(): ViewerController {
  const pdfImage = $<HTMLImageElement>("pdf-image")!;
  const pdfContainer = $<HTMLDivElement>("pdf-container")!;
  const pageInput = $<HTMLInputElement>("page-input")!;
  const pageNumberLabel = $<HTMLSpanElement>("page-number")!;

  let textLayer = pdfContainer.querySelector<HTMLDivElement>(".text-layer");
  if (!textLayer) {
    textLayer = document.createElement("div");
    textLayer.className = "text-layer";
    pdfContainer.appendChild(textLayer);
  }

  let renderToken = 0;
  let baseWidth = 0;
  let baseHeight = 0;
  let wordEntries: WordEntry[] = [];
  let dragMode: "none" | "word" | "sentence" = "none";
  let anchorIndex = -1;

  const viewerScroll = pdfContainer.parentElement as HTMLDivElement | null;
  const toolPanBtn = $<HTMLButtonElement>("tool-pan");
  const toolSelectBtn = $<HTMLButtonElement>("tool-select");
  const prevPageBtn = $<HTMLButtonElement>("prev-page");
  const nextPageBtn = $<HTMLButtonElement>("next-page");

  let activeTool: "select" | "pan" = "select";
  let isPanning = false;
  let panStartX = 0;
  let panStartY = 0;
  let panScrollLeft = 0;
  let panScrollTop = 0;

  // --- Zone drawing & lock ---
  let zonesLocked = false;
  let drawStart: { x: number; y: number } | null = null;

  const toolLockBtn = $<HTMLButtonElement>("tool-lock");
  const toolZoneAddBtn = $<HTMLButtonElement>("tool-zone-add");

  const rubberBand = document.createElement("div");
  Object.assign(rubberBand.style, {
    position: "absolute",
    zIndex: "4",
    display: "none",
    pointerEvents: "none",
    border: "2px dashed red",
    background: "rgba(255, 0, 0, 0.2)",
  });
  pdfContainer.appendChild(rubberBand);

  const isIndexMode = () =>
    (appState as { mode?: string }).mode === "index";

  const canDrawZone = () =>
    isIndexMode() &&
    activeTool === "select" &&
    !zonesLocked &&
    Boolean(appState.currentPdfPath);

  function syncViewerCursor() {
    if (canDrawZone()) {
      pdfContainer.style.cursor = "crosshair";
      textLayer!.style.pointerEvents = "none";
    } else {
      pdfContainer.style.cursor = "";
      textLayer!.style.pointerEvents = activeTool === "select" ? "auto" : "none";
    }
  }

  function setTool(tool: "select" | "pan") {
    activeTool = tool;
    isPanning = false;
    toolPanBtn?.classList.toggle("active", tool === "pan");
    toolSelectBtn?.classList.toggle("active", tool === "select");
    viewerScroll?.classList.toggle("mode-pan", tool === "pan");
    viewerScroll?.classList.remove("dragging");
    if (tool === "pan") {
      dragMode = "none";
      anchorIndex = -1;
      window.getSelection()?.removeAllRanges();
    }
    syncViewerCursor();
  }

  toolPanBtn?.addEventListener("click", () => setTool("pan"));
  toolSelectBtn?.addEventListener("click", () => setTool("select"));

  viewerScroll?.addEventListener("mousedown", (e) => {
    if (activeTool !== "pan" || e.button !== 0) return;
    e.preventDefault();
    isPanning = true;
    panStartX = e.clientX;
    panStartY = e.clientY;
    panScrollLeft = viewerScroll.scrollLeft;
    panScrollTop = viewerScroll.scrollTop;
    viewerScroll.classList.add("dragging");
  });

  window.addEventListener("mousemove", (e) => {
    if (!isPanning || !viewerScroll) return;
    viewerScroll.scrollLeft = panScrollLeft - (e.clientX - panStartX);
    viewerScroll.scrollTop = panScrollTop - (e.clientY - panStartY);
  });

  window.addEventListener("mouseup", () => {
    if (!isPanning) return;
    isPanning = false;
    viewerScroll?.classList.remove("dragging");
  });

  function zoneColor(index: number): { stroke: string; fill: string } {
    const hue = ((index * GOLDEN_RATIO + 0.5) % 1.0) * 360;
    return {
      stroke: `hsl(${hue.toFixed(1)}, 80%, 50%)`,
      fill: `hsla(${hue.toFixed(1)}, 80%, 50%, 0.16)`,
    };
  }

  function renderZones(regions: RegionDto[]) {
    pdfContainer.querySelectorAll(".zone-box").forEach((el) => el.remove());
    if (baseWidth <= 0 || baseHeight <= 0) return;
    const z = appState.zoomFactor;

    regions.forEach((r, idx) => {
      const pxX = r.x * baseWidth;
      const pxY = r.y * baseHeight;
      const pxW = r.w * baseWidth;
      const pxH = r.h * baseHeight;
      const { stroke, fill } = zoneColor(idx);

      const box = document.createElement("div");
      box.className = zonesLocked ? "zone-box locked" : "zone-box";
      Object.assign(box.dataset, {
        x: String(pxX),
        y: String(pxY),
        w: String(pxW),
        h: String(pxH),
      });
      Object.assign(box.style, {
        left: `${pxX * z}px`,
        top: `${pxY * z}px`,
        width: `${pxW * z}px`,
        height: `${pxH * z}px`,
        borderColor: stroke,
        backgroundColor: fill,
      });

      const badge = document.createElement("span");
      badge.className = "zone-badge";
      badge.style.backgroundColor = stroke;
      badge.textContent = `{zone${idx}}`;
      box.appendChild(badge);
      pdfContainer.appendChild(box);
    });
  }

  async function refreshPageZones() {
    try {
      const regions = await invoke<RegionDto[]>("index_get_zones_for_page", {
        pageNum: appState.currentPage + 1,
      });
      renderZones(regions);
    } catch (e) {
      console.error(`Failed to load page zones: ${e}`);
    }
  }

  window.addEventListener("zones-refresh", () => {
    void refreshPageZones();
  });

  toolLockBtn?.addEventListener("click", () => {
    zonesLocked = !zonesLocked;
    toolLockBtn.classList.toggle("active", zonesLocked);
    toolLockBtn.setAttribute("aria-pressed", String(zonesLocked));
    void invoke("index_set_locked", { locked: zonesLocked }).catch((e) =>
      console.error(`Lock toggle error: ${e}`),
    );
    pdfContainer.querySelectorAll(".zone-box").forEach((el) => {
      el.classList.toggle("locked", zonesLocked);
    });
    syncViewerCursor();
  });

  toolZoneAddBtn?.addEventListener("click", () => {
    if (!isIndexMode()) {
      document.getElementById("action-view-index")?.click();
    }
    toolSelectBtn?.click();
  });

  window.addEventListener("app-mode-changed", syncViewerCursor);

  window.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.code === "KeyL") {
      e.preventDefault();
      toolLockBtn?.click();
    }
  });

  function toUnscaledCoords(clientX: number, clientY: number) {
    const rect = pdfContainer.getBoundingClientRect();
    const scaleX = baseWidth > 0 ? rect.width / baseWidth : appState.zoomFactor || 1;
    const scaleY = baseHeight > 0 ? rect.height / baseHeight : appState.zoomFactor || 1;
    return {
      x: Math.max(0, (clientX - rect.left) / scaleX),
      y: Math.max(0, (clientY - rect.top) / scaleY),
    };
  }

  pdfContainer.addEventListener(
    "mousedown",
    (e) => {
      if (!canDrawZone() || e.button !== 0) return;
      e.preventDefault();
      e.stopPropagation();
      drawStart = toUnscaledCoords(e.clientX, e.clientY);
      const z = appState.zoomFactor;
      Object.assign(rubberBand.style, {
        display: "block",
        left: `${drawStart.x * z}px`,
        top: `${drawStart.y * z}px`,
        width: "0px",
        height: "0px",
      });
    },
    { capture: true },
  );

  window.addEventListener("mousemove", (e) => {
    if (!drawStart) return;
    const curr = toUnscaledCoords(e.clientX, e.clientY);
    const x = Math.min(drawStart.x, curr.x);
    const y = Math.min(drawStart.y, curr.y);
    const w = Math.abs(curr.x - drawStart.x);
    const h = Math.abs(curr.y - drawStart.y);
    const z = appState.zoomFactor;
    Object.assign(rubberBand.style, {
      left: `${x * z}px`,
      top: `${y * z}px`,
      width: `${w * z}px`,
      height: `${h * z}px`,
    });
  });

  window.addEventListener("mouseup", async (e) => {
    if (!drawStart) return;
    const start = drawStart;
    drawStart = null;
    rubberBand.style.display = "none";
    if (baseWidth <= 0 || baseHeight <= 0) return;

    const end = toUnscaledCoords(e.clientX, e.clientY);
    const pxX = Math.min(start.x, end.x);
    const pxY = Math.min(start.y, end.y);
    const pxW = Math.abs(end.x - start.x);
    const pxH = Math.abs(end.y - start.y);
    if (pxW <= 5 || pxH <= 5) return;

    const region: RegionDto = {
      page: appState.currentPage + 1,
      x: pxX / baseWidth,
      y: pxY / baseHeight,
      w: pxW / baseWidth,
      h: pxH / baseHeight,
    };

    try {
      const count = await invoke<number>("index_add_zone", { region });
      await refreshPageZones();
      window.dispatchEvent(new CustomEvent("zones-changed", { detail: { count } }));
    } catch (err) {
      console.error(`Add zone error: ${err}`);
    }
  });

  function buildWordEntries(spans: HTMLSpanElement[], words: WordInfo[]): WordEntry[] {
    const entries: WordEntry[] = [];
    let sentenceId = 0;
    for (let i = 0; i < words.length; i++) {
      const w = words[i];
      entries.push({ span: spans[i], word: w, sentenceId });
      const trimmed = w.text.trimEnd();
      const endsSentence = /[.!?…]["»”')\]]*$/.test(trimmed);
      const next = words[i + 1];
      const bigVerticalJump =
        next !== undefined &&
        Math.abs(next.bbox.y0 - w.bbox.y0) > Math.max(w.bbox.y1 - w.bbox.y0, 8) * 2.2;
      if (endsSentence || bigVerticalJump) {
        sentenceId++;
      }
    }
    return entries;
  }

  function findClosestWordIndex(clientX: number, clientY: number): number {
    if (!wordEntries.length) return -1;
    const rect = textLayer!.getBoundingClientRect();
    const x = (clientX - rect.left) / appState.zoomFactor;
    const y = (clientY - rect.top) / appState.zoomFactor;
    let bestIdx = 0;
    let bestScore = Number.POSITIVE_INFINITY;
    for (let i = 0; i < wordEntries.length; i++) {
      const { x0, y0, x1, y1 } = wordEntries[i].word.bbox;
      const dx = x < x0 ? x0 - x : x > x1 ? x - x1 : 0;
      const dy = y < y0 ? y0 - y : y > y1 ? y - y1 : 0;
      const score = dy * 4 + dx;
      if (score < bestScore) {
        bestScore = score;
        bestIdx = i;
      }
    }
    return bestIdx;
  }

  function selectWordRange(fromIdx: number, toIdx: number) {
    if (fromIdx < 0 || toIdx < 0 || !wordEntries.length) return;
    let start = Math.min(fromIdx, toIdx);
    let end = Math.max(fromIdx, toIdx);
    if (dragMode === "sentence") {
      const startSentence = wordEntries[start].sentenceId;
      const endSentence = wordEntries[end].sentenceId;
      while (start > 0 && wordEntries[start - 1].sentenceId === startSentence) {
        start--;
      }
      while (
        end < wordEntries.length - 1 &&
        wordEntries[end + 1].sentenceId === endSentence
      ) {
        end++;
      }
    }
    const firstNode = wordEntries[start].span.firstChild;
    const lastNode = wordEntries[end].span.firstChild;
    if (!firstNode || !lastNode) return;
    const range = document.createRange();
    range.setStart(firstNode, 0);
    range.setEnd(lastNode, lastNode.textContent?.length ?? 0);
    const sel = window.getSelection();
    if (!sel) return;
    sel.removeAllRanges();
    sel.addRange(range);
  }

  textLayer.addEventListener("mousedown", (e) => {
    if (activeTool !== "select" || e.button !== 0) return;
    if (e.detail === 2 || e.detail === 3) {
      const idx = findClosestWordIndex(e.clientX, e.clientY);
      if (idx === -1) return;
      e.preventDefault();
      dragMode = e.detail === 2 ? "word" : "sentence";
      anchorIndex = idx;
      selectWordRange(anchorIndex, idx);
    } else {
      dragMode = "none";
      anchorIndex = -1;
    }
  });

  window.addEventListener("mousemove", (e) => {
    if (dragMode === "none" || anchorIndex === -1) return;
    const idx = findClosestWordIndex(e.clientX, e.clientY);
    if (idx !== -1) {
      selectWordRange(anchorIndex, idx);
    }
  });

  window.addEventListener("mouseup", () => {
    dragMode = "none";
  });

  const clearHighlights = () => {
    pdfContainer.querySelectorAll(".search-highlight").forEach((el) => el.remove());
  };

  function applyZoom() {
    const z = appState.zoomFactor;
    if (baseWidth > 0 && baseHeight > 0) {
      pdfContainer.style.width = `${baseWidth * z}px`;
      pdfContainer.style.height = `${baseHeight * z}px`;
      pdfImage.style.transformOrigin = "top left";
      pdfImage.style.transform = `scale(${z})`;
      textLayer!.style.transformOrigin = "top left";
      textLayer!.style.transform = `scale(${z})`;
    }
    pdfContainer
      .querySelectorAll<HTMLElement>(".search-highlight, .zone-box")
      .forEach((h) => {
        const { x = "0", y = "0", w = "0", h: bh = "0" } = h.dataset;
        Object.assign(h.style, {
          left: `${parseFloat(x) * z}px`,
          top: `${parseFloat(y) * z}px`,
          width: `${parseFloat(w) * z}px`,
          height: `${parseFloat(bh) * z}px`,
        });
      });
  }

  function updatePageControls() {
    const total = appState.totalPages;
    const current = appState.currentPage;
    pageInput.value = total === 0 ? "0" : String(current + 1);
    pageNumberLabel.textContent = `/ ${total}`;
    if (prevPageBtn) prevPageBtn.disabled = total === 0 || current <= 0;
    if (nextPageBtn) nextPageBtn.disabled = total === 0 || current >= total - 1;
  }

  function loadImageSrc(src: string): Promise<void> {
    return new Promise((resolve, reject) => {
      pdfImage.onload = () => resolve();
      pdfImage.onerror = (err) => reject(err);
      pdfImage.src = src;
    });
  }

  function populateTextLayer(words: WordInfo[]) {
    wordEntries = [];
    dragMode = "none";
    anchorIndex = -1;
    textLayer!.innerHTML = "";
    const spans: HTMLSpanElement[] = [];
    const frag = document.createDocumentFragment();
    for (const word of words) {
      const span = document.createElement("span");
      span.textContent = `${word.text} `;
      const w = Math.max(1, word.bbox.x1 - word.bbox.x0);
      const h = Math.max(1, word.bbox.y1 - word.bbox.y0);
      Object.assign(span.style, {
        left: `${word.bbox.x0}px`,
        top: `${word.bbox.y0}px`,
        width: `${w}px`,
        height: `${h}px`,
        fontSize: `${h * 0.85}px`,
        lineHeight: `${h}px`,
      });
      spans.push(span);
      frag.appendChild(span);
    }
    textLayer!.appendChild(frag);
    wordEntries = buildWordEntries(spans, words);
  }

  async function renderCurrentPage(fitToWidth = false) {
    if (!appState.totalPages || !appState.currentPdfPath) return;
    const token = ++renderToken;
    const path = appState.currentPdfPath;
    const pageIndex = appState.currentPage;
    try {
      updatePageControls();
      const payload = await invoke<PagePayload>("load_page", {
        path,
        pageIndex,
      });
      if (token !== renderToken) return;
      await loadImageSrc(`data:image/png;base64,${payload.image_base64}`);
      if (token !== renderToken) return;
      baseWidth = pdfImage.naturalWidth;
      baseHeight = pdfImage.naturalHeight;
      pdfImage.style.width = `${baseWidth}px`;
      pdfImage.style.height = `${baseHeight}px`;
      textLayer!.style.width = `${baseWidth}px`;
      textLayer!.style.height = `${baseHeight}px`;
      if (fitToWidth) {
        const viewerScrollEl = pdfContainer.parentElement;
        if (viewerScrollEl && baseWidth > 0) {
          const available = Math.max(200, viewerScrollEl.clientWidth - 32);
          appState.zoomFactor = Math.min(1.0, Number((available / baseWidth).toFixed(2)));
        } else {
          appState.zoomFactor = 1.0;
        }
      }
      clearHighlights();
      populateTextLayer(payload.words);
      applyZoom();
      void refreshPageZones();
    } catch (e) {
      console.error(`Render error: ${e}`);
    }
  }

  async function openPdf(path: string) {
    try {
      appState.totalPages = await invoke<number>("open_pdf", { path });
      appState.currentPdfPath = path;
      appState.currentPage = 0;
      if (isIndexMode()) {
        try {
          await invoke("index_open_file", { path });
        } catch (e) {
          console.error(`index_open_file error: ${e}`);
        }
      }
      await renderCurrentPage(true);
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
        Object.assign(el.dataset, {
          x: String(x),
          y: String(y),
          w: String(width),
          h: String(height),
        });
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

  async function showSearchResult(results: DocumentSearchResult[], activeIndex: number) {
    const target = results[activeIndex];
    if (!target) {
      clearHighlights();
      return;
    }
    if (appState.currentPdfPath !== target.file_path) {
      appState.totalPages = await invoke<number>("open_pdf", { path: target.file_path });
      appState.currentPdfPath = target.file_path;
      appState.currentPage = target.page_num;
      if (isIndexMode()) {
        try {
          await invoke("index_open_file", { path: target.file_path });
        } catch (e) {
          console.error(`index_open_file error: ${e}`);
        }
      }
      await renderCurrentPage(true);
    } else if (appState.currentPage !== target.page_num) {
      appState.currentPage = target.page_num;
      await renderCurrentPage();
    } else {
      clearHighlights();
    }
    const z = appState.zoomFactor;
    results.forEach((item, idx) => {
      if (item.file_path !== appState.currentPdfPath || item.page_num !== appState.currentPage) {
        return;
      }
      const [x0, y0, x1, y1] = item.bbox;
      const width = Math.max(1, x1 - x0);
      const height = Math.max(1, y1 - y0);
      const el = document.createElement("div");
      el.className = idx === activeIndex ? "search-highlight active" : "search-highlight";
      Object.assign(el.dataset, {
        x: String(x0),
        y: String(y0),
        w: String(width),
        h: String(height),
      });
      Object.assign(el.style, {
        left: `${x0 * z}px`,
        top: `${y0 * z}px`,
        width: `${width * z}px`,
        height: `${height * z}px`,
      });
      pdfContainer.appendChild(el);
    });
  }

  prevPageBtn?.addEventListener("click", async () => {
    if (appState.currentPage > 0) {
      appState.currentPage--;
      await renderCurrentPage();
    }
  });

  nextPageBtn?.addEventListener("click", async () => {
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
    appState.zoomFactor = Number((appState.zoomFactor + 0.15).toFixed(2));
    applyZoom();
  });

  $("zoom-out")?.addEventListener("click", () => {
    if (appState.zoomFactor > 0.2) {
      appState.zoomFactor = Math.max(0.2, Number((appState.zoomFactor - 0.15).toFixed(2)));
      applyZoom();
    }
  });

  $("fit-height")?.addEventListener("click", () => {
    const viewerScrollEl = pdfContainer.parentElement;
    if (!viewerScrollEl || baseHeight <= 0) return;
    const available = Math.max(200, viewerScrollEl.clientHeight - 32);
    appState.zoomFactor = Math.max(0.1, Number((available / baseHeight).toFixed(2)));
    applyZoom();
  });

  $("fit-width")?.addEventListener("click", () => {
    const viewerScrollEl = pdfContainer.parentElement;
    if (!viewerScrollEl || baseWidth <= 0) return;
    const available = Math.max(200, viewerScrollEl.clientWidth - 32);
    appState.zoomFactor = Math.max(0.1, Number((available / baseWidth).toFixed(2)));
    applyZoom();
  });

  viewerScroll?.addEventListener(
    "wheel",
    (e) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const factor = e.deltaY < 0 ? 1.25 : 0.8;
      const next = appState.zoomFactor * factor;
      appState.zoomFactor = Math.min(10.0, Math.max(0.1, Number(next.toFixed(3))));
      applyZoom();
    },
    { passive: false },
  );

  window.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;

    const target = e.target as HTMLElement | null;
    if (
      target &&
      (target.tagName === "INPUT" ||
        target.tagName === "TEXTAREA" ||
        target.tagName === "SELECT" ||
        target.isContentEditable)
    ) {
      return;
    }

    switch (e.code) {
      case "KeyF":
        e.preventDefault();
        $("fit-height")?.click();
        break;
      case "KeyW":
        e.preventDefault();
        $("fit-width")?.click();
        break;
      case "KeyH":
        e.preventDefault();
        $("tool-pan")?.click();
        break;
      case "KeyS":
        e.preventDefault();
        $("tool-select")?.click();
        break;
      case "ArrowLeft":
        if (appState.currentPage > 0) {
          e.preventDefault();
          prevPageBtn?.click();
        }
        break;
      case "ArrowRight":
        if (appState.currentPage < appState.totalPages - 1) {
          e.preventDefault();
          nextPageBtn?.click();
        }
        break;
    }
  });

  syncViewerCursor();

  return { openPdf, search, showSearchResult, clearHighlights };
}