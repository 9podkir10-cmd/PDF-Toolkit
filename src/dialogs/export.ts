import { invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";

import { $ } from "../state";

export interface ExportDialogController {
  openDialog: (defaultPath?: string) => void;
}

export function initExportDialog(): ExportDialogController {
  const dialog = $<HTMLDialogElement>("modal-export");
  const input = $<HTMLInputElement>("export-input")!;
  const output = $<HTMLInputElement>("export-output")!;
  const formatSelect = $<HTMLSelectElement>("export-format")!;
  const columnsInput = $<HTMLInputElement>("export-columns")!;
  const status = $<HTMLParagraphElement>("export-status")!;
  const submit = $<HTMLButtonElement>("export-submit")!;

  const setStatus = (text: string, kind: "ok" | "error" | "info") => {
    status.hidden = false;
    status.className = kind === "info" ? "dialog-status" : `dialog-status ${kind}`;
    status.textContent = text;
  };

  $("export-close")?.addEventListener("click", () => dialog?.close());
  $("export-cancel")?.addEventListener("click", () => dialog?.close());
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

  bindBrowse("export-browse-file", input, false);
  bindBrowse("export-browse-folder", input, true);
  bindBrowse("export-browse-output", output, true);

  submit.addEventListener("click", async () => {
    const inputPath = input.value.trim();
    if (!inputPath) return;

    submit.disabled = true;
    setStatus("Exporting metadata...", "info");
    try {
      const msg = await invoke<string>("run_export", {
        inputPath,
        outputPath: output.value.trim() || null,
        format: formatSelect.value,
        columns: columnsInput.value.trim() || null,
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
