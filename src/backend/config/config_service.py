
from .config_models import Config, ScanProfile, Template
from .config_repository import ConfigRepository


class ConfigService:
    def __init__(self, repo: ConfigRepository):
        self._repo = repo
        self._config: Config | None = None

    def _load(self) -> Config:
        if self._config is None:
            self._config = self._repo.load()
        return self._config

    def _save(self) -> bool:
        if self._config is None:
            return False
        return self._repo.save(self._config)

    def get_ocr_path(self) -> str:
        return self._load().ocr_path

    def get_language(self) -> str:
        return self._load().language

    def is_ocr_storage_enabled(self) -> bool:
        return self._load().ocr_storage_enabled

    def update_main_settings(self, ocr_path: str, language: str, ocr_storage_enabled: bool, bert_model_path: str) -> bool:
        config = self._load()
        config.ocr_path = ocr_path
        config.bert_model_path = bert_model_path
        config.language = language
        config.ocr_storage_enabled = ocr_storage_enabled
        return self._save()

    def get_templates(self) -> list[Template]:
        return self._load().templates

    def get_selected_template_index(self) -> int:
        return self._load().selected_template_index

    def set_selected_template_index(self, index: int) -> bool:
        config = self._load()
        config.selected_template_index = index
        return self._save()

    def save_templates(self, templates: list[Template]) -> bool:
        config = self._load()
        config.templates = templates
        return self._save()

    def get_scan_profiles(self) -> list[ScanProfile]:
        return self._load().scan_profiles

    def save_scan_profiles(self, profiles: list[ScanProfile]) -> bool:
        config = self._load()
        config.scan_profiles = profiles
        return self._save()

    def reload(self) -> None:
        self._config = self._repo.load()
        
    def get_config(self) -> Config:
        return self._load()

    # Templates
    def add_template(self, name: str, pattern: str, structure: str | None) -> bool:
        config = self._load()
        new_tpl = Template(name=name, pattern=pattern, structure=structure)
        config.templates.append(new_tpl)
        return self._save()

    def update_template(self, index: int, name: str, pattern: str, structure: str | None) -> bool:
        config = self._load()
        if 0 <= index < len(config.templates):
            config.templates[index] = Template(name=name, pattern=pattern, structure=structure)
            return self._save()
        return False

    def delete_template(self, index: int) -> bool:
        config = self._load()
        if 0 <= index < len(config.templates):
            del config.templates[index]
            if config.selected_template_index == index or config.selected_template_index >= len(config.templates):
                config.selected_template_index = -1
            return self._save()
        return False

    # ScanProfiles
    def add_scan_profile(self, profile_data: dict) -> bool:
        config = self._load()
        if any(p.name == profile_data["name"] for p in config.scan_profiles):
            raise ValueError("Профиль с таким именем уже существует.")
        
        new_profile = ScanProfile(**profile_data)
        config.scan_profiles.append(new_profile)
        return self._save()

    def update_scan_profile(self, index: int, profile_data: dict) -> bool:
        config = self._load()
        if not (0 <= index < len(config.scan_profiles)):
            return False
            
        old_profile = config.scan_profiles[index]
        if profile_data["name"] != old_profile.name:
            if any(p.name == profile_data["name"] for p in config.scan_profiles if p != old_profile):
                raise ValueError("Профиль с таким именем уже существует.")
                
        config.scan_profiles[index] = ScanProfile(**profile_data)
        return self._save()

    def delete_scan_profile(self, index: int) -> bool:
        config = self._load()
        if 0 <= index < len(config.scan_profiles):
            del config.scan_profiles[index]
            return self._save()
        return False

    # utils
    @staticmethod
    def id_to_lang_string(lang_id: int) -> str:
        mapping = {0: "rus+eng", 1: "rus", 2: "eng"}
        return mapping.get(lang_id, "rus+eng")

    @staticmethod
    def lang_to_id(lang_str: str) -> int:
        mapping = {"rus+eng": 0, "rus": 1, "eng": 2}
        return mapping.get(lang_str, 0)