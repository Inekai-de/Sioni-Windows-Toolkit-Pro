"""Synthetic releases must remain newer than the application under test."""


def newer_version(steps=1):
    from app.app_info import APP_VERSION_NUMBER

    parts = APP_VERSION_NUMBER.split('.')
    parts[-1] = str(int(parts[-1]) + steps)
    return '.'.join(parts)
