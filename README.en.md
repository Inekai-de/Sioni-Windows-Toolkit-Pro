# Sioni Windows Toolkit Pro 3.1.1

[Deutsch](README.md) · **English**

**[Download installer (EXE)](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3.1.1/Sioni_Windows_Toolkit_Pro_3.1.1_Setup_Windows_x64.exe)** · **[Portable ZIP](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3.1.1/Sioni_Windows_Toolkit_Pro_3.1.1_Portable_Windows_x64.zip)** · [Source package](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3.1.1/Sioni_Windows_Toolkit_Pro_3.1.1_Quellcode.zip) · [SHA-256](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3.1.1/SHA256SUMS.txt)

**3.1.1 starts with diagnostics.** Approve changes only for a specific problem. Create a full system image before critical changes. [Safety checks and command list](docs/SAFETY-3.1.1.md)

[![Version 3.1.1](https://img.shields.io/badge/Version-3.1.1-1469b8)](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/tag/v3.1.1) ![Windows x64](https://img.shields.io/badge/Windows-x64-155399) ![Languages](https://img.shields.io/badge/Languages-6-087966) ![Portable ZIP](https://img.shields.io/badge/Portable-ZIP-087966) [![MIT](https://img.shields.io/badge/License-MIT-6450ad)](LICENSE) [![Downloads](https://img.shields.io/github/downloads/Inekai-de/Sioni-Windows-Toolkit-Pro/total?color=1469b8)](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases) [![Windows build](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/actions/workflows/windows.yml/badge.svg)](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/actions/workflows/windows.yml)

Diagnose and repair Windows 10 and 11 using 102 commands and built-in tools. Before you run a command, the app explains what it does, the risks and whether it requires administrator privileges.

**6 interface languages**  
Deutsch · English · Español · Français · Italiano · Português

## Choose a download

- **Installer** for normal use. When upgrading from 2.5 or a beta, close the older app and run the installer manually once.
- **Portable ZIP** for a fresh portable copy. Extract the entire folder and keep `portable.flag` beside the executable. Settings and logs go into `Data`.
- **[Onedir ZIP](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3.1.1/Sioni_Windows_Toolkit_Pro_3.1.1_Onedir_Windows_x64.zip)** for the application and its separate libraries without setup.
- **[Portable update EXE](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/download/v3.1.1/Sioni_Windows_Toolkit_Pro_3.1.1_Portable_Windows_x64.exe)** for the built-in portable updater. Use the ZIP for your first installation.

## Get started

1. Confirm where the app should store data. Open a category or press **Ctrl+F** to search.
2. Try the verification-only SFC command (*SFC nur prüfen*). Read the command and its description, then select **Run**. Back up your system before making changes and elevate only when required.
3. Review the log and suggested next steps. Remove personal information before sharing a log.
4. Use **View** to switch between tiles and the classic command list. Click the version status to check for updates.

![Category tiles](docs/tiles.png)

![Classic command list and detailed instructions](docs/classic.png)

The screenshots show the German interface in an isolated Qt test environment. The operating system label reflects the test machine.

## Updates and privacy

App updates come exclusively from GitHub Releases. The toolkit checks signed TUF metadata, package type, version, size and SHA-256 digest before installation. You can disable automatic checks. GitHub receives the IP address and requested filenames. The app does not send diagnostic logs during the check.

## Development

Use Python 3.12 with the dependencies in `requirements.txt` and pytest. In a clean Windows checkout, point `ISCC` at Inno Setup 7’s ISCC.exe and run `python tools/build.py`. The Windows integration test checks two running instances and an independent installation in a separate folder. Private signing keys are kept outside the app.

Sioni is an independent project. The original code uses the [MIT license](LICENSE). Third-party libraries and trademarks remain subject to their own terms.

[Report an issue](https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/issues)

## More from Sioni

[Sioni](https://sioni.de/) · [Forum](https://forum.sioni.de/) · [Sioni Mail Studio](https://github.com/Inekai-de/Sioni-Mail-Studio) · [Sioni Song Studio](https://github.com/Inekai-de/Sioni-Song-Studio)
