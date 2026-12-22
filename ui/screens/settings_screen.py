"""Supplier accounts, request limits and printer."""

from functools import partial
from html import escape

from PySide6.QtCore import QLocale, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from config import vault
from config.preferences import PortalLimits
from config.profile import (
    MAXIMUM_ATTEMPTS,
    MAXIMUM_REQUESTS_PER_SECOND,
    PortalProfile,
    ProfileError,
    load_profile,
)
from config.settings import account_variable
from core.app_state import app_state
from core.i18n import text
from operations.access import check_access
from operations.documents import load_printers
from ui.language import language_manager, phrase
from ui.theme import CONTROL, SPACE, label, line
from ui.widgets.controls import action_button, combobox, rewrite, show_phrase
from ui.widgets.links import link, link_label
from ui.widgets.operation_page import RunnerPage

# Keys of the titles and of their explanations.
TITLES = (
    ("settings.use", None),
    ("settings.username", None),
    ("settings.password", None),
    ("settings.rate", "settings.rate_hint"),
    ("settings.attempts", "settings.attempts_hint"),
    ("settings.access", None),
)
TEXT_WIDTH = 180
NUMBER_WIDTH = 84


class SupplierRow:
    """One supplier in the grid: whether to use it, its account and its limits."""

    def __init__(self, name, test_access, forget_password):
        self.name = name
        self.supplier = name
        self.original: PortalProfile | None = None
        self.selected = QCheckBox(name)
        self.address = link_label("muted")
        self.status = label("")
        self.widgets: tuple[QWidget, ...] = (self.selected,)
        try:
            self.original = self._load()
        except ProfileError:
            self.selected.setEnabled(False)
            show_phrase(self.status, self._profile_problem, "error")
            return

        connection = app_state.settings.connection(name)
        self.base_url = connection.account.base_url
        self.supplier = self.original.label
        self.selected.setText(self.supplier)
        self.selected.setChecked(name in app_state.settings.selected_profiles())
        self.username = QLineEdit(connection.account.username)
        self.password = QLineEdit(connection.account.password)
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.rate = QDoubleSpinBox()
        self.rate.setDecimals(1)
        self.rate.setRange(0.1, MAXIMUM_REQUESTS_PER_SECOND)
        self.rate.setValue(connection.profile.limits.requests_per_second)
        self.attempts = QSpinBox()
        self.attempts.setRange(1, MAXIMUM_ATTEMPTS)
        self.attempts.setValue(connection.profile.limits.max_attempts)
        self.fields = (self.username, self.password, self.rate, self.attempts)
        for field in self.fields:
            field.setFixedHeight(CONTROL["field"])
            written = isinstance(field, QLineEdit)
            field.setFixedWidth(TEXT_WIDTH if written else NUMBER_WIDTH)
        self.test_button = action_button("", partial(test_access, self))
        self.widgets = (self.selected, *self.fields, self.test_button)
        self.remember = QCheckBox()
        self.forget_button = action_button("", partial(forget_password, self))
        self.forget_button.setFixedHeight(26)
        # The line keeps its height when there is nothing to forget.
        policy = self.forget_button.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.forget_button.setSizePolicy(policy)
        if app_state.settings.can_remember_passwords:
            self.widgets += (self.remember, self.forget_button)
        else:
            self.remember.setEnabled(False)
        self.show_remembered()

    def _load(self) -> PortalProfile:
        return load_profile(self.name, app_state.settings.profiles_directory)

    def _profile_problem(self):
        """Read the profile again: the reason comes in the language in use."""
        try:
            self._load()
        except ProfileError as exc:
            return str(exc)
        return ""

    def refresh_language(self, colors):
        self.selected.setToolTip(text("settings.use"))
        rewrite(self.status)
        if not self.usable:
            return
        supplier = self.supplier
        for (key, _hint), field in zip(TITLES[1:], self.fields):
            name = text("settings.field_of", field=text(key), supplier=supplier)
            field.setAccessibleName(name)
        for field in (self.rate, self.attempts):
            field.setLocale(QLocale(language_manager.current))
        for button, key, name in (
            (self.test_button, "settings.test", "settings.test_supplier"),
            (self.remember, "settings.remember", "settings.remember_supplier"),
            (self.forget_button, "settings.forget", "settings.forget_supplier"),
        ):
            button.setText(text(key))
            button.setAccessibleName(text(name, supplier=supplier))
        self.refresh_theme(colors)

    @property
    def usable(self):
        return self.original is not None

    def place(self, grid, position):
        top = Qt.AlignmentFlag.AlignTop
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(self.selected)
        if self.usable:
            names.addWidget(self.address)
        remember = self.usable and vault.is_available()
        grid.addLayout(names, position, 0, 2 if remember else 1, 1, top)
        if not self.usable:
            grid.addWidget(self.status, position, 1, 1, 6, top)
            return
        for column, widget in enumerate((*self.fields, self.test_button), 1):
            grid.addWidget(widget, position, column, top)
        self.status.setMinimumHeight(CONTROL["field"])
        grid.addWidget(self.status, position, 6, top)
        if remember:
            password = QHBoxLayout()
            password.setSpacing(SPACE["inner"])
            password.setContentsMargins(0, 0, 0, SPACE["sm"])
            password.addWidget(self.remember)
            password.addWidget(self.forget_button)
            password.addStretch()
            grid.addLayout(password, position + 1, 2, 1, 5)

    def show_remembered(self):
        """Follow the vault: there is nothing to forget before a password is saved."""
        remembered = app_state.settings.remembers_password(self.name)
        self.remember.setChecked(remembered)
        self.forget_button.setVisible(remembered)

    def update_vault(self):
        """Save or remove the password, as the option says."""
        settings = app_state.settings
        if not settings.can_remember_passwords:
            return
        password = self.password.text()
        if self.remember.isChecked() and password:
            settings.remember_password(self.name, password)
        elif not self.remember.isChecked() and settings.remembers_password(self.name):
            vault.forget_password(self.name)
        self.show_remembered()

    def refresh_theme(self, colors):
        if not self.usable:
            return
        if self.base_url:
            self.address.setText(link(self.base_url, escape(self.base_url), colors))
        else:
            variable = account_variable(self.name, "URL")
            self.address.setText(text("settings.missing_variable", variable=variable))

    def limits(self):
        """Save only what differs from the profile, so its updates still apply."""
        if self.original is None:
            raise ValueError("A supplier without a valid profile has no limits.")
        profile = self.original.limits
        rate, attempts = round(self.rate.value(), 1), self.attempts.value()
        return PortalLimits(
            None if rate == round(profile.requests_per_second, 1) else rate,
            None if attempts == profile.max_attempts else attempts,
        )


