import os

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
    QPushButton, QSpinBox, QVBoxLayout,
)

from backend.barcodes import find_pdf_files, process_single_pdf_file
from backend.extract_pages import extract_pages


class SplitWorker(QObject):
    log_signal = Signal(str)
    finished = Signal()
    error = Signal(str)
    progress = Signal(int)

    def __init__(self, input_path, output_path, mode, value, start, end, patch_codes=None):
        super().__init__()
        self.input_path, self.output_path, self.mode = input_path, output_path, mode
        self.value, self.start, self.end = value, start, end
        self.patch_codes = patch_codes or []

    def run(self):
        try:
            is_file = os.path.isfile(self.input_path)
            if not (is_file or os.path.isdir(self.input_path)):
                self.error.emit("Input must be a PDF file or a folder.")
                return

            pdf_files = [self.input_path] if is_file else find_pdf_files(self.input_path)
            if not pdf_files:
                self.log_signal.emit("No PDF files found.")
                self.progress.emit(100)
                self.finished.emit()
                return

            self.log_signal.emit(f"Processing single PDF: {self.input_path}" if is_file else f"Found {len(pdf_files)} PDF files.")
            total_created = 0

            for i, pdf in enumerate(pdf_files, 1):
                if not is_file:
                    self.progress.emit(int((i / len(pdf_files)) * 100))
                    self.log_signal.emit(f"Processing {i}/{len(pdf_files)}: {os.path.basename(pdf)}")

                if self.mode == "patch":
                    created = process_single_pdf_file(pdf, self.patch_codes, self.output_path or None)
                    total_created += len(created)
                    if is_file: self.log_signal.emit(f"Created files: {total_created}")
                else:
                    extract_pages(pdf, self.output_path or None, self.mode, self.value, self.start, self.end, log_callback=self.log_signal.emit)

            if not is_file:
                self.progress.emit(100)
                self.log_signal.emit(f"Total created files: {total_created}" if self.mode == "patch" else "All files processed.")
            
            self.finished.emit()
        except Exception as e:
            self.error.emit(str(e))


