export interface AppState {
  currentPdfPath: string;
  lastSourceDir: string;
  currentPage: number;
  totalPages: number;
  zoomFactor: number;
}

export const appState: AppState = {
  currentPdfPath: "",
  lastSourceDir: "",
  currentPage: 0,
  totalPages: 0,
  zoomFactor: 1.0,
};

export const $ = <T extends HTMLElement>(id: string): T | null =>
  document.getElementById(id) as T | null;