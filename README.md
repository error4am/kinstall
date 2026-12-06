<div align="center">

# kinstall

**Universal minimal-dark CLI & GUI package installer for Kali Linux (and Debian-based distros).**

Drop or pass almost any downloaded Linux app — `.deb`, `.tar.gz`, `.trz`, `.zip`, `.7z`, `.AppImage`, `.rpm`, `.flatpak`, `.whl`, `.sh`/`.run`, or standalone ELF binaries — and `kinstall` detects it, installs it cleanly, links CLI commands to `PATH`, creates desktop menu launchers, and tracks everything for one-click or one-command removal.

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-38bdf8.svg?style=flat)](https://www.python.org/)
[![GUI: PyQt6](https://img.shields.io/badge/GUI-PyQt6-8ed5ff.svg?style=flat)](https://riverbankcomputing.com/software/pyqt/)
[![Platform: Kali / Debian](https://img.shields.io/badge/platform-Kali%20%7C%20Debian-1b1b1f.svg?style=flat)](https://www.kali.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-34d399.svg?style=flat)](LICENSE)

</div>

---

## Preview

### Install Workspace
![kinstall Install View](assets/screenshot-install.png)

### Installed Apps Manager
![kinstall Installed Apps View](assets/screenshot-installed.png)

---

## Features

- **Format Auto-Detection (Extension + Magic Bytes):** Identifies `.deb`, `.AppImage`, `.rpm`, compressed tarballs (including `.trz`), `.zip`, `.7z`, `.flatpak`, `.whl`, installer scripts, and standalone ELF binaries—even if extensions are missing or non-standard.
- **Dependency-Resolving `.deb` Installs:** Uses `apt install -y` rather than raw `dpkg -i` so missing dependencies are resolved automatically, with `sudo` (CLI) or `pkexec` (GUI).
- **Zero-Root User Installs:** Archives, AppImages, and standalone binaries install cleanly under `~/.local/share/kinstall/apps/` with symlinks in `~/.local/bin/` and launchers in `~/.local/share/applications/`—no `sudo` required unless you pass `--system`.
- **Smart Executable & Icon Discovery:** Unwraps single top-level archive folders, skips shared libraries/helper binaries, links primary CLI tools to `PATH`, extracts AppImage icons/metadata, and creates `.desktop` shortcuts automatically for GUI apps.
- **Tracked Clean Uninstall:** Every install is recorded in `~/.local/share/kinstall/registry.json`. Running `kinstall uninstall <app>` (or clicking **Uninstall** in the GUI) cleanly removes app directories, symlinks, `.desktop` files, and `apt`/`flatpak`/`pipx` packages.
- **Security-First Handling:** Blocks Zip Slip, tar path traversal, and escaping symlinks before extraction; refuses to execute `.sh`/`.run`/`install.sh` scripts without explicit confirmation.
- **Obsidian Minimal Dark GUI:** Built in PyQt6 with drag-and-drop, pill switches, live timestamped console drawer, and an Installed Apps manager.

---

## Supported Formats

| Format | Extensions / Detection | Installation & Removal Behavior |
|---|---|---|
| **Debian Package** | `.deb` (or `debian-binary` ar magic) | Installs via `apt install -y`; removes via `apt remove -y` |
| **Compressed Archives** | `.tar.gz`, `.tgz`, `.tar.xz`, `.txz`, `.tar.bz2`, `.tbz2`, `.tar.zst`, `.trz`, `.tar`, `.zip`, `.7z` | Safely extracts, installs wrapped `.deb` if present, links executables to `PATH`, creates `.desktop` entry for GUI apps |
| **AppImage** | `.AppImage` (or `AI\x01` / `AI\x02` ELF magic) | Copies to managed store, sets `+x`, extracts icon/`.desktop` metadata, links CLI + desktop menu |
| **Standalone Binary** | ELF executable | Copies to managed store, sets `+x`, symlinks to `~/.local/bin` |
| **RPM Package** | `.rpm` | Converts to `.deb` via `alien` and installs with `apt` |
| **Flatpak** | `.flatpak`, `.flatpakref` | Installs and removes via `flatpak` |
| **Python Wheel** | `.whl` | Installs cleanly in an isolated environment via `pipx` |
| **Installer Script** | `.sh`, `.run`, `.bin` | Prompts for explicit confirmation before executing |

---

## Quick Start

### Requirements

Most tools are preinstalled on Kali Linux:
- Python 3.10+
- `python3-pyqt6` (for the desktop GUI — `sudo apt install python3-pyqt6`)
- Optional format helpers: `p7zip-full` (`.7z`), `alien` (`.rpm`), `flatpak` (`.flatpak`), `pipx` (`.whl`)

### Install `kinstall`

```bash
git clone https://github.com/error4am/kinstall.git
cd kinstall
./install-kinstall.sh
```

This symlinks `kinstall` and `kinstall-gui` into `~/.local/bin` and registers **Kali Universal Installer** in your desktop application menu (including file manager **Open With** support).

If `~/.local/bin` isn't in your `PATH` yet (Kali uses `zsh` by default):

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc && source ~/.zshrc
```

---

## Usage

### CLI

```bash
# Shorthand: install any supported file directly
kinstall ~/Downloads/package.deb
kinstall ~/Downloads/tool-2.1-linux-amd64.tar.gz
kinstall ~/Downloads/Obsidian-1.7.4.AppImage
kinstall ~/Downloads/archive.trz

# Inspect metadata and archive contents before installing
kinstall inspect ~/Downloads/tool.tar.xz

# Customize app name, skip desktop/PATH links, or dry-run
kinstall install ~/Downloads/tool.zip --name mytool --no-desktop
kinstall install ~/Downloads/app.tar.gz --dry-run

# List all tracked applications
kinstall list

# Cleanly uninstall an application
kinstall uninstall mytool

# Launch the drag-and-drop desktop GUI (optionally preloading a file)
kinstall gui
kinstall-gui ~/Downloads/Obsidian-1.7.4.AppImage
```

### GUI

Launch **Kali Universal Installer** from your Applications menu or run `kinstall-gui`:
1. Drag & drop any downloaded package into the window (or click **Browse files**).
2. Review the detected format, edit the app name if desired, and toggle **Desktop shortcut** / **Link to PATH**.
3. Click **Inspect** to preview contents or **Install** to install with live console output.
4. Switch to **Installed** in the top segmented bar to search, open install folders, or cleanly **Uninstall** tracked apps.

---

## Project Structure

```text
kinstall/
├── kinstall/
│   ├── detector.py      # Extension + magic-byte package/format detection
│   ├── installers.py    # Safe extraction, install & clean uninstall engine
│   ├── desktop.py       # Executable/icon discovery, PATH links & .desktop entries
│   ├── registry.py      # JSON install tracker (~/.local/share/kinstall/registry.json)
│   ├── cli.py           # Terminal interface (install, inspect, list, uninstall, gui)
│   └── gui.py           # Obsidian Precision minimal-dark PyQt6 GUI
├── bin/
│   ├── kinstall         # CLI launcher
│   └── kinstall-gui     # GUI launcher
├── tests/
│   └── test_kinstall.py # Pytest suite (formats, security checks, CLI, headless GUI)
├── assets/              # README screenshots
├── install-kinstall.sh  # One-command user setup script
└── pyproject.toml
```

---

## Storage Paths

| Purpose | Default User Location | Override Env Var |
|---|---|---|
| Managed apps & `registry.json` | `~/.local/share/kinstall/` | `KINSTALL_HOME` |
| CLI symlinks | `~/.local/bin/` | `KINSTALL_BIN_DIR` |
| Desktop launchers | `~/.local/share/applications/` | `KINSTALL_APPS_MENU_DIR` |

---

## Development & Testing

```bash
PYTHONPATH=. pytest -v
```

---

## License

Released under the [MIT License](LICENSE).
