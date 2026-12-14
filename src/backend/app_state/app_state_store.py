from PySide6.QtCore import QObject, Signal
from PySide6.QtStateMachine import QState, QStateMachine

from .app_state_models import AppState, SourceType

class QSingleton(type(QObject)):
    _instances = {}
    def __call__(cls, *args, **kwargs):
        if cls not in cls._instances:
            cls._instances[cls] = super().__call__(*args, **kwargs)
        return cls._instances[cls]

class AppStateStore(QObject, metaclass=QSingleton):
    state_changed = Signal(AppState)
    normalization_required = Signal(str)  # (original_path)
    
    mode_read_requested = Signal()
    mode_index_requested = Signal()

    def __init__(self):
        super().__init__()
        self._state = AppState()
        self._is_normalizing = False
        self._setup_state_machine()

    def _setup_state_machine(self):
        self.machine = QStateMachine(self)
        
        self.state_read = QState(self.machine)
        self.state_index = QState(self.machine)
        
        self.state_read.entered.connect(self._on_enter_read)
        self.state_index.entered.connect(self._on_enter_index)
        
        self.state_read.addTransition(self.mode_index_requested, self.state_index)
        self.state_index.addTransition(self.mode_read_requested, self.state_read)
        
        self.machine.setInitialState(self.state_read)
        self.machine.start()

    def _on_enter_read(self):
        if self._state.original_path:
            self._state.working_path = self._state.original_path
            self._emit_update()

    def _on_enter_index(self):
        if not self._state.original_path:
            return
        
        if self._state.type == SourceType.FOLDER:
            if self._state.working_path and self._state.working_path.endswith("_hardlink"):
                self._emit_update()
            elif self._is_normalizing:
                return
            else:
                self._is_normalizing = True
                self.normalization_required.emit(self._state.original_path)
        else:
            self._emit_update()

    def set_normalized_path(self, normalized_path: str):
        if self._state.original_path:
            self._state.working_path = normalized_path
            self._is_normalizing = False
            self._emit_update()

    @property
    def state(self) -> AppState:
        return self._state

    def open_file(self, path: str):
        self._state = AppState(type=SourceType.FILE, original_path=path, working_path=path)
        self._emit_update()

    def open_folder(self, path: str):
        self._state = AppState(type=SourceType.FOLDER, original_path=path, working_path=path)
        if self.state_index in self.machine.configuration(): self._on_enter_index()
        else: self._emit_update()

    def set_mode(self, mode: str):
        if mode == "read":
            self.mode_read_requested.emit()
        elif mode == "index":
            self.mode_index_requested.emit()

    def reset(self):
        self._state = AppState()
        self._emit_update()

    def _emit_update(self):
        self.state_changed.emit(self._state)