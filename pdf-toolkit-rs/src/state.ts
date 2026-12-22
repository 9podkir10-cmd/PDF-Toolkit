export type SourceType = "file" | "folder" | null;
export type AppMode = "read" | "index";

export interface AppState {
  currentPdfPath: string;
  lastSourceDir: string;
  currentPage: number;
  totalPages: number;
  zoomFactor: number;
  sourceType: SourceType;
  mode: AppMode;
  originalPath: string;
  workingPath: string;
  isNormalizing: boolean;
}

export const $ = <T extends HTMLElement = HTMLElement>(id: string): T | null =>
  document.getElementById(id) as T | null;

export const appState: AppState = {
  currentPdfPath: "",
  lastSourceDir: "",
  currentPage: 0,
  totalPages: 0,
  zoomFactor: 1.0,
  sourceType: null,
  mode: "read",
  originalPath: "",
  workingPath: "",
  isNormalizing: false,
};

export function setSource(type: Exclude<SourceType, null>, path: string) {
  appState.sourceType = type;
  appState.originalPath = path;
  appState.workingPath = path;
  appState.isNormalizing = false;
}

export function setNormalizedPath(normalizedPath: string) {
  if (!appState.originalPath) return;
  appState.workingPath = normalizedPath;
  appState.lastSourceDir = normalizedPath;
  appState.isNormalizing = false;
}

export function setMode(
  mode: AppMode,
  onNormalizationRequired: (originalPath: string) => void,
) {
  appState.mode = mode;
  if (!appState.originalPath) return;

  if (mode === "read") {
    appState.workingPath = appState.originalPath;
    return;
  }

  if (appState.sourceType === "folder") {
    if (appState.workingPath.endsWith("_hardlink") || appState.isNormalizing) {
      return;
    }
    appState.isNormalizing = true;
    onNormalizationRequired(appState.originalPath);
  }
}