class SettingsScreen(RunnerPage):
    title = "nav.settings"

    def __init__(self, theme_manager, parent=None):
        super().__init__(theme_manager, parent)
        settings = app_state.settings
        self._tested_row: SupplierRow | None = None
        self._printers_loaded = False
        self.rows = [
            SupplierRow(name, self.test_access, self.forget_password)
            for name in settings.available_profiles()
        ]
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*([SPACE["md"]] * 4))
        layout.setSpacing(SPACE["md"])
        self.suppliers_title = label("", "heading")
        layout.addWidget(self.suppliers_title)
        self.column_titles = [label("", "muted", wrap=False) for _title in TITLES]
        self.no_profiles = label("")
        self.password_note = label("", "muted")
        if self.rows:
            layout.addLayout(self._build_grid())
            layout.addWidget(self.password_note)
        else:
            self.no_profiles.setMaximumWidth(560)
            layout.addWidget(self.no_profiles)
        layout.addWidget(line())

        self.printer_title = label("", "heading")
        layout.addWidget(self.printer_title)
        self.printer_box = combobox()
        self.printer_box.setFixedWidth(320)
        self.printer_box.addItem("", "")
        if settings.preferences.printer:
            self.printer_box.addItem(
                settings.preferences.printer, settings.preferences.printer
            )
            self.printer_box.setCurrentIndex(1)
        self.printer_message = label("")
        if settings.demo is not None:
            show_phrase(self.printer_message, phrase("settings.demo_printing"), "muted")
        printer = QHBoxLayout()
        printer.setSpacing(SPACE["md"])
        printer.addWidget(self.printer_box)
        printer.addWidget(self.printer_message, 1)
        layout.addLayout(printer)
        layout.addWidget(line())

        footer = QHBoxLayout()
        footer.setSpacing(SPACE["md"])
        self.save_button = action_button("", self.save, "primary")
        self.save_button.setToolTip("Ctrl+S")
        footer.addWidget(self.save_button)
        self.message = label("")
        footer.addWidget(self.message, 1)
        layout.addLayout(footer)
        layout.addStretch()
        theme_manager.changed.connect(self.refresh_theme)
        self.refresh_language()

    def refresh_language(self):
        super().refresh_language()
        self.suppliers_title.setText(text("settings.suppliers"))
        for title, (key, hint) in zip(self.column_titles, TITLES):
            title.setText(text(key))
            title.setToolTip(text(hint) if hint else "")
        for row in self.rows:
            row.refresh_language(self.theme_manager.colors)
        self.no_profiles.setText(text("settings.no_profile"))
        if not vault.is_available():
            note = text("settings.no_vault_note")
        elif app_state.settings.demo is None:
            note = text("settings.vault_note", vault=vault.vault_name())
        else:
            note = text("settings.demo_note")
        self.password_note.setText(note)
        self.printer_title.setText(text("settings.printer"))
        self.printer_box.setAccessibleName(text("settings.printer_name"))
        self.printer_box.setItemText(0, text("settings.default_printer"))
        self.save_button.setText(text("settings.save"))
        rewrite(self.printer_message, self.message)

    def _build_grid(self):
        grid = QGridLayout()
        grid.setHorizontalSpacing(SPACE["inner"])
        grid.setVerticalSpacing(SPACE["sm"])
        for column, title in enumerate(self.column_titles):
            grid.addWidget(title, 0, column)
        for index, row in enumerate(self.rows):
            # The option of the password takes a second line of the grid.
            row.place(grid, 1 + 2 * index)
        grid.setColumnMinimumWidth(0, 230)
        grid.setColumnStretch(len(TITLES), 1)
        return grid

    def activate(self):
        super().activate()
        show_phrase(self.message)
        demo = app_state.settings.demo is not None
        if not demo and not self._printers_loaded and self.can_start():
            self.launch("printers", load_printers)

    def refresh_theme(self):
        for row in self.rows:
            row.refresh_theme(self.theme_manager.colors)

    def set_inputs_enabled(self, enabled):
        for row in self.rows:
            for widget in row.widgets if row.usable else ():
                widget.setEnabled(enabled)
        self.printer_box.setEnabled(enabled)
        self.save_button.setEnabled(enabled)

    def test_access(self, row):
        if not self.can_start():
            return
        self._apply_accounts()
        self._tested_row = row
        show_phrase(row.status, phrase("settings.checking"), "info")
        connection = app_state.settings.connection(row.name)
        self.launch("access", partial(check_access, connection=connection))

    def forget_password(self, row):
        if not self.can_start():
            return
        settings = app_state.settings
        try:
            settings.forget_password(row.name)
        except vault.VaultError:
            show_phrase(row.status, phrase("settings.vault_not_removed"), "error")
            return
        row.password.setText(settings.connection(row.name).account.password)
        row.password.setFocus()
        row.show_remembered()
        removed = "settings.vault_removed"
        if row.password.text():
            removed = "settings.vault_removed_env"
        show_phrase(row.status, phrase(removed), "success")

    def save(self):
        if not self.can_start():
            return
        settings = app_state.settings
        self._apply_accounts()
        usable = [row for row in self.rows if row.usable]
        preferences = settings.preferences
        preferences.profiles = [r.name for r in usable if r.selected.isChecked()]
        preferences.printer = self.printer_box.currentData()
        for row in usable:
            preferences.limits[row.name] = row.limits()
        try:
            settings.save_preferences()
        except OSError:
            show_phrase(self.message, phrase("settings.not_saved"), "error")
            return
        for row in usable:
            try:
                row.update_vault()
            except vault.VaultError:
                show_phrase(row.status, phrase("settings.vault_not_changed"), "error")
                problem = partial(self._vault_problem, row.supplier)
                show_phrase(self.message, problem, "error")
                return
        show_phrase(self.message, phrase("settings.saved"), "success")

    @staticmethod
    def _vault_problem(supplier):
        error = text("settings.vault_not_changed")
        return text("settings.supplier_error", supplier=supplier, error=error)

    def finish_operation(self, outcome):
        if self.runner.kind == "access" and self._tested_row is not None:
            status = self._tested_row.status
            if outcome.status == "completed":
                show_phrase(status, phrase("settings.access_confirmed"), "success")
            elif outcome.status == "cancelled":
                show_phrase(status)
            else:
                show_phrase(status, outcome.error, "error")
            return
        if outcome.data is None:
            return
        printers, _default = outcome.data
        self._printers_loaded = True
        for printer in printers:
            if self.printer_box.findData(printer) < 0:
                self.printer_box.addItem(printer, printer)
        if not printers:
            problem = outcome.error or phrase("settings.no_printer")
            show_phrase(self.printer_message, problem, "muted")

    def _apply_accounts(self):
        for row in self.rows:
            if row.usable:
                app_state.settings.set_credentials(
                    row.name, row.username.text().strip(), row.password.text()
                )
