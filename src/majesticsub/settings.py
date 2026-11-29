"""Per-user preferences for the desktop shell."""

from PySide6.QtCore import QByteArray, QSettings


def user_settings() -> QSettings:
    return QSettings(
        QSettings.Format.IniFormat, QSettings.Scope.UserScope, "Majesticsub", "Majesticsub"
    )


def remembers_window_geometry(settings: QSettings) -> bool:
    return settings.value("window/rememberGeometry", True, type=bool)


def window_geometry(settings: QSettings) -> QByteArray:
    if remembers_window_geometry(settings):
        return settings.value("window/geometry", QByteArray(), type=QByteArray)
    return QByteArray()


def store_window_geometry(settings: QSettings, geometry: QByteArray) -> None:
    if remembers_window_geometry(settings):
        settings.setValue("window/geometry", geometry)
    else:
        settings.remove("window/geometry")
    settings.sync()
