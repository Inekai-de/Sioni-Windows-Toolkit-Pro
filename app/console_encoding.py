from __future__ import annotations

import codecs
import locale
import os
import unicodedata
from collections.abc import Iterable


def _windows_codepage(kind: str) -> str:
    """Return the current Windows ANSI/OEM codec name when available."""
    if os.name != "nt":
        return ""
    try:
        import ctypes

        windll = getattr(ctypes, "windll", None)
        if windll is None:
            return ""
        kernel32 = windll.kernel32
        value = kernel32.GetACP() if kind == "ansi" else kernel32.GetOEMCP()
        return f"cp{int(value)}" if value else ""
    except Exception:
        return ""


def _candidate_encodings(preferred: str | None = None) -> list[str]:
    # Redirected Windows tools are not consistent: some write ANSI, some OEM,
    # while newer tools use UTF-8. Keep both native code pages and score the
    # decoded text instead of trusting one global code page.
    values: Iterable[str] = (
        "utf-8-sig",
        "utf-8",
        _windows_codepage("ansi"),
        locale.getpreferredencoding(False) or "",
        "cp1252",
        preferred or "",
        _windows_codepage("oem"),
        "cp850",
        "latin-1",
    )
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        key = str(value or "").strip().lower()
        if key and key not in seen:
            seen.add(key)
            result.append(key)
    return result


def _decode_penalty(text: str) -> int:
    """Score obvious mojibake/control artifacts; lower is better."""
    penalty = 0
    for index, char in enumerate(text):
        code = ord(char)
        category = unicodedata.category(char)
        if char in {"\ufffd", "\x00"}:
            penalty += 100
        elif (code < 32 and char not in "\r\n\t") or 0x7F <= code <= 0x9F:
            penalty += 35
        elif 0x2500 <= code <= 0x259F:  # box/block glyphs such as the wrong ▀ for ß
            penalty += 30
        elif 0xD800 <= code <= 0xDFFF:
            penalty += 100

        # Typical sign of a wrong single-byte decoder: punctuation/numbers in
        # the middle of a word, e.g. "f³r" instead of "für".
        if (
            0 < index < len(text) - 1
            and text[index - 1].isalpha()
            and text[index + 1].isalpha()
            and category[:1] in {"P", "S", "N"}
            and char not in "-'’"
        ):
            penalty += 15

    for marker in ("Ã", "Â", "â€", "ðŸ", "ï»¿"):
        penalty += text.count(marker) * 20
    return penalty


def decode_console_output(data: bytes, preferred: str | None = None) -> str:
    """Decode redirected Windows command output without ANSI/OEM mojibake.

    Handles UTF-16 first, then evaluates UTF-8 plus the active Windows ANSI and
    OEM code pages. This fixes output such as ``Datensõtze``, ``gro▀e`` and
    ``Index³berpr³fung`` while retaining correct OEM output from tools that
    genuinely use the console code page.
    """
    raw = bytes(data or b"")
    if not raw:
        return ""

    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace")

    even_nulls = raw[0::2].count(0)
    odd_nulls = raw[1::2].count(0)
    half = max(1, len(raw) // 2)
    if odd_nulls / half > 0.25 and even_nulls / half < 0.10:
        return raw.decode("utf-16le", errors="replace")
    if even_nulls / half > 0.25 and odd_nulls / half < 0.10:
        return raw.decode("utf-16be", errors="replace")

    if all(byte < 0x80 for byte in raw):
        return raw.decode("ascii", errors="replace")

    candidates: list[tuple[int, int, str]] = []
    for priority, encoding in enumerate(_candidate_encodings(preferred)):
        try:
            text = raw.decode(encoding, errors="strict")
        except (LookupError, UnicodeDecodeError):
            continue
        candidates.append((_decode_penalty(text), priority, text))

    if candidates:
        candidates.sort(key=lambda item: (item[0], item[1]))
        return candidates[0][2]
    return raw.decode("utf-8", errors="replace")


class ConsoleOutputDecoder:
    """Keep incomplete characters across QProcess reads; one instance per command.

    ASCII can be delivered immediately. The initial non-ASCII sample chooses
    UTF-8, UTF-16 or the existing ANSI/OEM heuristic; an incremental decoder
    then retains partial code units until the next read or end of stream.
    """

    def __init__(self, preferred: str | None = None):
        self.preferred = preferred
        self._pending = bytearray()
        self._decoder = None
        self._at_start = True
        self._context = ""

    def _use(self, encoding: str, raw: bytes, final: bool) -> str:
        self._pending.clear()
        self._decoder = codecs.getincrementaldecoder(encoding)(errors="replace")
        return self._decoder.decode(raw, final=final)

    def decode(self, data: bytes, *, final: bool = False) -> str:
        if self._decoder is not None:
            return self._decoder.decode(data, final=final)
        self._pending.extend(data)
        raw = bytes(self._pending)
        if not raw:
            return ""
        # A BOM or the first UTF-16 code units may themselves span reads.
        if not final and self._at_start and len(raw) < 4:
            return ""
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            return self._use("utf-16", raw, final)
        if raw.startswith(b"\xef\xbb\xbf"):
            return self._use("utf-8-sig", raw, final)
        half = max(1, len(raw) // 2)
        even, odd = raw[0::2].count(0), raw[1::2].count(0)
        if odd / half > 0.25 and even / half < 0.10:
            return self._use("utf-16-le", raw, final)
        if even / half > 0.25 and odd / half < 0.10:
            return self._use("utf-16-be", raw, final)
        if all(byte < 128 for byte in raw):
            self._pending.clear()
            self._at_start = False
            decoded = raw.decode("ascii")
            self._context = (self._context + decoded)[-64:]
            return decoded
        probe = codecs.getincrementaldecoder("utf-8")(errors="strict")
        try:
            decoded = probe.decode(raw, final=final)
        except UnicodeDecodeError:
            # A short ANSI/OEM sample is ambiguous. Wait for word/line context,
            # but bound the buffer so long output continues to reach the UI.
            if not final and len(raw) < 512 and b"\n" not in raw and b"\r" not in raw:
                return ""
        else:
            if any(ord(char) >= 128 for char in decoded):
                return self._use("utf-8", raw, final)
            if not final:
                # Only the trailing UTF-8 prefix remains undecidable.
                pending, _ = probe.getstate()
                self._pending = bytearray(pending)
                self._at_start = False
                self._context = (self._context + decoded)[-64:]
                return decoded
            return self._use("utf-8", raw, final)
        candidates = []
        for priority, encoding in enumerate(_candidate_encodings(self.preferred)):
            try:
                decoded = raw.decode(encoding, errors="strict")
            except (LookupError, UnicodeDecodeError):
                continue
            candidates.append((_decode_penalty(self._context + decoded), priority, encoding))
        encoding = min(candidates)[2] if candidates else "utf-8"
        return self._use(encoding, raw, final)
