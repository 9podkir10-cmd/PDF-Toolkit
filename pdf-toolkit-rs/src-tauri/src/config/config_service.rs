use anyhow::{bail, ensure, Result};

use super::constants::{MAX_ADJUSTMENT, MAX_SCAN_DPI, MIN_ADJUSTMENT, MIN_SCAN_DPI};
use super::models::{Config, ScanProfile, Template};
use super::repository::ConfigRepository;

pub struct ConfigService {
    repo: ConfigRepository,
    config: Option<Config>,
}

impl Default for ConfigService {
    fn default() -> Self {
        Self::new(ConfigRepository::default_location())
    }
}

impl ConfigService {
    pub fn new(repo: ConfigRepository) -> Self {
        Self { repo, config: None }
    }

    fn ensure_loaded(&mut self) -> &mut Config {
        if self.config.is_none() {
            self.config = Some(self.repo.load());
        }
        self.config.as_mut().expect("config initialized")
    }

    fn persist(&self) -> Result<()> {
        let Some(cfg) = &self.config else {
            bail!("Config is not loaded.");
        };
        self.repo.save(cfg)
    }

    pub fn reload(&mut self) {
        self.config = Some(self.repo.load());
    }

    pub fn get_config(&mut self) -> Config {
        self.ensure_loaded().clone()
    }

    pub fn save_config(&mut self, mut config: Config) -> Result<Config> {
        Self::validate_config(&mut config)?;
        self.repo.save(&config)?;
        self.config = Some(config.clone());
        Ok(config)
    }

    pub fn get_ocr_path(&mut self) -> String {
        self.ensure_loaded().ocr_path.clone()
    }

    pub fn get_language(&mut self) -> String {
        self.ensure_loaded().language.clone()
    }

    pub fn is_ocr_storage_enabled(&mut self) -> bool {
        self.ensure_loaded().ocr_storage_enabled
    }

    pub fn update_main_settings(
        &mut self,
        ocr_path: String,
        language: String,
        ocr_storage_enabled: bool,
        bert_model_path: String,
    ) -> Result<()> {
        Self::validate_language(&language)?;
        let cfg = self.ensure_loaded();
        cfg.ocr_path = ocr_path;
        cfg.bert_model_path = bert_model_path;
        cfg.language = language;
        cfg.ocr_storage_enabled = ocr_storage_enabled;
        self.persist()
    }

    pub fn get_templates(&mut self) -> Vec<Template> {
        self.ensure_loaded().templates.clone()
    }

    pub fn get_selected_template_index(&mut self) -> i32 {
        self.ensure_loaded().selected_template_index
    }

    pub fn set_selected_template_index(&mut self, index: i32) -> Result<()> {
        let cfg = self.ensure_loaded();
        Self::validate_selected_index(index, cfg.templates.len())?;
        cfg.selected_template_index = index;
        self.persist()
    }

    pub fn save_templates(&mut self, templates: Vec<Template>) -> Result<()> {
        let cfg = self.ensure_loaded();
        cfg.templates = templates;
        if cfg.selected_template_index >= cfg.templates.len() as i32 {
            cfg.selected_template_index = -1;
        }
        self.persist()
    }

    pub fn add_template(
        &mut self,
        name: String,
        pattern: String,
        structure: Option<String>,
    ) -> Result<()> {
        self.ensure_loaded().templates.push(Template {
            name,
            pattern,
            structure,
        });
        self.persist()
    }

    pub fn update_template(
        &mut self,
        index: usize,
        name: String,
        pattern: String,
        structure: Option<String>,
    ) -> Result<bool> {
        let cfg = self.ensure_loaded();
        let Some(slot) = cfg.templates.get_mut(index) else {
            return Ok(false);
        };
        *slot = Template {
            name,
            pattern,
            structure,
        };
        self.persist()?;
        Ok(true)
    }

    pub fn delete_template(&mut self, index: usize) -> Result<bool> {
        let cfg = self.ensure_loaded();
        if index >= cfg.templates.len() {
            return Ok(false);
        }
        cfg.templates.remove(index);
        if cfg.selected_template_index == index as i32
            || cfg.selected_template_index >= cfg.templates.len() as i32
        {
            cfg.selected_template_index = -1;
        }
        self.persist()?;
        Ok(true)
    }

    pub fn get_scan_profiles(&mut self) -> Vec<ScanProfile> {
        self.ensure_loaded().scan_profiles.clone()
    }

