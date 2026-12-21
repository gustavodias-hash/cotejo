"""Lifecycle shared by the pages that run jobs; each screen adds its own flow."""

from PySide6.QtCore import Signal, Slot

from core.activity_log import ActivityLog
from ui.operation_runner import OperationRunner
from ui.widgets.log_panel import LogPanel
from ui.widgets.operation_panel import OperationPanel
from ui.widgets.page import Page

OUTCOME_STATES = {
    "completed": ("Concluído", "success"),
    "cancelled": ("Interrompido", "warning"),
    "error": ("Não concluído", "error"),
    "empty": ("Nada encontrado", "warning"),
}


class RunnerPage(Page):
    """One background job at a time; leaving the page interrupts it."""

    def __init__(self, name, theme_manager, parent=None):
        super().__init__(name, parent)
        self.theme_manager = theme_manager
        self._disposing = False
        self._disposed = False
        self._dialog_open = False
        self.runner = OperationRunner(self)
        self.runner.finished.connect(self._finish)
        # Every runner of the page stops before the page is left.
        self.runners = [self.runner]

    def set_inputs_enabled(self, enabled):
        raise NotImplementedError

    def finish_operation(self, outcome):
        raise NotImplementedError

    def can_start(self):
        return not (
            self._disposing or self._disposed or self.runner.busy or self._dialog_open
        )

    def open_dialog(self, dialog, *arguments):
        """Run a modal file dialog while blocking new operations."""
        self._dialog_open = True
        try:
            selection = dialog(self, *arguments)
        finally:
            self._dialog_open = False
        if isinstance(selection, tuple):
            selection = selection[0]
        return selection if self.can_start() else None

    def launch(self, kind, job):
        if not self.can_start():
            return False
        self.set_inputs_enabled(False)
        return self.runner.start(kind, job)

    @Slot()
    def stop(self):
        self.runner.cancel()

    @Slot(object)
    def _finish(self, outcome):
        if self._disposed:
            return
        self.set_inputs_enabled(not self._disposing)
        self.finish_operation(outcome)

    def request_disposal(self, callback):
        self._disposing = True
        self.set_inputs_enabled(False)
        self.stop()
        waiting = list(self.runners)

        def stop_next():
            if waiting:
                waiting.pop().quiesce(stop_next)
                return
            self._disposed = True
            callback()

        stop_next()

    def activate(self):
        if not self.runner.busy:
            self._disposed = self._disposing = False
            for runner in self.runners:
                runner.resume()
            self.set_inputs_enabled(True)


class OperationPage(RunnerPage):
    """Add the operation panel and the activity log."""

    # Text and role, for the status bar.
    state_changed = Signal(str, str)

    def __init__(self, name, theme_manager, log_placeholder, parent=None):
        super().__init__(name, theme_manager, parent)
        self._stopped_by_focus = False
        self.operation = OperationPanel(self.start_execution, self.stop)
        self.log_panel = LogPanel(theme_manager, log_placeholder)
        self.log = ActivityLog(self.append_log)
        self.runner.log.connect(self.append_log)
        self.runner.progress.connect(self.update_progress)

    def start_execution(self):
        raise NotImplementedError

    @Slot(object)
    def append_log(self, entry):
        if not self._disposed:
            self.log_panel.append(entry)

    @Slot(int)
    def update_progress(self, value):
        if not self._disposed:
            self.operation.set_progress(value)

    def set_status(self, text, role="neutral", state=None):
        """``state`` is the short text of the status bar."""
        self.operation.set_status(text, role)
        self.state_changed.emit(text if state is None else state, role)

    def launch(self, kind, job, status, measured=True):
        if not self.can_start():
            return False
        self.operation.set_progress(0)
        self.operation.set_busy(True, measured)
        self.set_status(status, "info")
        started = super().launch(kind, job)
        self.operation.stop_button.setFocus()
        return started

    @Slot()
    def stop(self):
        if self.runner.busy and not self.runner.context.cancel_event.is_set():
            self.runner.cancel()
            self.set_status("Interrompendo depois da etapa atual…", "warning")
            # A disabled button loses the focus; it goes back when the job ends.
            self._stopped_by_focus = self.operation.stop_button.hasFocus()
            self.operation.stop_button.setEnabled(False)
            self.log.warning("Pedido de interrupção recebido.")

    def finish_operation(self, outcome):
        had_focus = self._stopped_by_focus or self.operation.stop_button.hasFocus()
        self._stopped_by_focus = False
        if outcome.status in ("completed", "empty"):
            self.operation.set_progress(100)
        self.operation.set_busy(False)
        self.operation.execute_button.setEnabled(not self._disposing)
        if had_focus:
            self.operation.execute_button.setFocus()
        text, role = OUTCOME_STATES[outcome.status]
        self.set_status(outcome.error or text, role, state=text)
        if outcome.error:
            self.log.error(outcome.error)

    def activate(self):
        super().activate()
        if not self.runner.busy:
            self.operation.set_busy(False)
        self.state_changed.emit("", "neutral")
