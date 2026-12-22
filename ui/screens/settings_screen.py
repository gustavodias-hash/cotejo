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
)

from config import vault
from config.preferences import PortalLimits
from config.profile import (
    MAXIMUM_ATTEMPTS,
    MAXIMUM_REQUESTS_PER_SECOND,
    ProfileError,
    load_profile,
)
from config.settings import account_variable
from core.app_state import app_state
from operations.access import check_access
from operations.documents import load_printers
from ui.theme import CONTROL, SPACE, label, line, set_message
from ui.widgets.controls import action_button, combobox
from ui.widgets.links import link, link_label
from ui.widgets.operation_page import RunnerPage

DEFAULT_PRINTER = "Impressora padrão do Windows"
NO_PROFILES = (
    "Nenhum perfil encontrado. Copie um dos arquivos demo-supplier da pasta "
    "profiles, adapte ao portal do fornecedor e abra o programa de novo. Para "
    "experimentar sem configurar nada, abra o programa com --demo."
)
TITLES = ("Usar nas consultas", "Usuário", "Senha", "Req./s", "Tentativas", "Acesso")
TITLE_TIPS = {
    "Req./s": "Máximo de requisições por segundo neste portal",
    "Tentativas": "Vezes que uma requisição é tentada antes de desistir",
}
REMEMBERED = (
    f"A senha lembrada fica no {vault.vault_name()}. Sem essa opção, ela vale até o "
    "programa fechar. O endereço e o usuário ficam no arquivo .env."
)
NOT_REMEMBERED = (
    "Usuário e senha valem até o programa fechar. Para guardar o acesso, use o "
    "arquivo .env."
)
DEMO_PASSWORDS = "No modo demo, nenhuma senha é guardada."
TEXT_WIDTH = 180
NUMBER_WIDTH = 84


class SupplierRow:
    """One supplier in the grid: whether to use it, its account and its limits."""

    def __init__(self, name, test_access, forget_password):
        self.name = name
        self.original = None
        self.selected = QCheckBox(name)
        self.selected.setToolTip("Usar nas consultas")
        self.address = link_label(role="muted")
        self.status = label("")
        self.widgets = (self.selected,)
        try:
            self.original = load_profile(name, app_state.settings.profiles_directory)
        except ProfileError as exc:
            self.selected.setEnabled(False)
            set_message(self.status, str(exc), "error")
            return

        connection = app_state.settings.connection(name)
        self.base_url = connection.account.base_url
        self.selected.setText(self.original.label)
        self.selected.setChecked(name in app_state.settings.selected_profiles())
        self.username = QLineEdit(connection.account.username)
        self.password = QLineEdit(connection.account.password)
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.rate = QDoubleSpinBox()
        self.rate.setLocale(QLocale("pt_BR"))
        self.rate.setDecimals(1)
        self.rate.setRange(0.1, MAXIMUM_REQUESTS_PER_SECOND)
        self.rate.setValue(connection.profile.limits.requests_per_second)
        self.attempts = QSpinBox()
        self.attempts.setRange(1, MAXIMUM_ATTEMPTS)
        self.attempts.setValue(connection.profile.limits.max_attempts)
        self.fields = (self.username, self.password, self.rate, self.attempts)
        for title, field in zip(TITLES[1:], self.fields):
            field.setFixedHeight(CONTROL["field"])
            text = isinstance(field, QLineEdit)
            field.setFixedWidth(TEXT_WIDTH if text else NUMBER_WIDTH)
            field.setAccessibleName(f"{title} de {self.original.label}")
        self.test_button = action_button("Testar", partial(test_access, self))
        self.test_button.setAccessibleName(f"Testar acesso a {self.original.label}")
        self.widgets = (self.selected, *self.fields, self.test_button)
        self.remember = QCheckBox("Lembrar senha neste computador")
        self.remember.setAccessibleName(
            f"Lembrar neste computador a senha de {self.original.label}"
        )
        self.forget_button = action_button(
            "Esquecer senha", partial(forget_password, self)
        )
        self.forget_button.setFixedHeight(26)
        # The line keeps its height when there is nothing to forget.
        policy = self.forget_button.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.forget_button.setSizePolicy(policy)
        self.forget_button.setAccessibleName(
            f"Esquecer a senha de {self.original.label}"
        )
        if app_state.settings.can_remember_passwords:
            self.widgets += (self.remember, self.forget_button)
        else:
            self.remember.setEnabled(False)
        self.show_remembered()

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
            self.address.setText(f"Falta {variable} no .env")

    def limits(self):
        """Save only what differs from the profile, so its updates still apply."""
        profile = self.original.limits
        rate, attempts = round(self.rate.value(), 1), self.attempts.value()
        return PortalLimits(
            None if rate == round(profile.requests_per_second, 1) else rate,
            None if attempts == profile.max_attempts else attempts,
        )


