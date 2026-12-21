"""Settings shared by the interface and the services."""

from config.settings import ApplicationSettings


class AppState:
    def __init__(self):
        self.settings = ApplicationSettings()


app_state = AppState()
