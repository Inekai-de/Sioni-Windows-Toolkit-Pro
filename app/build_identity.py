"""One copyable runtime identity for About and the existing support preview."""
import platform
import sys

from .layout_variant import LAYOUT_VARIANT
from .app_info import APP_NAME, APP_VERSION_NUMBER, DATA_DIR, STORAGE_SELECTION
from .runtime_paths import distribution_root
from sioni_update.qt import UPDATER_REVISION

BUILD_ID = 'SioniStandard2026-3.0'


def runtime_identity():
    return {'app': APP_NAME, 'version': APP_VERSION_NUMBER, 'build': BUILD_ID,
            'layout_variant': LAYOUT_VARIANT, 'updater': UPDATER_REVISION, 'executable': sys.executable,
            'program_directory': str(distribution_root()), 'data_directory': str(DATA_DIR),
            'storage_mode': STORAGE_SELECTION.mode,
            'execution': 'EXE' if getattr(sys, 'frozen', False) else 'Python',
            'python': platform.python_version()}


def identity_text():
    return '\n'.join(f'{key}: {value}' for key, value in runtime_identity().items())


def update_support_snapshot():
    from sioni_update.preferences import PreferencesStore
    state = PreferencesStore(DATA_DIR / 'app-updates').read()
    return {'identity': runtime_identity(),
            'preferences': {key: state[key] for key in ('automatic', 'last_attempt', 'last_success', 'availability', 'skip') if key in state}}