class SettingsScreen(RunnerPage):
    def __init__(self, theme_manager, parent=None):
        super().__init__("Configurações", theme_manager, parent)
        settings = app_state.settings
        self._tested_row = None
        self._printers_loaded = False
        self.rows = [
            SupplierRow(name, self.test_access, self.forget_password)
            for name in settings.available_profiles()
        ]
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*([SPACE["md"]] * 4))
        layout.setSpacing(SPACE["md"])
        layout.addWidget(label("Fornecedores", "heading"))
        self.no_profiles = label("" if self.rows else NO_PROFILES)
        if self.rows:
            layout.addLayout(self._build_grid())
            if not vault.is_available():
                text = NOT_REMEMBERED
            else:
                text = REMEMBERED if settings.demo is None else DEMO_PASSWORDS
            self.password_note = label(text, "muted")
            layout.addWidget(self.password_note)
        else:
            self.no_profiles.setMaximumWidth(560)
            layout.addWidget(self.no_profiles)
        layout.addWidget(line())

        layout.addWidget(label("Impressora", "heading"))
        self.printer_box = combobox("Impressora dos documentos")
        self.printer_box.setFixedWidth(320)
        self.printer_box.addItem(DEFAULT_PRINTER, "")
        if settings.preferences.printer:
            self.printer_box.addItem(
                settings.preferences.printer, settings.preferences.printer
            )
            self.printer_box.setCurrentIndex(1)
        self.printer_message = label(
            "No modo demo nada é impresso; as páginas vão para output/demo-prints/."
            if settings.demo is not None
            else "",
            "muted",
        )
        printer = QHBoxLayout()
        printer.setSpacing(SPACE["md"])
        printer.addWidget(self.printer_box)
        printer.addWidget(self.printer_message, 1)
        layout.addLayout(printer)
        layout.addWidget(line())

        footer = QHBoxLayout()
        footer.setSpacing(SPACE["md"])
        self.save_button = action_button("Salvar", self.save, "primary")
        self.save_button.setToolTip("Ctrl+S")
        footer.addWidget(self.save_button)
        self.message = label("")
        footer.addWidget(self.message, 1)
        layout.addLayout(footer)
        layout.addStretch()
        theme_manager.changed.connect(self.refresh_theme)
        self.refresh_theme()

    def _build_grid(self):
        grid = QGridLayout()
        grid.setHorizontalSpacing(SPACE["inner"])
        grid.setVerticalSpacing(SPACE["sm"])
        for column, text in enumerate(TITLES):
            title = label(text, "muted", wrap=False)
            title.setToolTip(TITLE_TIPS.get(text, ""))
            grid.addWidget(title, 0, column)
        for index, row in enumerate(self.rows):
            # The option of the password takes a second line of the grid.
            row.place(grid, 1 + 2 * index)
        grid.setColumnMinimumWidth(0, 230)
        grid.setColumnStretch(len(TITLES), 1)
        return grid

    def activate(self):
        super().activate()
        set_message(self.message)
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
        set_message(row.status, "Conferindo…", "info")
        connection = app_state.settings.connection(row.name)
        self.launch("access", partial(check_access, connection=connection))

    def forget_password(self, row):
        if not self.can_start():
            return
        settings = app_state.settings
        try:
            settings.forget_password(row.name)
        except vault.VaultError:
            set_message(row.status, "A senha não pôde ser removida do cofre.", "error")
            return
        row.password.setText(settings.connection(row.name).account.password)
        row.password.setFocus()
        row.show_remembered()
        text = "Senha removida do cofre."
        if row.password.text():
            text += " Agora vale a do arquivo .env."
        set_message(row.status, text, "success")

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
            set_message(self.message, "As configurações não foram gravadas.", "error")
            return
        for row in usable:
            try:
                row.update_vault()
            except vault.VaultError:
                text = "A senha não pôde ser alterada no cofre."
                set_message(row.status, text, "error")
                set_message(self.message, f"{row.original.label}: {text}", "error")
                return
        set_message(self.message, "Configurações salvas.", "success")

    def finish_operation(self, outcome):
        if self.runner.kind == "access":
            status = self._tested_row.status
            if outcome.status == "completed":
                set_message(status, "Acesso confirmado.", "success")
            elif outcome.status == "cancelled":
                set_message(status)
            else:
                set_message(status, outcome.error, "error")
            return
        if outcome.data is None:
            return
        printers, _default = outcome.data
        self._printers_loaded = True
        for printer in printers:
            if self.printer_box.findData(printer) < 0:
                self.printer_box.addItem(printer, printer)
        if not printers:
            text = outcome.error or "Nenhuma impressora foi encontrada."
            self.printer_message.setText(text)

    def _apply_accounts(self):
        for row in self.rows:
            if row.usable:
                app_state.settings.set_credentials(
                    row.name, row.username.text().strip(), row.password.text()
                )
