import os
import tempfile
from pathlib import Path

from .runtime_paths import distribution_root, is_writable_directory

from .layout_variant import LAYOUT_VARIANT

APP_NAME = "Sioni Windows Toolkit Pro"
APP_WEBSITE = "https://sioni.de"
APP_VERSION_NUMBER = "3.1.1"
APP_EDITION = "Pro"
APP_RELEASE_STAGE = ""
APP_VERSION = "3.1.1"
APP_SHORT_NAME = f"SWT {APP_VERSION}"
APP_WINDOW_TITLE = f"{APP_NAME} {APP_VERSION}"
APP_COPYRIGHT = "(c) 2026 by Inekai"
APP_SUBTITLE = "Windows-Diagnose, Reparatur und Systemwerkzeuge übersichtlich an einem Ort"

# Optionaler Projektlink ist in dieser Version deaktiviert.
DONATION_LINKS_ENABLED = False
DONATION_PAYPAL_EMAIL = ""
DONATION_PAYPAL_URL = ""


def _is_writable_dir(path: Path) -> bool:
    """Return True if the directory can be created and written to.

    Wichtig für Windows Ransomware-Schutz / Überwachter Ordnerzugriff:
    Die App soll nicht beim Start abbrechen, nur weil Dokumente/Desktop/Downloads
    blockiert sind. Der gemeinsame Laufzeitpfad verwendet dafür eine eindeutige
    temporäre Prüfdatei und überschreibt keine feste Markerdatei.
    """
    return is_writable_directory(path)


PORTABLE_FLAG_NAME = "portable.flag"
PORTABLE_DATA_DIR_NAME = "Data"

# Die Speichermodus-Auflösung liegt separat, damit installierter, portabler und
# benutzerdefinierter Betrieb denselben zentralen Vertrag verwenden. Die Namen
# bleiben hier als kompatible API erhalten.
from .storage_profiles import (
    portable_data_dir,
    portable_flag_path,
    portable_mode_enabled,
    resolve_storage_selection,
)


def user_data_dir() -> Path:
    return resolve_storage_selection().data_dir


STORAGE_SELECTION = resolve_storage_selection()
STORAGE_FALLBACK_REASON = STORAGE_SELECTION.fallback_reason


# Aktueller Datenpfad: Keine Start-Schreibzugriffe in Documents/Dokumente.
# Das reduziert Blockaden durch Windows Defender "Überwachter Ordnerzugriff".
DATA_DIR = STORAGE_SELECTION.data_dir
LOG_DIR = DATA_DIR / "logs"
REPORT_DIR = DATA_DIR / "reparaturberichte"
HISTORY_DB = DATA_DIR / "history.sqlite"

SETTINGS_FILE = DATA_DIR / "app_settings.json"

APP_UPDATE_VERSION = "3.1.1"
