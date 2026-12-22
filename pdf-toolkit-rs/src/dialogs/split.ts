import { invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";

import { $ } from "../state";

export interface SplitDialogController {
  openDialog: (defaultPath?: string) => void;
}

export function initSplitDialog(): SplitDialogController {
  const dialog = $<HTMLDialogElement>("modal-split");
  const input = $<HTMLInputElement>("split-input")!;
  const output = $<HTMLInputElement>("split-output")!;
  const method = $<HTMLSelectElement>("split-method")!;
  const pagesGroup = $<HTMLDivElement>("split-pages-group")!;
  const barcodeGroup = $<HTMLDivElement>("split-barcode-group")!;
  const pagesInput = $<HTMLInputElement>("split-pages")!;
  const patchModeSelect = $<HTMLSelectElement>("split-patch-mode")!;
  const status = $<HTMLParagraphElement>("split-status")!;
  const submit = $<HTMLButtonElement>("split-submit")!;

  const setStatus = (text: string, kind: "ok" | "error" | "info") => {
    status.hidden = false;
    status.className = kind === "info" ? "dialog-status" : `dialog-status ${kind}`;
    status.textContent = text;
  };

  const syncMethod = () => {
    const byBarcode = method.value === "barcode";
    pagesGroup.hidden = byBarcode;
    barcodeGroup.hidden = !byBarcode;
    pagesInput.required = !byBarcode;
  };

  method.addEventListener("change", syncMethod);
  syncMethod();

  dialog?.querySelectorAll<HTMLButtonElement>("[data-close-dialog]").forEach((btn) =>
    btn.addEventListener("click", () => dialog.close())
  );
  dialog?.addEventListener("click", (e) => {
    if (e.target === dialog) dialog.close();
  });

  const bindBrowse = (id: string, target: HTMLInputElement, directory: boolean) =>
    $(id)?.addEventListener("click", async () => {
      const selected = await open({
        directory,
        multiple: false,
        filters: directory ? undefined : [{ name: "PDF Documents", extensions: ["pdf"] }],
      });
      if (typeof selected === "string") target.value = selected;
    });

  bindBrowse("split-browse-file", input, false);
  bindBrowse("split-browse-dir", input, true);
  bindBrowse("split-browse-out", output, true);

  $("form-split")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const inputPath = input.value.trim();
    const splitBy = method.value;
    const pages = splitBy === "pages" ? pagesInput.value.trim() : null;
    const patchMode = splitBy === "barcode" ? patchModeSelect.value : null;
    if (!inputPath || (splitBy === "pages" && !pages)) return;

    submit.disabled = true;
    setStatus(
      splitBy === "barcode" ? "Scanning barcodes and splitting PDF..." : "Splitting PDF...",
      "info"
    );
    try {
      const msg = await invoke<string>("run_split", {
        inputPath,
        outputDir: output.value.trim() || null,
        splitBy,
        pages,
        patchMode,
      });
      setStatus(msg, "ok");
    } catch (err) {
      setStatus(String(err), "error");
    } finally {
      submit.disabled = false;
    }
  });

  return {
    openDialog(defaultPath = "") {
      if (!input.value && defaultPath) input.value = defaultPath;
      status.hidden = true;
      dialog?.showModal();
    },
  };
}