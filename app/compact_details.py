"""Concise main-page explanation; the existing Details dialog stays complete."""

from __future__ import annotations

from html import escape


def compact_overview_html(window, spec) -> str:
    tr = window._tr
    sections = []
    for key, default, text in (
        ("detail.heading_what", "Was macht der Befehl?", window._command_description(spec)),
        ("detail.heading_when_use", "Wann verwenden?", window._command_when_to_use(spec)),
    ):
        if text:
            sections.append(f"<h3>{escape(tr(key, default))}</h3><p>{escape(text)}</p>")
    raw_notes = (spec.notes,) if isinstance(spec.notes, str) else spec.notes or ()
    notes = [tr(f"command.{spec.id}.notes.{index}", note) for index, note in enumerate(raw_notes) if note]
    avoid = tr(f"command.{spec.id}.guide.not_use", window._category_guide(spec.category, "avoid"))
    if avoid and avoid not in notes:
        notes.append(avoid)
    if notes:
        title = tr("detail.heading_notes_simple", "Hinweise")
        sections.append(
            f"<h3>{escape(title)}</h3><ul>" + "".join(f"<li>{escape(note)}</li>" for note in notes) + "</ul>"
        )
    dark = window._icon_palette.dark
    text, heading = ("#e6edf7", "#a8d2ff") if dark else ("#182234", "#164e80")
    style = (
        f"body{{font-family:Segoe UI,Arial;font-size:10pt;color:{text};}}"
        f"h3{{font-size:11pt;color:{heading};margin:8px 0 5px 0;}}"
        "p,li{line-height:1.35;margin-top:0px;}ul{margin-top:0px;}"
    )
    return f"<html><head><style>{style}</style></head><body>{''.join(sections)}</body></html>"
