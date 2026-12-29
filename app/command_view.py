"""Presentation rules shared by the table and tile layouts."""
import re
from PySide6.QtCore import QEvent, QObject
from .repair_safety import DISABLED

TOOLS = {
    'control admintools':'windows_tools_folder', 'control':'control_panel_home',
    'msinfo32.exe':'system_information', 'control appwiz.cpl':'programs_features',
    'systempropertiesadvanced.exe':'system_properties_advanced', 'eventvwr.msc':'eventviewer',
    'perfmon /rel':'reliability_monitor', 'diskmgmt.msc':'disk_management',
    'devmgmt.msc':'device_manager', 'services.msc':'services_console',
    'taskschd.msc':'task_scheduler', 'systempropertiesprotection.exe':'system_protection',
}


def available_count(commands):
    return sum(s.id != DISABLED for s in commands)


def searchable(spec, title, kind):
    terms = [title, kind]
    # Restrict aliases to the actual command, never index arbitrary scripts or paths.
    if len(spec.commands) == 1:
        cmd = spec.commands[0].lower()
        if re.match(r'^(sfc|dism|ipconfig|netsh|chkdsk|powercfg|winget|wsreset|pnputil|bcdboot|systeminfo|driverquery)\b', cmd):
            terms.append(cmd)
    return ' '.join(terms).casefold()


class TableWidth(QObject):
    def eventFilter(self, tree, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            width = tree.width()
            tree.setColumnHidden(1, width < 610)
            tree.setColumnHidden(3, width < 540)
            tree.setColumnWidth(2, 88 if width < 540 else 118)
        return False
