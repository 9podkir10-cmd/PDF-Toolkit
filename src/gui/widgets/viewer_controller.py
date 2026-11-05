import os
from PySide6.QtWidgets import QPushButton
from PySide6.QtGui import QIcon, QShortcut, QKeySequence
from gui.widgets.pdf_viewer import BasePDFViewer
from gui.widgets.tools.read_tool import ReadTool
from gui.widgets.tools.index_tool import IndexTool

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ICONS_DIR = os.path.abspath(os.path.join(CURRENT_DIR, "..", "..", "assets", "icons"))
ICON_LOCK = os.path.join(ICONS_DIR, "pdf_viewer/lock.svg")
ICON_LOCK_OPEN = os.path.join(ICONS_DIR, "pdf_viewer/lock_open.svg")

class ViewerController:
    def __init__(self, viewer: BasePDFViewer):
        self.viewer = viewer
        self.current_mode = None
        
        self.read_tool = ReadTool(self.viewer.view)
        self.index_tool = IndexTool(self.viewer.view)
        
        self.tools = {
            "read": self.read_tool,
            "index": self.index_tool
        }

        # Подписываемся на сигналы кнопок верхнего тулбара (Рука/Курсор)
        self.viewer.toolbar_mode_changed.connect(self._on_toolbar_mode_changed)
        
        # Подписываемся на изменение состояния Lock
        self.index_tool.lock_toggled.connect(self._on_lock_toggled)

    def set_mode(self, mode_name: str):
        if self.current_mode == mode_name:
            return
            
        if self.current_mode:
            self.tools[self.current_mode].deactivate()
            self._clear_custom_toolbar()

        self.current_mode = mode_name
        self.viewer.view.set_tool(self.tools[mode_name])
        
        self._update_toolbar_for_mode(mode_name)

    def _clear_custom_toolbar(self):
        while self.viewer.custom_tools_layout.count():
            item = self.viewer.custom_tools_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

    def _update_toolbar_for_mode(self, mode_name: str):
        if mode_name == "index":
            btn_lock = QPushButton()
            btn_lock.setIcon(QIcon(ICON_LOCK_OPEN))
            btn_lock.setFixedSize(28, 28)
            btn_lock.setToolTip("Lock (Ctrl+L)")
            btn_lock.setCheckable(True)
            
            # Связываем кнопку с логикой в IndexTool
            btn_lock.clicked.connect(self.index_tool.set_locked)
            
            # Горячая клавиша Ctrl+L
            self.shortcut_lock = QShortcut(QKeySequence("Ctrl+L"), self.viewer)
            self.shortcut_lock.activated.connect(btn_lock.click)
            
            self.viewer.custom_tools_layout.addWidget(btn_lock)
            self.lock_button = btn_lock

    # --- Обработка нажатий на верхнем тулбаре ---
    # --- Обработка нажатий на верхнем тулбаре ---
    def _on_toolbar_mode_changed(self, button_id: int):
        if self.current_mode == "index":
            # В режиме индексации: 0 = Рука, 1 = Курсор
            # Меняем флаг напрямую, чтобы не срабатывал сигнал lock_toggled
            # и кнопка Lock не загоралась при нажатии H
            if button_id == 0:
                self.index_tool.is_locked = True
            else:
                self.index_tool.is_locked = False

    # --- Обработка смены состояния Lock ---
    def _on_lock_toggled(self, locked: bool):
        if hasattr(self, 'lock_button'):
            if locked:
                self.lock_button.setIcon(QIcon(ICON_LOCK))
                self.lock_button.setToolTip("Unlock (Ctrl+L)")
                self.lock_button.setChecked(True)
                # Синхронизируем кнопки тулбара
                self.viewer.btn_hand.setChecked(True)
                self.viewer.btn_select.setEnabled(False)
            else:
                self.lock_button.setIcon(QIcon(ICON_LOCK_OPEN))
                self.lock_button.setToolTip("Lock (Ctrl+L)")
                self.lock_button.setChecked(False)
                # Синхронизируем кнопки тулбара
                self.viewer.btn_select.setChecked(True)
                self.viewer.btn_select.setEnabled(True)