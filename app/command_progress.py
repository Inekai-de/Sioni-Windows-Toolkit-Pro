from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Literal

# Windows repair tools emit both integer and decimal percentages. The leading
# boundary explicitly includes decimal separators so ``25.1%`` cannot be
# misread as the trailing ``1%``.
_PROGRESS_PERCENT_RE = re.compile(r"(?<![\d.,])(?P<value>(?:100(?:[.,]0+)?|(?:\d{1,2})(?:[.,]\d+)?))\s*%")
_CHKDSK_OVERALL_PROGRESS_RE = re.compile(
    r"(?i)\b(?:insgesamt|total|totale|overall)\s*:\s*"
    r"(?P<value>(?:100(?:[.,]0+)?|(?:\d{1,2})(?:[.,]\d+)?))\s*%"
)

ProgressPolicy = Literal["total_percent", "chkdsk_overall", "static"]


@dataclass(frozen=True)
class CommandProgressUpdate:
    """Parsed progress information for one process-output chunk."""

    percent: int | None = None
    status: str | None = None


def _percent_from_match(match: re.Match[str]) -> int | None:
    raw = match.group("value").replace(",", ".")
    try:
        numeric = float(raw)
    except ValueError:
        return None
    if not 0.0 <= numeric <= 100.0:
        return None
    # Never claim a step that the underlying Windows tool has not reached yet.
    return int(numeric)


def extract_latest_progress_percent(text: str) -> int | None:
    """Return the last complete percentage in *text* as an integer 0..100."""

    if not text:
        return None

    latest: int | None = None
    for match in _PROGRESS_PERCENT_RE.finditer(text):
        parsed = _percent_from_match(match)
        if parsed is not None:
            latest = parsed
    return latest


def extract_chkdsk_overall_progress(text: str) -> int | None:
    """Return CHKDSK's command-level ``Insgesamt``/``Total`` percentage.

    CHKDSK prints both phase-local and total percentages, for example
    ``Phase: 51%; Insgesamt: 18%``. Only the total value is allowed to drive the
    shared command progress bar. Phase-local percentages are status text only.
    """

    if not text:
        return None

    latest: int | None = None
    for match in _CHKDSK_OVERALL_PROGRESS_RE.finditer(text):
        parsed = _percent_from_match(match)
        if parsed is not None:
            latest = parsed
    return latest


_TOTAL_PROGRESS_COMMAND_PREFIXES = (
    "dism ",
    "sfc ",
)

_STATIC_CONTEXT_PROGRESS_PREFIXES = (
    "powercfg ",
    "optimize-volume ",
)


def _normalize_command_for_progress_policy(command: str) -> str:
    normalized = " ".join((command or "").strip().lower().split())
    if normalized.startswith("%systemroot%\\system32\\"):
        normalized = normalized.removeprefix("%systemroot%\\system32\\")
    if normalized.startswith("c:\\windows\\system32\\"):
        normalized = normalized.removeprefix("c:\\windows\\system32\\")
    return normalized


def command_progress_policy(command: str) -> ProgressPolicy:
    """Return the app-wide progress contract for one command line.

    The policy is deliberately explicit. A command is never allowed to feed a
    random percent sign into the global progress bar. CHKDSK is special because
    ``Phase`` is local progress while ``Insgesamt``/``Total`` is command-level
    progress.
    """

    normalized = _normalize_command_for_progress_policy(command)
    if not normalized:
        return "static"
    if normalized.startswith("chkdsk "):
        return "chkdsk_overall"
    if normalized.startswith(_STATIC_CONTEXT_PROGRESS_PREFIXES):
        return "static"
    if normalized.startswith(_TOTAL_PROGRESS_COMMAND_PREFIXES):
        return "total_percent"
    return "static"


def command_allows_numeric_progress(command: str) -> bool:
    """Return True only when the command has a known global progress source."""

    return command_progress_policy(command) in {"total_percent", "chkdsk_overall"}


def command_has_phase_progress(command: str) -> bool:
    """Return True for tools whose console output describes named phases."""

    return command_progress_policy(command) == "chkdsk_overall"


