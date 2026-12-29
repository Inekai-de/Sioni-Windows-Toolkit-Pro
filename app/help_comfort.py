"""Localized, task-based instructions shared by the reader and full manual."""
from __future__ import annotations

import html

from .command_catalog import COMMANDS
from .runtime_paths import asset_dir

# topic: icon, step count, detail count, troubleshooting count
COMFORT_TOPICS = {
    "tools244": ("ico_settings.svg", 4, 4, 2),
    "favorites": ("ico_status_ready.svg", 4, 4, 2),
    "recent": ("ico_status_history.svg", 3, 4, 2),
    "layout": ("ico_settings.svg", 4, 4, 2),
    "reports": ("ico_report.svg", 4, 4, 2),
    "history_filters": ("ico_status_history.svg", 5, 4, 2),
    "app_updates": ("ico_refresh.svg", 6, 4, 3),
}

UI_KEYS = {
    "report_library": "reports244.title", "settings_backup": "backup244.title",
    "favorite_manager": "favorites244.title", "copy_identity": "identity244.copy",
    "description": "panel.description",
    "pin": "comfort.pin", "unpin": "comfort.unpin", "favorites": "comfort.favorites",
    "recent": "comfort.recent", "reset": "comfort.reset_layout", "view": "menu.view",
    "tools": "menu.tools", "help": "menu.help", "file": "menu.file",
    "history": "action.session_history", "history_export": "history.export",
    "show_command": "comfort.show_command", "all_dates": "comfort.all_dates",
    "all_results": "comfort.all_results", "today": "comfort.today",
    "seven_days": "comfort.seven_days", "thirty_days": "comfort.thirty_days",
    "success": "comfort.success", "warning": "comfort.warning", "error": "comfort.error",
    "clear_history": "history.clear", "settings": "action.settings",
    "run": "action.run", "details": "action.details", "all_commands": "category.all_commands",
    "search_all": "comfort.search_all", "clear_search": "comfort.clear_search",
    "open_report": "comfort.open_report", "open_folder": "comfort.open_folder",
    "copy_path": "comfort.copy_path", "next_step": "comfort.next_step",
    "expand_output": "action.output_expand", "repair_report": "action.repair_report",
    "update_menu": "app_update.menu", "check": "app_update.check",
    "download": "app_update.download", "install": "app_update.install",
    "automatic": "app_update.automatic", "skip": "app_update.skip",
    "technical": "app_update.details", "retry": "app_update.retry",
}


def labels(translator):
    values = {name: translator.text(key, key).replace("&&", "&") for name, key in UI_KEYS.items()}
    values["command_count"] = str(len(COMMANDS))
    return values


def text(translator, key, *, rich=False):
    value = translator.text("guide242." + key, "guide242." + key)
    values = labels(translator)
    if rich:
        return html.escape(value).format_map({name: "<b>" + html.escape(v) + "</b>" for name, v in values.items()})
    return value.format_map(values)


def icon_uri(filename, theme):
    path = asset_dir() / ("white" if theme in {"dark", "dark_gray"} else "") / filename
    return path.resolve().as_uri()


def topic_title(translator, topic):
    return translator.text("guide190.topic." + topic, topic)


def topic_index(translator, theme):
    rows = []
    for topic, (icon, *_) in COMFORT_TOPICS.items():
        rows.append(
            f'<li><img src="{html.escape(icon_uri(icon, theme))}" width="18" height="18"> '
            f'<a href="sioni-help:topic/{topic}">{html.escape(topic_title(translator, topic))}</a></li>'
        )
    return '<h2>' + html.escape(text(translator, "index")) + '</h2><ul>' + ''.join(rows) + '</ul>'


def flow_labels(translator, topic):
    return [text(translator, topic + ".flow." + str(i)) for i in range(1, 5)]


def topic_body(translator, theme, topic, *, diagram_uri=None):
    _, steps, details, troubles = COMFORT_TOPICS[topic]
    esc = html.escape
    tr = lambda key: text(translator, key, rich=True)
    out = [f'<p class="lead">{tr(topic + ".intro")}</p>']
    if diagram_uri:
        out.append(f'<p><img src="{esc(diagram_uri)}" width="480" height="138" '
                   f'alt="{esc(text(translator, "diagram"))}"></p>')
    else:
        # The complete manual also works without reader-owned image resources.
        out.append('<table cellpadding="6"><tr>' + ''.join(
            f'<td width="25%"><b>{i + 1}</b><br>{esc(label)}</td>'
            for i, label in enumerate(flow_labels(translator, topic))) + '</tr></table>')
    out.append('<p class="lead">' + esc(text(translator, "diagram")) + '</p>')
    out.append('<h2>' + esc(text(translator, "steps")) + '</h2><ol>')
    out.extend('<li><p>' + tr(f'{topic}.step.{i}') + '</p></li>' for i in range(1, steps + 1))
    out.append('</ol><div class="ok"><b>' + esc(text(translator, "checkpoint")) + '</b><br>' + tr(topic + '.check') + '</div>')
    out.append('<h2>' + esc(text(translator, "details")) + '</h2><ul>')
    out.extend('<li><p>' + tr(f'{topic}.detail.{i}') + '</p></li>' for i in range(1, details + 1))
    out.append('</ul><h2>' + esc(text(translator, "troubles")) + '</h2><ul>')
    out.extend('<li><p>' + tr(f'{topic}.trouble.{i}') + '</p></li>' for i in range(1, troubles + 1))
    out.append('</ul>')
    return ''.join(out)


def manual_sections(translator, theme):
    out = ['<h2>' + html.escape(text(translator, 'manual_title')) + '</h2>']
    for topic, (icon, *_) in COMFORT_TOPICS.items():
        out.append(f'<h2 id="comfort-{topic}"><img src="{html.escape(icon_uri(icon, theme))}" '
                   f'width="26" height="26"> {html.escape(topic_title(translator, topic))}</h2>')
        out.append(topic_body(translator, theme, topic))
    from .update_issue_help import knowledge_html
    out.append(knowledge_html(translator))
    return ''.join(out)
