from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QLabel, QLineEdit, QMessageBox,
    QPushButton, QWidget, QFormLayout, QHBoxLayout, QVBoxLayout,
    QListWidget, QListWidgetItem,
)

from backend.collect_data import scan_and_export

ALL_COLUMNS = [
    "id", "file_name", "parent_directory", "file_path", "file_size",
    "date_created", "date_modified", "pages", "file_extension", "file_name_hyperlink",
]

class ExportDialog(QDialog):
    def __init__(self, input_path: str, parent=None):
        super().__init__(parent)
        self.input_path = input_path
        self.setWindowTitle("Export")
        self.setMinimumWidth(500)
        self._build_ui()
        self._connect_signals()
        self._on_format_changed(self.format_box.currentText())

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        form = QFormLayout()
        form.setSpacing(10)

        self.format_box = QComboBox()
        self.format_box.addItems([
            "xlsx", "csv", "json", "xml", "html", "markdown", "txt", "tsv", "clipboard"
        ])
        form.addRow("Format:", self.format_box)

        self.path_widget = QWidget()
        path_layout = QHBoxLayout(self.path_widget)
        path_layout.setContentsMargins(0, 0, 0, 0)
        
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("Путь для сохранения...")
        self.browse_button = QPushButton("Browse...")
        
        path_layout.addWidget(self.output_edit)
        path_layout.addWidget(self.browse_button)
        
        form.addRow("File:", self.path_widget)
        main_layout.addLayout(form)

        main_layout.addWidget(QLabel("Columns:"))
        self.columns_list = QListWidget()
        self.columns_list.setFixedHeight(220)
        
        for col in ALL_COLUMNS:
            item = QListWidgetItem(col)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            self.columns_list.addItem(item)

        main_layout.addWidget(self.columns_list)

        bottom_layout = QHBoxLayout()
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setMinimumHeight(35)
        
        self.run_button = QPushButton("Export")
        self.run_button.setMinimumHeight(35)
        
        bottom_layout.addWidget(self.cancel_button)
        bottom_layout.addWidget(self.run_button)
        main_layout.addLayout(bottom_layout)

    def _connect_signals(self):
        self.format_box.currentTextChanged.connect(self._on_format_changed)
        self.browse_button.clicked.connect(self._browse_output)
        self.cancel_button.clicked.connect(self.reject)
        self.run_button.clicked.connect(self._run)

    def _on_format_changed(self, fmt: str):
        is_clipboard = (fmt == "clipboard")

        self.path_widget.setVisible(not is_clipboard)
        self.run_button.setText("Copy" if is_clipboard else "Export")

        for i in range(self.columns_list.count()):
            item = self.columns_list.item(i)
            if item.text() == "file_name_hyperlink":
                if fmt == "xlsx":
                    item.setHidden(False)
                    item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                else:
                    item.setHidden(True)
                    item.setCheckState(Qt.Unchecked)
                    item.setFlags(item.flags() & ~Qt.ItemIsUserCheckable)

    def _browse_output(self):
        fmt = self.format_box.currentText()
        ext = ".xlsx" if fmt == "xlsx" else f".{fmt}"
        
        p = Path(self.input_path)
        default_name = str(p.parent / f"metadata_export{ext}") if p.is_file() else str(p / f"metadata_export{ext}")
        
        filter_str = f"{fmt.upper()} (*{ext})"

        filepath, _ = QFileDialog.getSaveFileName(
            self, "Save As", default_name, filter_str
        )
        if filepath:
            self.output_edit.setText(filepath)

    def _run(self):
        fmt = self.format_box.currentText()
        output_path = self.output_edit.text().strip()

        if fmt != "clipboard" and not output_path:
            QMessageBox.warning(self, "Ошибка", "Выберите путь для сохранения файла.")
            return

        selected_columns = []
        for i in range(self.columns_list.count()):
            item = self.columns_list.item(i)
            if item.checkState() == Qt.Checked and not item.isHidden():
                selected_columns.append(item.text())

        if not selected_columns:
            QMessageBox.warning(self, "Ошибка", "Выберите хотя бы одну колонку.")
            return

        try:
            success_message = scan_and_export(
                input_path=self.input_path,
                output_path=None if fmt == "clipboard" else output_path,
                export_format=fmt,
                columns=selected_columns,
            )
            QMessageBox.information(self, "Success", success_message)
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Ошибка экспорта", str(e))