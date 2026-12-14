from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QMessageBox, QPushButton,
    QSizePolicy, QSpinBox, QVBoxLayout, QWidget
)

from backend.config import get_config_service
from backend.constants import SCAN_DPI


class SettingsPage(QWidget):
    templates_changed = Signal() 
    
    def __init__(self):
        super().__init__()
        self.config_service = get_config_service()
        self._build_ui()
        self._apply_initial_settings()
        self._load_templates_list()
        self._load_profiles_list()
        self.add_profile_btn.clicked.connect(self._add_profile)
        self.edit_profile_btn.clicked.connect(self._edit_profile)
        self.delete_profile_btn.clicked.connect(self._delete_profile)

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        main_layout.setContentsMargins(30, 30, 30, 30)
        main_layout.setSpacing(20)

        title = QLabel("Settings")
        title.setStyleSheet("font-size: 24px; font-weight: bold;")
        main_layout.addWidget(title)

        form = QFormLayout()
        form.setSpacing(15)

        # ---- BERT Encoder ----
        self.bert_edit = QLineEdit()
        self.bert_edit.editingFinished.connect(self._save_current_settings) 
        self.bert_button = QPushButton("Browse")
        self.bert_button.clicked.connect(self._browse_bert_file)
        bert_layout = QHBoxLayout()
        bert_layout.addWidget(self.bert_edit)
        bert_layout.addWidget(self.bert_button)
        form.addRow("BERT model folder:", bert_layout)

        # ---- OCR Engine ----
        self.ocr_edit = QLineEdit()
        self.ocr_edit.editingFinished.connect(self._save_current_settings) 
        self.ocr_button = QPushButton("Browse")
        self.ocr_button.clicked.connect(self._browse_ocr_file)
        ocr_layout = QHBoxLayout()
        ocr_layout.addWidget(self.ocr_edit)
        ocr_layout.addWidget(self.ocr_button)
        form.addRow("OCR-Engine:", ocr_layout)
 
        # ---- OCR Storage ----
        self.ocr_storage_checkbox = QCheckBox("Enable OCR Storage")
        self.ocr_storage_checkbox.setToolTip("If enabled, OCR results will be stored locally.")
        self.ocr_storage_checkbox.stateChanged.connect(lambda: self._save_current_settings())
        form.addRow("Storage:", self.ocr_storage_checkbox)
        main_layout.addLayout(form)

        # ---- Language Buttons ----
        buttons_layout = QHBoxLayout()
        buttons_layout.setSpacing(10)
        self.ruseng_button = QPushButton("RUS+ENG")
        self.rus_button = QPushButton("RUS")
        self.eng_button = QPushButton("ENG")
        buttons = [self.ruseng_button, self.rus_button, self.eng_button]
        for button in buttons:
            button.setMinimumHeight(40)
            button.setCheckable(True)
            button.setSizePolicy(
                QSizePolicy.Policy.Expanding,
                QSizePolicy.Policy.Fixed,
            )
            buttons_layout.addWidget(button)
        self.button_group = QButtonGroup(self)
        self.button_group.addButton(self.ruseng_button, id=0)
        self.button_group.addButton(self.rus_button, id=1)
        self.button_group.addButton(self.eng_button, id=2)
        self.ruseng_button.setChecked(True)
        self.button_group.idClicked.connect(self._language_selected)

        main_layout.addWidget(QLabel("Language:"))
        main_layout.addLayout(buttons_layout)

        # ---- Rename templates ----
        main_layout.addSpacing(20)
        main_layout.addWidget(QLabel("Rename templates:"))
        templates_layout = QVBoxLayout()
        templates_layout.setSpacing(10)

        self.templates_list = QListWidget()
        self.templates_list.setMinimumHeight(120)
        templates_layout.addWidget(self.templates_list)

        btn_layout = QHBoxLayout()
        self.add_template_btn = QPushButton("Add")
        self.edit_template_btn = QPushButton("Edit")
        self.delete_template_btn = QPushButton("Delete")
        self.add_template_btn.clicked.connect(self._add_template)
        self.edit_template_btn.clicked.connect(self._edit_template)
        self.delete_template_btn.clicked.connect(self._delete_template)
        btn_layout.addWidget(self.add_template_btn)
        btn_layout.addWidget(self.edit_template_btn)
        btn_layout.addWidget(self.delete_template_btn)
        btn_layout.addStretch()
        templates_layout.addLayout(btn_layout)
        main_layout.addLayout(templates_layout)

        # ---- Scan profiles ----
        main_layout.addSpacing(20)
        main_layout.addWidget(QLabel("Scan profiles:"))

        profiles_layout = QVBoxLayout()
        profiles_layout.setSpacing(10)

        self.profiles_list = QListWidget()
        self.profiles_list.setMinimumHeight(120)
        profiles_layout.addWidget(self.profiles_list)

        btn_layout_profiles = QHBoxLayout()
        self.add_profile_btn = QPushButton("Add")
        self.edit_profile_btn = QPushButton("Edit")
        self.delete_profile_btn = QPushButton("Delete")
        btn_layout_profiles.addWidget(self.add_profile_btn)
        btn_layout_profiles.addWidget(self.edit_profile_btn)
        btn_layout_profiles.addWidget(self.delete_profile_btn)
        btn_layout_profiles.addStretch()
        profiles_layout.addLayout(btn_layout_profiles)
        main_layout.addLayout(profiles_layout)

        main_layout.addStretch()

    def _apply_initial_settings(self):
        config = self.config_service.get_config()
        
        # Загружаем BERT
        bert_path = getattr(config, 'bert_model_path', '')
        self.bert_edit.setText(bert_path)

        # Загружаем OCR
        ocr_path = config.ocr_path
        self.ocr_edit.setText(ocr_path)
        
        saved_lang = config.language
        storage_enabled = config.ocr_storage_enabled

        self.ocr_storage_checkbox.blockSignals(True)
        self.ocr_storage_checkbox.setChecked(storage_enabled)
        self.ocr_storage_checkbox.blockSignals(False)

        target_id = self.config_service.lang_to_id(saved_lang)
        btn = self.button_group.button(target_id)
        if btn:
            btn.setChecked(True)

    def _browse_bert_file(self):
        folder_path = QFileDialog.getExistingDirectory(
            self,
            "Выберите папку с моделью BERT (ONNX)",
            ""
        )
        if folder_path:
            self.bert_edit.setText(folder_path)
            self._save_current_settings()

    def _browse_ocr_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select OCR Engine Executable",
            "",
            "Executables (*.exe)"
        )
        if file_path:
            self.ocr_edit.setText(file_path)
            self._save_current_settings()

    def _language_selected(self, _id):
        self._save_current_settings()

    def _load_templates_list(self):
        self.templates_list.clear()
        templates = self.config_service.get_templates()
        for tpl in templates:
            display = tpl.name or tpl.pattern
            self.templates_list.addItem(display)

    def _add_template(self):
        result = self._show_template_dialog("Add Template")
        if result is not None:
            try:
                if self.config_service.add_template(**result):
                    self._load_templates_list()
                    self.templates_changed.emit()
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", str(e))

    def _edit_template(self):
        current_row = self.templates_list.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "Предупреждение", "Выберите шаблон для редактирования.")
            return
        
        old = self.config_service.get_templates()[current_row]
        result = self._show_template_dialog(
            "Редактировать шаблон",
            initial_name=old.name,
            initial_pattern=old.pattern,
            initial_structure=old.structure
        )
        if result is not None:
            try:
                if self.config_service.update_template(current_row, **result):
                    self._load_templates_list()
                    self.templates_changed.emit()
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", str(e))

    def _delete_template(self):
        current_row = self.templates_list.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "Предупреждение", "Выберите шаблон для удаления.")
            return
        reply = QMessageBox.question(
            self, "Удаление", "Удалить выбранный шаблон?",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            if self.config_service.delete_template(current_row):
                self._load_templates_list()
                self.templates_changed.emit()
            else:
                QMessageBox.critical(self, "Ошибка", "Не удалось удалить шаблон.")

    def _show_template_dialog(self, title: str, initial_name: str = "",
                            initial_pattern: str = "",
                            initial_structure: str = "") -> dict | None:
        from PySide6.QtWidgets import (
            QDialog,
            QDialogButtonBox,
            QLabel,
            QLineEdit,
            QVBoxLayout,
        )

        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.setMinimumWidth(600)
        layout = QVBoxLayout(dialog)

        layout.addWidget(QLabel("Название шаблона (отображается в списке):"))
        name_edit = QLineEdit(initial_name)
        name_edit.setPlaceholderText("Например: Счет-фактура")
        layout.addWidget(name_edit)

        layout.addWidget(QLabel("Шаблон переименования (используйте {zone0}, {zone1}, ...):"))
        pattern_edit = QLineEdit(initial_pattern)
        pattern_edit.setPlaceholderText("Например: Счет {zone0} от {zone1}")
        layout.addWidget(pattern_edit)

        layout.addWidget(QLabel("Шаблон структуры папок (оставьте пустым, если не нужно):"))
        structure_edit = QLineEdit(initial_structure or "")
        structure_edit.setPlaceholderText("Например: {zone0}/{zone1} или Счета/{zone0}")
        layout.addWidget(structure_edit)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        if dialog.exec() == QDialog.Accepted:
            name = name_edit.text().strip()
            pattern = pattern_edit.text().strip()
            structure = structure_edit.text().strip() or None

            if not name:
                QMessageBox.warning(self, "Ошибка", "Название шаблона не может быть пустым.")
                return None
            if not pattern:
                QMessageBox.warning(self, "Ошибка", "Шаблон переименования не может быть пустым.")
                return None

            return {"name": name, "pattern": pattern, "structure": structure}
        return None

    def _load_profiles_list(self):
        self.profiles_list.clear()
        profiles = self.config_service.get_scan_profiles()
        for profile in profiles:
            self.profiles_list.addItem(profile.name)

    def _add_profile(self):
        profile_data = self._show_profile_dialog("Добавить профиль", None)
        if profile_data is not None:
            try:
                if self.config_service.add_scan_profile(profile_data):
                    self._load_profiles_list()
            except ValueError as e:
                QMessageBox.warning(self, "Ошибка", str(e))
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", str(e))

    def _edit_profile(self):
        current_row = self.profiles_list.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "Предупреждение", "Выберите профиль для редактирования.")
            return
        
        old_profile = self.config_service.get_scan_profiles()[current_row]
        new_profile_data = self._show_profile_dialog("Редактировать профиль", initial_profile=old_profile.model_dump())
        if new_profile_data is not None:
            try:
                if self.config_service.update_scan_profile(current_row, new_profile_data):
                    self._load_profiles_list()
            except ValueError as e:
                QMessageBox.warning(self, "Ошибка", str(e))
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", str(e))

    def _delete_profile(self):
        current_row = self.profiles_list.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "Предупреждение", "Выберите профиль для удаления.")
            return
        reply = QMessageBox.question(
            self, "Удаление", "Удалить выбранный профиль?",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            if self.config_service.delete_scan_profile(current_row):
                self._load_profiles_list()
            else:
                QMessageBox.critical(self, "Ошибка", "Не удалось удалить профиль.")

    def _show_profile_dialog(self, title: str, initial_profile: dict | None) -> dict | None:
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        layout = QVBoxLayout(dialog)

        name_edit = QLineEdit()
        name_edit.setPlaceholderText("Название профиля")
        layout.addWidget(QLabel("Имя:"))
        layout.addWidget(name_edit)

        dpi_spin = QSpinBox()
        dpi_spin.setRange(50, 1200)
        dpi_spin.setValue(SCAN_DPI)
        layout.addWidget(QLabel("Разрешение (DPI):"))
        layout.addWidget(dpi_spin)

        color_combo = QComboBox()
        color_combo.addItems(["Цветной", "Оттенки серого", "Черно-белый"])
        layout.addWidget(QLabel("Цветовой режим:"))
        layout.addWidget(color_combo)

        size_combo = QComboBox()
        size_combo.addItems(["A4", "A5", "Letter", "Legal"])
        layout.addWidget(QLabel("Размер страницы:"))
        layout.addWidget(size_combo)

        format_combo = QComboBox()
        format_combo.addItems(["PDF", "JPEG", "PNG"])
        layout.addWidget(QLabel("Формат файла:"))
        layout.addWidget(format_combo)

        brightness_spin = QSpinBox()
        brightness_spin.setRange(-100, 100)
        brightness_spin.setValue(0)
        layout.addWidget(QLabel("Яркость:"))
        layout.addWidget(brightness_spin)

        contrast_spin = QSpinBox()
        contrast_spin.setRange(-100, 100)
        contrast_spin.setValue(0)
        layout.addWidget(QLabel("Контрастность:"))
        layout.addWidget(contrast_spin)

        duplex_check = QCheckBox("Двустороннее сканирование")
        layout.addWidget(duplex_check)

        if initial_profile:
            name_edit.setText(initial_profile.get("name", ""))
            dpi_spin.setValue(initial_profile.get("scan_dpi", SCAN_DPI))
            color_map = {"color": 0, "gray": 1, "bw": 2}
            color_combo.setCurrentIndex(color_map.get(initial_profile.get("color_mode", "color"), 0))
            size_combo.setCurrentText(initial_profile.get("page_size", "A4"))
            format_combo.setCurrentText(initial_profile.get("file_format", "PDF").upper())
            brightness_spin.setValue(initial_profile.get("brightness", 0))
            contrast_spin.setValue(initial_profile.get("contrast", 0))
            duplex_check.setChecked(initial_profile.get("duplex", False))

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        if dialog.exec() == QDialog.Accepted:
            name = name_edit.text().strip()
            if not name:
                QMessageBox.warning(self, "Ошибка", "Имя профиля не может быть пустым.")
                return None

            color_text = color_combo.currentText()
            if color_text == "Цветной":
                color_mode = "color"
            elif color_text == "Оттенки серого":
                color_mode = "gray"
            else:
                color_mode = "bw"

            return {
                "name": name,
                "scan_dpi": dpi_spin.value(),
                "color_mode": color_mode,
                "page_size": size_combo.currentText(),
                "file_format": format_combo.currentText().lower(),
                "brightness": brightness_spin.value(),
                "contrast": contrast_spin.value(),
                "duplex": duplex_check.isChecked(),
            }
        return None
    
    def _save_current_settings(self):
        bert_path = self.bert_edit.text().strip()
        ocr_path = self.ocr_edit.text().strip()
        
        lang_id = self.button_group.checkedId()
        if lang_id == -1:
            lang_id = 0
        lang_str = self.config_service.id_to_lang_string(lang_id)
        ocr_storage_enabled = self.ocr_storage_checkbox.isChecked()

        success = self.config_service.update_main_settings(
            ocr_path=ocr_path, 
            language=lang_str, 
            ocr_storage_enabled=ocr_storage_enabled,
            bert_model_path=bert_path
        )
        
        if not success:
            QMessageBox.critical(self, "Error", "Failed to save configuration!")