_CHKDSK_PHASE_PATTERNS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("stage 1", "phase 1", "étape 1", "etapa 1", "fase 1", "basisdateisystemstruktur", "dateiüberprüfung", "dateiueberpruefung"), "CHKDSK: Dateisystemstruktur wird geprüft"),
    (("file verification completed", "dateiüberprüfung beendet", "dateiueberpruefung beendet"), "CHKDSK: Dateiüberprüfung abgeschlossen"),
    (("stage 2", "phase 2", "étape 2", "etapa 2", "fase 2", "dateinamenverknüpfung", "dateinamenverknuepfung", "indexeinträge", "indexeintraege", "indexprüfung", "indexpruefung"), "CHKDSK: Indexprüfung läuft"),
    (("index verification completed", "indexüberprüfung beendet", "indexueberpruefung beendet", "indexprüfung beendet", "indexpruefung beendet"), "CHKDSK: Indexprüfung abgeschlossen · weitere Phasen laufen"),
    (("stage 3", "phase 3", "étape 3", "etapa 3", "fase 3", "sicherheitsbeschreibungen", "security descriptors"), "CHKDSK: Sicherheitsbeschreibungen werden geprüft"),
    (("security descriptor verification completed", "überprüfung der sicherheitsbeschreibungen beendet", "ueberpruefung der sicherheitsbeschreibungen beendet"), "CHKDSK: Sicherheitsprüfung abgeschlossen · Abschluss läuft"),
    (("usn-journal", "usn journal", "usn"), "CHKDSK: USN-Journal wird geprüft"),
    (("windows has scanned the file system", "windows hat das dateisystem überprüft", "windows hat das dateisystem ueberprueft"), "CHKDSK: Prüfung abgeschlossen"),
)


def command_phase_status_from_output(command: str, text: str) -> str | None:
    """Return a human readable phase status for phase-based tools.

    The returned text is deliberately not a percentage. It may be displayed next
    to the shared progress bar, but phase-local percentages must not drive the
    command-level progress value.
    """

    if not command_has_phase_progress(command) or not text:
        return None
    normalized_text = text.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue")
    # Prefer the latest phase mention in the current output chunk/buffer.
    latest_index = -1
    latest_status: str | None = None
    for needles, status in _CHKDSK_PHASE_PATTERNS:
        for needle in needles:
            index = normalized_text.rfind(needle.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue"))
            if index > latest_index:
                latest_index = index
                latest_status = status
    return latest_status


class CommandProgressStream:
    """Parse percentages safely across arbitrary process-output chunks.

    QProcess does not preserve logical console-line boundaries. A value such as
    ``25,1 %`` may arrive as ``"25,"`` and ``"1 %"``. Stateless parsing of the
    second chunk would repeat the original bug and report one percent. The
    stream keeps only a small tail, accepts matches that consume newly arrived
    text, and never replays a percentage that was fully contained in the old
    tail.
    """

    def __init__(self, *, carry_limit: int = 256) -> None:
        self._carry_limit = max(64, int(carry_limit))
        self._carry = ""

    def reset(self) -> None:
        self._carry = ""

    def feed(self, text: str) -> int | None:
        """Compatibility wrapper for plain total-percent commands."""

        return self.feed_total_percent(text)

    def _parse_latest_new_match(self, pattern: re.Pattern[str], combined: str, boundary: int) -> int | None:
        latest: int | None = None
        for match in pattern.finditer(combined):
            # Ignore matches already fully parsed from the preceding chunk.
            if match.end() <= boundary:
                continue
            parsed = _percent_from_match(match)
            if parsed is not None:
                latest = parsed
        return latest

    def _combine(self, text: str) -> tuple[str, int]:
        old_carry = self._carry
        combined = old_carry + text
        return combined, len(old_carry)

    def _store_tail(self, combined: str) -> None:
        self._carry = combined[-self._carry_limit :]

    def feed_total_percent(self, text: str) -> int | None:
        if not text:
            return None
        combined, boundary = self._combine(text)
        latest = self._parse_latest_new_match(_PROGRESS_PERCENT_RE, combined, boundary)
        self._store_tail(combined)
        return latest

    def feed_chkdsk_overall_percent(self, text: str) -> int | None:
        if not text:
            return None
        combined, boundary = self._combine(text)
        latest = self._parse_latest_new_match(_CHKDSK_OVERALL_PROGRESS_RE, combined, boundary)
        self._store_tail(combined)
        return latest

    def feed_command(self, command: str, text: str) -> CommandProgressUpdate:
        """Parse one chunk according to the command's progress policy."""

        if not text:
            return CommandProgressUpdate()

        combined, boundary = self._combine(text)
        policy = command_progress_policy(command)
        status = command_phase_status_from_output(command, combined)
        percent: int | None = None
        if policy == "total_percent":
            percent = self._parse_latest_new_match(_PROGRESS_PERCENT_RE, combined, boundary)
        elif policy == "chkdsk_overall":
            percent = self._parse_latest_new_match(_CHKDSK_OVERALL_PROGRESS_RE, combined, boundary)
        self._store_tail(combined)
        return CommandProgressUpdate(percent=percent, status=status)
