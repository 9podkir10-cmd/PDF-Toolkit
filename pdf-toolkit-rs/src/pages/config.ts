import { invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";
import { $ } from "../state";

export type OcrLanguage = "rus+eng" | "rus" | "eng";

export interface RenameTemplate {
  name: string;
  pattern: string;
  structure: string | null;
}

export interface AppSettings {
  bert_model_path: string;
  ocr_path: string;
  language: OcrLanguage;
  ocr_storage_enabled: boolean;
  templates: RenameTemplate[];
  selected_template_index: number;
}

export interface SettingsPageController {
  show: () => void;
  hide: () => void;
  getSettings: () => AppSettings;
}

const DEFAULT_SETTINGS: AppSettings = {
  bert_model_path: "",
  ocr_path: "",
  language: "rus+eng",
  ocr_storage_enabled: false,
  templates: [],
  selected_template_index: -1,
};

function findByIds<T extends HTMLElement>(...ids: string[]): T | null {
  for (const id of ids) {
    const el = $<T>(id);
    if (el) return el;
  }
  return null;
}

function syncRenameTemplateSelect(templates: RenameTemplate[]) {
  const select = findByIds<HTMLSelectElement>("template-select", "rename-template");
  if (!select) return;
  const previous = select.value;
  select.innerHTML = "";

  templates.forEach((tpl) => {
    const opt = document.createElement("option");
    opt.value = tpl.pattern;
    opt.textContent = tpl.name || tpl.pattern;
    select.appendChild(opt);
  });

  if (templates.some((t) => t.pattern === previous)) {
    select.value = previous;
  }
}

export function initSettingsPage(): SettingsPageController {
  const viewerArea = document.querySelector<HTMLElement>(".viewer-area");
  const page = $<HTMLElement>("page-settings");
  const tplDialog = $<HTMLDialogElement>("modal-settings-template");
  if (!viewerArea || !page || !tplDialog) {
    console.warn("Settings page elements are missing from index.html");
    return {
      show: () => {},
      hide: () => {},
      getSettings: () => structuredClone(DEFAULT_SETTINGS),
    };
  }

  let settings: AppSettings = structuredClone(DEFAULT_SETTINGS);
  let selectedTemplateIdx = -1;
  let editingTemplateIdx: number | null = null;

  const bertInput = findByIds<HTMLInputElement>(
    "setting-bert-path",
    "settings-bert-path",
    "settings-bert"
  );
  const ocrInput = findByIds<HTMLInputElement>(
    "setting-ocr-path",
    "settings-ocr-path",
    "settings-ocr"
  );
  const storageCheck = findByIds<HTMLInputElement>(
    "setting-ocr-storage",
    "settings-ocr-storage"
  );
  const langButtons = Array.from(
    page.querySelectorAll<HTMLButtonElement>(".settings-lang-btn")
  );
  const templatesList = $<HTMLDivElement>("settings-templates-list");

  const tplTitle = tplDialog.querySelector<HTMLElement>(".dialog-title");
  const tplName = findByIds<HTMLInputElement>("template-name", "tpl-name");
  const tplPattern = findByIds<HTMLInputElement>("template-pattern", "tpl-pattern");
  const tplStructure = findByIds<HTMLInputElement>(
    "template-structure",
    "tpl-structure"
  );

  const syncLanguageButtons = () => {
    langButtons.forEach((btn) => {
      const active = btn.dataset.lang === settings.language;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", String(active));
    });
  };

  const renderTemplates = () => {
    if (!templatesList) return;
    templatesList.innerHTML = "";
    settings.templates.forEach((tpl, idx) => {
      const item = document.createElement("div");
      item.className = idx === selectedTemplateIdx ? "tree-item selected" : "tree-item";
      item.textContent = tpl.name || tpl.pattern;
      item.title = tpl.structure ? `${tpl.pattern} -> ${tpl.structure}` : tpl.pattern;
      item.addEventListener("click", () => {
        selectedTemplateIdx = idx;
        renderTemplates();
      });
      templatesList.appendChild(item);
    });
    syncRenameTemplateSelect(settings.templates);
  };

  const readInputsIntoSettings = () => {
    if (bertInput) settings.bert_model_path = bertInput.value.trim();
    if (ocrInput) settings.ocr_path = ocrInput.value.trim();
    if (storageCheck) settings.ocr_storage_enabled = storageCheck.checked;
  };

  const applySettingsToUi = () => {
    if (bertInput) bertInput.value = settings.bert_model_path;
    if (ocrInput) ocrInput.value = settings.ocr_path;
    if (storageCheck) storageCheck.checked = settings.ocr_storage_enabled;
    syncLanguageButtons();
    renderTemplates();

    const tplSelect = findByIds<HTMLSelectElement>("template-select", "rename-template");
    if (
      tplSelect &&
      settings.selected_template_index >= 0 &&
      settings.selected_template_index < settings.templates.length
    ) {
      tplSelect.selectedIndex = settings.selected_template_index;
    }
  };

  const persist = async () => {
    readInputsIntoSettings();
    try {
      settings = await invoke<AppSettings>("save_settings", { config: settings });
    } catch (e) {
      alert(`Failed to save configuration: ${e}`);
    }
  };

  const commitAndRefresh = async (mutate: () => void, afterSuccess: () => void) => {
    const snapshot = structuredClone(settings);
    readInputsIntoSettings();
    mutate();
    try {
      settings = await invoke<AppSettings>("save_settings", { config: settings });
      afterSuccess();
      applySettingsToUi();
    } catch (e) {
      settings = snapshot;
      applySettingsToUi();
      alert(`Failed to save configuration: ${e}`);
    }
  };

  const refreshFromDisk = async () => {
    try {
      settings = await invoke<AppSettings>("load_settings");
      applySettingsToUi();
    } catch (e) {
      alert(`Failed to load configuration: ${e}`);
    }
  };

  findByIds<HTMLSelectElement>("template-select", "rename-template")?.addEventListener(
    "change",
    (e) => {
      settings.selected_template_index = (e.target as HTMLSelectElement).selectedIndex;
      void persist();
    }
  );

  findByIds("template-modal-close", "tpl-close")?.addEventListener("click", () =>
    tplDialog.close()
  );
  findByIds("template-cancel", "tpl-cancel")?.addEventListener("click", () =>
    tplDialog.close()
  );
  tplDialog.addEventListener("click", (e) => {
    if (e.target === tplDialog) tplDialog.close();
  });

  bertInput?.addEventListener("change", () => void persist());
  ocrInput?.addEventListener("change", () => void persist());
  storageCheck?.addEventListener("change", () => void persist());

  findByIds("setting-bert-browse", "settings-bert-browse")?.addEventListener(
    "click",
    async () => {
      const selected = await open({
        directory: true,
        multiple: false,
        title: "Select BERT Model Folder (ONNX)",
      });
      if (typeof selected === "string") {
        if (bertInput) bertInput.value = selected;
        settings.bert_model_path = selected;
        void persist();
      }
    }
  );

  findByIds("setting-ocr-browse", "settings-ocr-browse")?.addEventListener(
    "click",
    async () => {
      const selected = await open({
        directory: false,
        multiple: false,
        title: "Select OCR Engine Executable",
        filters: [{ name: "Executables", extensions: ["exe"] }],
      });
      if (typeof selected === "string") {
        if (ocrInput) ocrInput.value = selected;
        settings.ocr_path = selected;
        void persist();
      }
    }
  );

  langButtons.forEach((btn) =>
    btn.addEventListener("click", () => {
      settings.language = (btn.dataset.lang as OcrLanguage) || "rus+eng";
      syncLanguageButtons();
      void persist();
    })
  );

  const openTemplateDialog = (index: number | null) => {
    editingTemplateIdx = index;
    const existing = index !== null ? settings.templates[index] : undefined;
    if (tplTitle) tplTitle.textContent = existing ? "Edit Template" : "Add Template";
    if (tplName) tplName.value = existing?.name ?? "";
    if (tplPattern) tplPattern.value = existing?.pattern ?? "";
    if (tplStructure) tplStructure.value = existing?.structure ?? "";
    tplDialog.showModal();
  };

  findByIds("template-add", "settings-template-add", "settings-tpl-add")?.addEventListener(
    "click",
    () => openTemplateDialog(null)
  );
  findByIds(
    "template-edit",
    "settings-template-edit",
    "settings-tpl-edit"
  )?.addEventListener("click", () => {
    if (selectedTemplateIdx < 0 || selectedTemplateIdx >= settings.templates.length) {
      alert("Select a template to edit.");
      return;
    }
    openTemplateDialog(selectedTemplateIdx);
  });
  findByIds(
    "template-delete",
    "settings-template-delete",
    "settings-tpl-del"
  )?.addEventListener("click", () => {
    if (selectedTemplateIdx < 0 || selectedTemplateIdx >= settings.templates.length) {
      alert("Select a template to delete.");
      return;
    }
    if (!confirm("Delete selected template?")) return;
    const removeIdx = selectedTemplateIdx;
    void commitAndRefresh(
      () => {
        settings.templates.splice(removeIdx, 1);
        if (
          settings.selected_template_index === removeIdx ||
          settings.selected_template_index >= settings.templates.length
        ) {
          settings.selected_template_index = settings.templates.length > 0 ? 0 : -1;
        }
      },
      () => {
        selectedTemplateIdx = -1;
      }
    );
  });

  findByIds("template-ok", "tpl-ok")?.addEventListener("click", () => {
    const pattern = tplPattern?.value.trim() ?? "";
    const name = tplName?.value.trim() || pattern;
    const structure = tplStructure?.value.trim() || null;
    if (!pattern) {
      alert("Rename pattern is required.");
      return;
    }

    const record: RenameTemplate = { name, pattern, structure };
    void commitAndRefresh(
      () => {
        if (editingTemplateIdx === null) {
          settings.templates.push(record);
          selectedTemplateIdx = settings.templates.length - 1;
          if (settings.selected_template_index === -1) {
            settings.selected_template_index = 0;
          }
        } else {
          settings.templates[editingTemplateIdx] = record;
        }
      },
      () => {
        tplDialog.close();
      }
    );
  });

  void refreshFromDisk();

  return {
    show() {
      viewerArea.hidden = true;
      page.hidden = false;
      void refreshFromDisk();
    },
    hide() {
      page.hidden = true;
      viewerArea.hidden = false;
    },
    getSettings: () => structuredClone(settings),
  };
}
