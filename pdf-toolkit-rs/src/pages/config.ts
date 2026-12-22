import { invoke } from "@tauri-apps/api/core";
import { open } from "@tauri-apps/plugin-dialog";
import { $ } from "../state";

const DEFAULT_SCAN_DPI = 300;

export type OcrLanguage = "rus+eng" | "rus" | "eng";
export type ScanColorMode = "color" | "gray" | "bw";
export type ScanPageSize = "A4" | "A5" | "Letter" | "Legal";
export type ScanFileFormat = "pdf" | "jpeg" | "png";

export interface RenameTemplate {
  name: string;
  pattern: string;
  structure: string | null;
}

export interface ScanProfile {
  name: string;
  scan_dpi: number;
  color_mode: ScanColorMode;
  page_size: ScanPageSize;
  file_format: ScanFileFormat;
  brightness: number;
  contrast: number;
  duplex: boolean;
}

export interface AppSettings {
  bert_model_path: string;
  ocr_path: string;
  language: OcrLanguage;
  ocr_storage_enabled: boolean;
  templates: RenameTemplate[];
  selected_template_index: number;
  scan_profiles: ScanProfile[];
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
  scan_profiles: [],
};

function syncRenameTemplateSelect(templates: RenameTemplate[]) {
  const select = $<HTMLSelectElement>("rename-template");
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
  const profDialog = $<HTMLDialogElement>("modal-settings-profile");
  if (!viewerArea || !page || !tplDialog || !profDialog) {
    console.warn("Settings page elements are missing from index.html");
    return {
      show: () => {},
      hide: () => {},
      getSettings: () => structuredClone(DEFAULT_SETTINGS),
    };
  }

  let settings: AppSettings = structuredClone(DEFAULT_SETTINGS);
  let selectedTemplateIdx = -1;
  let selectedProfileIdx = -1;
  let editingTemplateIdx: number | null = null;
  let editingProfileIdx: number | null = null;

  const bertInput = $<HTMLInputElement>("settings-bert")!;
  const ocrInput = $<HTMLInputElement>("settings-ocr")!;
  const storageCheck = $<HTMLInputElement>("settings-ocr-storage")!;
  const langButtons = Array.from(page.querySelectorAll<HTMLButtonElement>(".settings-lang-btn"));
  const templatesList = $<HTMLDivElement>("settings-templates-list")!;
  const profilesList = $<HTMLDivElement>("settings-profiles-list")!;

  const tplTitle = $<HTMLHeadingElement>("tpl-dialog-title")!;
  const tplName = $<HTMLInputElement>("tpl-name")!;
  const tplPattern = $<HTMLInputElement>("tpl-pattern")!;
  const tplStructure = $<HTMLInputElement>("tpl-structure")!;

  const profTitle = $<HTMLHeadingElement>("prof-dialog-title")!;
  const profName = $<HTMLInputElement>("prof-name")!;
  const profDpi = $<HTMLInputElement>("prof-dpi")!;
  const profColor = $<HTMLSelectElement>("prof-color")!;
  const profSize = $<HTMLSelectElement>("prof-size")!;
  const profFormat = $<HTMLSelectElement>("prof-format")!;
  const profBrightness = $<HTMLInputElement>("prof-brightness")!;
  const profContrast = $<HTMLInputElement>("prof-contrast")!;
  const profDuplex = $<HTMLInputElement>("prof-duplex")!;

  const syncLanguageButtons = () => {
    langButtons.forEach((btn) => {
      const active = btn.dataset.lang === settings.language;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", String(active));
    });
  };

  const renderTemplates = () => {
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

  const renderProfiles = () => {
    profilesList.innerHTML = "";
    settings.scan_profiles.forEach((profile, idx) => {
      const item = document.createElement("div");
      item.className = idx === selectedProfileIdx ? "tree-item selected" : "tree-item";
      item.textContent = profile.name;
      item.title = `${profile.scan_dpi} DPI, ${profile.color_mode}, ${profile.page_size}, ${profile.file_format.toUpperCase()}`;
      item.addEventListener("click", () => {
        selectedProfileIdx = idx;
        renderProfiles();
      });
      profilesList.appendChild(item);
    });
  };

  const applySettingsToUi = () => {
    bertInput.value = settings.bert_model_path;
    ocrInput.value = settings.ocr_path;
    storageCheck.checked = settings.ocr_storage_enabled;
    syncLanguageButtons();
    renderTemplates();
    renderProfiles();

    const tplSelect = $<HTMLSelectElement>("rename-template");
    if (
      tplSelect &&
      settings.selected_template_index >= 0 &&
      settings.selected_template_index < settings.templates.length
    ) {
      tplSelect.selectedIndex = settings.selected_template_index;
    }
  };

  const persist = async () => {
    settings.bert_model_path = bertInput.value.trim();
    settings.ocr_path = ocrInput.value.trim();
    settings.ocr_storage_enabled = storageCheck.checked;
    try {
      settings = await invoke<AppSettings>("save_settings", { config: settings });
    } catch (e) {
      alert(`Failed to save configuration: ${e}`);
    }
  };

  const commitAndRefresh = async (mutate: () => void, afterSuccess: () => void) => {
    const snapshot = structuredClone(settings);
    settings.bert_model_path = bertInput.value.trim();
    settings.ocr_path = ocrInput.value.trim();
    settings.ocr_storage_enabled = storageCheck.checked;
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

  $<HTMLSelectElement>("rename-template")?.addEventListener("change", (e) => {
    settings.selected_template_index = (e.target as HTMLSelectElement).selectedIndex;
    void persist();
  });

  [tplDialog, profDialog].forEach((dlg) => {
    dlg.querySelectorAll<HTMLButtonElement>("[data-close-dialog]").forEach((btn) =>
      btn.addEventListener("click", () => dlg.close())
    );
    dlg.addEventListener("click", (e) => {
      if (e.target === dlg) dlg.close();
    });
  });

  bertInput.addEventListener("change", () => void persist());
  ocrInput.addEventListener("change", () => void persist());
  storageCheck.addEventListener("change", () => void persist());

  $("settings-bert-browse")?.addEventListener("click", async () => {
    const selected = await open({ directory: true, multiple: false, title: "Select BERT Model Folder (ONNX)" });
    if (typeof selected === "string") {
      bertInput.value = selected;
      void persist();
    }
  });

  $("settings-ocr-browse")?.addEventListener("click", async () => {
    const selected = await open({
      directory: false,
      multiple: false,
      title: "Select OCR Engine Executable",
      filters: [{ name: "Executables", extensions: ["exe"] }],
    });
    if (typeof selected === "string") {
      ocrInput.value = selected;
      void persist();
    }
  });

  langButtons.forEach((btn) =>
    btn.addEventListener("click", () => {
      settings.language = (btn.dataset.lang as OcrLanguage) || "rus+eng";
      syncLanguageButtons();
      void persist();
    })
  );

  const openTemplateDialog = (idx: number | null) => {
    editingTemplateIdx = idx;
    const existing = idx !== null ? settings.templates[idx] : undefined;
    tplTitle.textContent = existing ? "Edit Template" : "Add Template";
    tplName.value = existing?.name ?? "";
    tplPattern.value = existing?.pattern ?? "";
    tplStructure.value = existing?.structure ?? "";
    tplDialog.showModal();
  };

  $("settings-tpl-add")?.addEventListener("click", () => openTemplateDialog(null));
  $("settings-tpl-edit")?.addEventListener("click", () => {
    if (selectedTemplateIdx < 0 || selectedTemplateIdx >= settings.templates.length) {
      alert("Select a template to edit.");
      return;
    }
    openTemplateDialog(selectedTemplateIdx);
  });
  $("settings-tpl-del")?.addEventListener("click", () => {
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

  $("form-settings-template")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const pattern = tplPattern.value.trim();
    const name = tplName.value.trim() || pattern;
    const structure = tplStructure.value.trim() || null;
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

  const openProfileDialog = (idx: number | null) => {
    editingProfileIdx = idx;
    const existing = idx !== null ? settings.scan_profiles[idx] : undefined;
    profTitle.textContent = existing ? "Edit Profile" : "Add Profile";
    profName.value = existing?.name ?? "";
    profDpi.value = String(existing?.scan_dpi ?? DEFAULT_SCAN_DPI);
    profColor.value = existing?.color_mode ?? "color";
    profSize.value = existing?.page_size ?? "A4";
    profFormat.value = existing?.file_format ?? "pdf";
    profBrightness.value = String(existing?.brightness ?? 0);
    profContrast.value = String(existing?.contrast ?? 0);
    profDuplex.checked = existing?.duplex ?? false;
    profDialog.showModal();
  };

  $("settings-prof-add")?.addEventListener("click", () => openProfileDialog(null));
  $("settings-prof-edit")?.addEventListener("click", () => {
    if (selectedProfileIdx < 0 || selectedProfileIdx >= settings.scan_profiles.length) {
      alert("Select a profile to edit.");
      return;
    }
    openProfileDialog(selectedProfileIdx);
  });
  $("settings-prof-del")?.addEventListener("click", () => {
    if (selectedProfileIdx < 0 || selectedProfileIdx >= settings.scan_profiles.length) {
      alert("Select a profile to delete.");
      return;
    }
    if (!confirm("Delete selected profile?")) return;
    const removeIdx = selectedProfileIdx;
    void commitAndRefresh(
      () => {
        settings.scan_profiles.splice(removeIdx, 1);
      },
      () => {
        selectedProfileIdx = -1;
      }
    );
  });

  $("form-settings-profile")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const name = profName.value.trim();
    if (!name) {
      alert("Profile name is required.");
      return;
    }

    const duplicate = settings.scan_profiles.some(
      (p, i) => p.name === name && i !== editingProfileIdx
    );
    if (duplicate) {
      alert("A profile with this name already exists.");
      return;
    }

    const profile: ScanProfile = {
      name,
      scan_dpi: Math.min(1200, Math.max(50, Number(profDpi.value) || DEFAULT_SCAN_DPI)),
      color_mode: profColor.value as ScanColorMode,
      page_size: profSize.value as ScanPageSize,
      file_format: profFormat.value as ScanFileFormat,
      brightness: Math.min(100, Math.max(-100, Number(profBrightness.value) || 0)),
      contrast: Math.min(100, Math.max(-100, Number(profContrast.value) || 0)),
      duplex: profDuplex.checked,
    };

    void commitAndRefresh(
      () => {
        if (editingProfileIdx === null) {
          settings.scan_profiles.push(profile);
          selectedProfileIdx = settings.scan_profiles.length - 1;
        } else {
          settings.scan_profiles[editingProfileIdx] = profile;
        }
      },
      () => {
        profDialog.close();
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