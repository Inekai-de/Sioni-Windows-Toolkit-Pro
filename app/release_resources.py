from __future__ import annotations

from pathlib import Path

from .runtime_paths import distribution_root, is_frozen, resource_path, source_root


def bundled_release_root() -> Path:
    """Return the release-document mirror bundled through ``app/assets``."""
    return resource_path("app", "assets", "release_docs")


def release_document_roots() -> tuple[Path, ...]:
    """Return trusted release-document roots in runtime preference order.

    Source runs use the project root so developers inspect the editable files.
    Frozen runs prefer the immutable bundled mirror; optional documents placed
    next to the executable remain a fallback only.
    """
    bundled = bundled_release_root()
    roots = (bundled, distribution_root()) if is_frozen() else (source_root(), bundled)
    unique: list[Path] = []
    for root in roots:
        if root not in unique:
            unique.append(root)
    return tuple(unique)


def release_document_root() -> Path:
    """Return the first root containing the current release's core documents."""
    for root in release_document_roots():
        if (root / "README.txt").is_file() and (root / "BUILD_INFO.txt").is_file():
            return root
    return release_document_roots()[0]


def release_document_path(*parts: object, required: bool = False) -> Path:
    """Resolve a release document from the source or frozen resource mirror."""
    # resource_path performs the same absolute/traversal/NUL validation used by
    # other bundled resources. Its returned relative suffix is then applied to
    # each trusted release-document root.
    bundled_candidate = resource_path("app", "assets", "release_docs", *parts)
    relative = bundled_candidate.relative_to(bundled_release_root())
    candidates = tuple(root / relative for root in release_document_roots())
    for candidate in candidates:
        if candidate.exists():
            return candidate
    if required:
        searched = ", ".join(str(path) for path in candidates)
        raise FileNotFoundError(f"Required release document not found; searched: {searched}")
    return candidates[0]
