from __future__ import annotations


class ProgressGenerationGuard:
    """Issue unique ownership tokens for one shared progress surface.

    Background operations can finish out of order. A completion callback may
    update or hide the shared progress widget only while its token still owns
    the visible generation.
    """

    def __init__(self) -> None:
        self._generation = 0
        self._next_generation = 0

    @property
    def current(self) -> int:
        return self._generation

    def reserve(self) -> int:
        """Issue a unique token without replacing the visible operation."""
        self._next_generation += 1
        return self._next_generation

    def begin(self) -> int:
        self._generation = self.reserve()
        return self._generation

    def owns(self, generation: int | None) -> bool:
        return generation is not None and generation == self._generation
