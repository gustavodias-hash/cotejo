"""Lifecycle shared by the pages that run jobs; each screen adds its own flow."""

from PySide6.QtCore import Signal, Slot

from core.activity_log import ActivityLog
from core.i18n import text
from ui.language import phrase
from ui.operation_runner import OperationRunner
from ui.widgets.log_panel import LogPanel
from ui.widgets.operation_panel import OperationPanel
from ui.widgets.page import Page

OUTCOME_STATES = {
    "completed": ("operation.completed", "success"),
    "cancelled": ("operation.cancelled", "warning"),
    "error": ("operation.error", "error"),
    "empty": ("operation.empty", "warning"),
}


class RunnerPage(Page):
    """One background job at a time; leaving the page interrupts it."""

    def __init__(self, theme_manager, parent=None):
        super().__init__(parent)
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

    # Phrase and role, for the status bar.
    state_changed = Signal(object, str)

    def __init__(self, theme_manager, log_placeholder, parent=None):
        super().__init__(theme_manager, parent)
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

    @Slot(int, int)
    def update_progress(self, done, total):
        if not self._disposed:
            self.operation.set_progress(done, total)

    def set_status(self, message, role="neutral", state=None):
        """``state`` is the short phrase of the status bar."""
        self.operation.set_status(message, role)
        self.state_changed.emit(message if state is None else state, role)

    def launch_operation(self, kind, job, status, measured=True):
        """Launch a job and show ``status`` and the progress in the panel."""
        if not self.can_start():
            return False
        self.operation.set_progress(0, 0)
        self.operation.set_busy(True, measured)
        self.set_status(status, "info")
        started = self.launch(kind, job)
        self.operation.stop_button.setFocus()
        return started

    @Slot()
    def stop(self):
        context = self.runner.context
        if context is not None and not context.cancel_event.is_set():
            self.runner.cancel()
            self.set_status(phrase("operation.stopping"), "warning")
            # A disabled button loses the focus; it goes back when the job ends.
            self._stopped_by_focus = self.operation.stop_button.hasFocus()
            self.operation.stop_button.setEnabled(False)
            self.log.warning(text("operation.stop_requested"))

    def finish_operation(self, outcome):
        had_focus = self._stopped_by_focus or self.operation.stop_button.hasFocus()
        self._stopped_by_focus = False
        self.operation.set_busy(False)
        self.operation.execute_button.setEnabled(not self._disposing)
        if had_focus:
            self.operation.execute_button.setFocus()
        key, role = OUTCOME_STATES[outcome.status]
        self.set_status(outcome.error or phrase(key), role, state=phrase(key))
        if outcome.error:
            self.log.error(outcome.error)

    def activate(self):
        super().activate()
        if not self.runner.busy:
            self.operation.set_busy(False)
        self.state_changed.emit("", "neutral")
