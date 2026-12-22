use std::fs;
use std::path::{Path, PathBuf};

use anyhow::{Context, Result};

use super::constants::CONFIG_FILE_NAME;
use super::models::Config;

pub struct ConfigRepository {
    path: PathBuf,
}

impl ConfigRepository {
    pub fn new(path: PathBuf) -> Self {
        Self { path }
    }

    pub fn default_location() -> Self {
        let base_dir = std::env::current_exe()
            .ok()
            .and_then(|exe| exe.parent().map(Path::to_path_buf))
            .unwrap_or_else(|| PathBuf::from("."));

        Self::new(base_dir.join(CONFIG_FILE_NAME))
    }

    pub fn load(&self) -> Config {
        if !self.path.exists() {
            let defaults = Config::default();
            let _ = self.save(&defaults);
            return defaults;
        }
        let Ok(raw) = fs::read_to_string(&self.path) else {
            return Config::default();
        };
        serde_json::from_str(&raw).unwrap_or_default()
    }

    pub fn path(&self) -> &Path {
        &self.path
    }

    pub fn exists(&self) -> bool {
        self.path.exists()
    }

    pub fn save(&self, config: &Config) -> Result<()> {
        if let Some(parent) = self.path.parent().filter(|p| !p.as_os_str().is_empty()) {
            fs::create_dir_all(parent)
                .with_context(|| format!("Failed to create config directory {:?}", parent))?;
        }

        let json = serde_json::to_string_pretty(config).context("Failed to serialize config")?;
        let tmp_path = self.path.with_extension("json.tmp");
        fs::write(&tmp_path, json)
            .with_context(|| format!("Failed to write temp config {:?}", tmp_path))?;
        fs::rename(&tmp_path, &self.path)
            .with_context(|| format!("Failed to replace config {:?}", self.path))?;
        Ok(())
    }
}