class SplitDialog(QDialog):
    def __init__(self, input_path: str, parent=None):
        super().__init__(parent)
        self.input_path = input_path
        self.worker_thread = None
        self.worker = None
        
        self.setWindowTitle("Split PDF")
        self.setMinimumWidth(550)
        self._build_ui()
        self._connect_signals()
        self._update_mode()

    def _build_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        input_label = QLabel(f"<b>Input:</b> {self.input_path}")
        input_label.setWordWrap(True)
        main_layout.addWidget(input_label)

        form = QFormLayout()
        form.setSpacing(10)
        
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("Папка по умолчанию...")
        self.output_button = QPushButton("Browse")
        output_layout = QHBoxLayout()
        output_layout.addWidget(self.output_edit)
        output_layout.addWidget(self.output_button)
        form.addRow("Output:", output_layout)

        self.mode_box = QComboBox()
        self.mode_box.addItems(["first", "last", "range", "patch"])
        form.addRow("Mode:", self.mode_box)

        self.value_spin = QSpinBox()
        self.value_spin.setRange(1, 9999)
        form.addRow("Pages:", self.value_spin)
        
        self.start_spin = QSpinBox()
        self.start_spin.setRange(1, 9999)
        self.end_spin = QSpinBox()
        self.end_spin.setRange(1, 9999)
        
        range_layout = QHBoxLayout()
        for w in [QLabel("Start"), self.start_spin, QLabel("End"), self.end_spin]:
            range_layout.addWidget(w)
        self.range_group = QGroupBox("Page Range")
        self.range_group.setLayout(range_layout)
        
        main_layout.addLayout(form)
        main_layout.addWidget(self.range_group)

        self.patch_combo = QComboBox()
        self.patch_combo.addItems(["patch1", "patch2", "patch3", "patch4", "patchT"])
        patch_layout = QVBoxLayout()
        patch_layout.addWidget(QLabel("Select a barcode:"))
        patch_layout.addWidget(self.patch_combo)
        self.patch_group = QGroupBox("Page Patch")
        self.patch_group.setLayout(patch_layout)
        main_layout.addWidget(self.patch_group)

        btn_layout = QHBoxLayout()
        self.run_button = QPushButton("Split")
        self.run_button.setMinimumHeight(35)
        self.close_button = QPushButton("Close")
        self.close_button.setMinimumHeight(35)
        btn_layout.addWidget(self.close_button)
        btn_layout.addWidget(self.run_button)
        main_layout.addLayout(btn_layout)

        self.log_text = QPlainTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMinimumHeight(180)
        self.log_text.setPlaceholderText("Processing log...")
        main_layout.addWidget(self.log_text)

    def _connect_signals(self):
        self.output_button.clicked.connect(self._browse_output)
        self.mode_box.currentIndexChanged.connect(self._update_mode)
        self.run_button.clicked.connect(self._run)
        self.close_button.clicked.connect(self.accept)

    def _log(self, message: str): 
        self.log_text.appendPlainText(message)
        scrollbar = self.log_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _log_progress(self, value: int): 
        self._log(f"Progress: {value}%")

    def _browse_output(self):
        if directory := QFileDialog.getExistingDirectory(self, "Select Output Folder"):
            self.output_edit.setText(directory)

    def _update_mode(self):
        mode = self.mode_box.currentText()
        self.value_spin.setEnabled(mode in ("first", "last"))
        self.range_group.setEnabled(mode == "range")
        self.patch_group.setEnabled(mode == "patch")

    def _run(self):
        if self.worker_thread and self.worker_thread.isRunning():
            QMessageBox.information(self, "Busy", "Processing is already running.")
            return

        output_path = self.output_edit.text().strip()
        mode, value = self.mode_box.currentText(), self.value_spin.value()
        start, end = self.start_spin.value(), self.end_spin.value()

        if mode == "range" and (start <= 0 or end <= 0 or start > end):
            QMessageBox.warning(self, "Invalid Range", "Invalid page range specified.")
            return

        patch_codes = [self.patch_combo.currentText()] if mode == "patch" else None
        
        self.run_button.setEnabled(False)
        self.close_button.setEnabled(False)
        self.log_text.clear()

        self.worker = SplitWorker(self.input_path, output_path, mode, value, start, end, patch_codes)
        self.worker_thread = QThread()
        self.worker.moveToThread(self.worker_thread)

        self.worker.log_signal.connect(self._log)
        self.worker.progress.connect(self._log_progress)
        self.worker.finished.connect(self._on_finished)
        self.worker.error.connect(self._on_error)
        self.worker_thread.started.connect(self.worker.run)
        self.worker_thread.start()

    def _on_finished(self):
        self._cleanup_thread()
        self._log("Progress: 100%")
        self.close_button.setEnabled(True)
        QMessageBox.information(self, "Finished", "Processing completed successfully.")

    def _on_error(self, error_msg):
        self._cleanup_thread()
        self._log(f"Error: {error_msg}")
        self.close_button.setEnabled(True)
        QMessageBox.critical(self, "Error", error_msg)

    def _cleanup_thread(self):
        if self.worker_thread:
            self.worker_thread.quit()
            self.worker_thread.wait()
        self.worker_thread, self.worker = None, None
        self.run_button.setEnabled(True)

    def closeEvent(self, event):
        if self.worker_thread and self.worker_thread.isRunning():
            reply = QMessageBox.question(
                self, "Внимание", 
                "Процесс еще выполняется. Вы уверены, что хотите прервать и закрыть окно?",
                QMessageBox.Yes | QMessageBox.No
            )
            if reply == QMessageBox.No:
                event.ignore()
                return
            else:
                self.worker_thread.quit()
                self.worker_thread.wait()
        event.accept()