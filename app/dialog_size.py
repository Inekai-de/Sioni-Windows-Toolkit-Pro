"""Keep new comfort dialogs inside the available desktop at high DPI."""


def fit_dialog(dialog, width, height, *, available=None):
    screen = dialog.screen()
    size = available if available is not None else screen.availableGeometry().size() if screen else None
    if size is not None:
        width = min(width, max(1, size.width() - 32))
        height = min(height, max(1, size.height() - 48))
    dialog.resize(width, height)
