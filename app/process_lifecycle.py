from __future__ import annotations

from contextlib import suppress


def owns_process(owner: object, process: object, *, attribute: str = "_process") -> bool:
    """Return whether *process* is still the active process owned by *owner*."""

    with suppress(RuntimeError, AttributeError):
        return getattr(owner, attribute, None) is process
    return False


def release_process_object(
    process: object,
    *,
    owner: object,
    attribute: str = "_process",
    released_ids: set[int] | None = None,
) -> bool:
    """Clear an owned process reference and request Qt-side object deletion once.

    An older process is allowed to release itself without clearing a newer
    replacement stored in the same owner attribute. ``released_ids`` makes the
    deletion request idempotent when a failed start is followed by a delayed Qt
    signal from the same process object.
    """

    process_id = id(process)
    if released_ids is not None:
        if process_id in released_ids:
            return False
        released_ids.add(process_id)

    if owns_process(owner, process, attribute=attribute):
        with suppress(RuntimeError, AttributeError):
            setattr(owner, attribute, None)

    delete_later = getattr(process, "deleteLater", None)
    if callable(delete_later):
        with suppress(RuntimeError):
            delete_later()
    return True