    pub fn save_scan_profiles(&mut self, profiles: Vec<ScanProfile>) -> Result<()> {
        self.ensure_loaded().scan_profiles = profiles;
        self.persist()
    }

    pub fn add_scan_profile(&mut self, profile: ScanProfile) -> Result<()> {
        Self::validate_profile(&profile)?;
        let cfg = self.ensure_loaded();
        ensure!(
            !cfg.scan_profiles.iter().any(|p| p.name == profile.name),
            "A profile with this name already exists."
        );
        cfg.scan_profiles.push(profile);
        self.persist()
    }

    pub fn update_scan_profile(&mut self, index: usize, profile: ScanProfile) -> Result<bool> {
        Self::validate_profile(&profile)?;
        let cfg = self.ensure_loaded();
        let Some(old_name) = cfg.scan_profiles.get(index).map(|p| p.name.clone()) else {
            return Ok(false);
        };
        if profile.name != old_name {
            ensure!(
                !cfg.scan_profiles
                    .iter()
                    .enumerate()
                    .any(|(i, p)| i != index && p.name == profile.name),
                "A profile with this name already exists."
            );
        }
        cfg.scan_profiles[index] = profile;
        self.persist()?;
        Ok(true)
    }

    pub fn delete_scan_profile(&mut self, index: usize) -> Result<bool> {
        let cfg = self.ensure_loaded();
        if index >= cfg.scan_profiles.len() {
            return Ok(false);
        }
        cfg.scan_profiles.remove(index);
        self.persist()?;
        Ok(true)
    }

    pub fn id_to_lang_string(lang_id: u8) -> &'static str {
        match lang_id {
            1 => "rus",
            2 => "eng",
            _ => "rus+eng",
        }
    }

    pub fn lang_to_id(lang_str: &str) -> u8 {
        match lang_str {
            "rus" => 1,
            "eng" => 2,
            _ => 0,
        }
    }

    fn validate_language(value: &str) -> Result<()> {
        ensure!(
            !value.is_empty()
                && value
                    .chars()
                    .all(|ch| ch.is_ascii_alphabetic() || ch == '+'),
            "Language must contain only ASCII letters and '+'."
        );
        Ok(())
    }

    fn validate_selected_index(value: i32, templates_len: usize) -> Result<()> {
        ensure!(
            value == -1 || (value >= 0 && (value as usize) < templates_len),
            "selected_template_index ({value}) is out of range for {templates_len} templates."
        );
        Ok(())
    }

    fn validate_profile(profile: &ScanProfile) -> Result<()> {
        ensure!(
            (MIN_SCAN_DPI..=MAX_SCAN_DPI).contains(&profile.scan_dpi),
            "scan_dpi must be between {MIN_SCAN_DPI} and {MAX_SCAN_DPI}."
        );
        ensure!(
            (MIN_ADJUSTMENT..=MAX_ADJUSTMENT).contains(&profile.brightness),
            "brightness must be between {MIN_ADJUSTMENT} and {MAX_ADJUSTMENT}."
        );
        ensure!(
            (MIN_ADJUSTMENT..=MAX_ADJUSTMENT).contains(&profile.contrast),
            "contrast must be between {MIN_ADJUSTMENT} and {MAX_ADJUSTMENT}."
        );
        Ok(())
    }

    fn normalize_path(path: &str) -> String {
        path.trim().replace('\\', "/")
    }

    fn validate_config(config: &mut Config) -> Result<()> {
        config.bert_model_path = Self::normalize_path(&config.bert_model_path);
        config.ocr_path = Self::normalize_path(&config.ocr_path);
        Self::validate_language(&config.language)?;
        for tpl in &mut config.templates {
            tpl.pattern = tpl.pattern.trim().to_string();
            let trimmed_name = tpl.name.trim();
            tpl.name = if trimmed_name.is_empty() {
                tpl.pattern.clone()
            } else {
                trimmed_name.to_string()
            };
        }
        Self::validate_selected_index(config.selected_template_index, config.templates.len())?;
        let mut seen_names = std::collections::HashSet::new();
        for profile in &config.scan_profiles {
            Self::validate_profile(profile)?;
            ensure!(
                seen_names.insert(profile.name.as_str()),
                "A profile with this name already exists."
            );
        }
        Ok(())
    }
}
