import { $ } from "../state";

export interface RightSidebarCallbacks {
  onSearch: (query: string) => void | Promise<void>;
  onClearSearch: () => void;
}

export function initRightSidebar(callbacks: RightSidebarCallbacks): void {
  const searchQueryInput = $<HTMLInputElement>("search-query");
  if (!searchQueryInput) return;

  searchQueryInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") void callbacks.onSearch(searchQueryInput.value.trim());
  });

  $("search-clear")?.addEventListener("click", () => {
    searchQueryInput.value = "";
    callbacks.onClearSearch();
  });
}