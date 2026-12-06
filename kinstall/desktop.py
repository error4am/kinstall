"""Executable discovery, PATH symlink creation, and .desktop launcher generation."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import stat
import subprocess
from pathlib import Path
from typing import Callable, Optional

LogFn = Callable[[str], None]

IGNORE_BIN_NAMES = {
    "chrome-sandbox",
    "chrome_crashpad_handler",
    "crashpad_handler",
    "nacl_helper",
    "nacl_helper_bootstrap",
    "xdg-open",
    "xdg-settings",
    "uninstall",
    "uninstall.sh",
    "update",
    "updater",
    "minidump_stackwalk",
    "glxtest",
    "vaapitest",
}

IGNORE_EXTENSIONS = {
    ".so",
    ".a",
    ".o",
    ".la",
    ".pc",
    ".h",
    ".hpp",
    ".c",
    ".cpp",
    ".md",
    ".txt",
    ".json",
    ".xml",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
    ".cfg",
    ".conf",
    ".png",
    ".jpg",
    ".jpeg",
    ".svg",
    ".ico",
    ".xpm",
    ".gif",
    ".webp",
    ".ttf",
    ".otf",
    ".woff",
    ".woff2",
    ".css",
    ".html",
    ".js",
    ".mjs",
    ".cjs",
    ".map",
    ".pak",
    ".dat",
    ".asar",
    ".jar",
    ".class",
    ".pyc",
    ".pyo",
    ".whl",
    ".zip",
    ".tar",
    ".gz",
    ".xz",
    ".bz2",
    ".deb",
    ".rpm",
    ".dll",
    ".exe",
    ".desktop",
    ".service",
    ".license",
    ".1",
    ".2",
    ".3",
    ".5",
    ".8",
}

GUI_HINTS = (
    "libgtk",
    "libqt",
    "libx11",
    "libwayland",
    "electron",
    "libcef",
    "libxul",
    "libsdl",
    "libglfw",
    "libgdk",
    "resources.pak",
    "app.asar",
)


def _is_shared_lib_name(name: str) -> bool:
    lower = name.lower()
    return ".so." in lower or lower.endswith(".so")


def _looks_executable_file(path: Path) -> bool:
    if not path.is_file() or path.is_symlink():
        return False
    name = path.name
    lower = name.lower()
    if lower in IGNORE_BIN_NAMES or _is_shared_lib_name(name):
        return False
    if path.suffix.lower() in IGNORE_EXTENSIONS:
        return False

    try:
        st = path.stat()
        if st.st_size < 16:
            return False
        is_exec_bit = bool(st.st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH))
        with path.open("rb") as fh:
            magic = fh.read(32)
    except OSError:
        return False

    is_elf = magic.startswith(b"\x7fELF")
    is_shebang = magic.startswith(b"#!")

    if is_elf:
        return True
    if is_shebang and is_exec_bit:
        return True
    # Also accept shell wrapper scripts in bin/ even if zip stripped +x
    if is_shebang and path.parent.name in ("bin", "sbin"):
        return True
    return False


def ensure_executable(path: Path) -> None:
    """Add user/group/other execute bits matching read bits."""
    try:
        mode = path.stat().st_mode
        new_mode = mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
        path.chmod(new_mode)
    except OSError:
        pass


def find_candidate_executables(app_dir: Path, app_name: str) -> list[Path]:
    """Discover main executable binaries/scripts in an installed app directory."""
    candidates: list[tuple[int, Path]] = []
    target_slug = re.sub(r"[^a-z0-9]+", "", app_name.lower())

    for root, dirs, files in os.walk(app_dir):
        rel = Path(root).relative_to(app_dir)
        depth = len(rel.parts)
        # Don't descend deeply into node_modules, lib, share/doc, locale, etc.
        dirs[:] = [
            d
            for d in dirs
            if d.lower()
            not in {
                "lib",
                "lib64",
                "locales",
                "locale",
                "doc",
                "docs",
                "man",
                "include",
                "node_modules",
                "__pycache__",
                ".git",
                "icons",
                "pixmaps",
                "themes",
            }
        ]
        if depth > 3:
            dirs[:] = []
            continue

        for fname in files:
            fpath = Path(root) / fname
            if not _looks_executable_file(fpath):
                continue

            stem_slug = re.sub(r"[^a-z0-9]+", "", fpath.stem.lower())
            score = 0
            if stem_slug == target_slug:
                score += 100
            elif target_slug and (target_slug in stem_slug or stem_slug in target_slug):
                score += 50

            rel_parts = [p.lower() for p in rel.parts]
            if rel_parts in ([], ["bin"], ["usr", "bin"], ["usr", "local", "bin"]):
                score += 40
            elif depth == 1:
                score += 20
            else:
                score -= depth * 5

            # Slightly prefer binaries without .sh suffix when both exist
            if fpath.suffix.lower() == ".sh":
                score -= 5

            candidates.append((score, fpath))

    candidates.sort(key=lambda item: (-item[0], len(str(item[1])), str(item[1])))
    return [p for _, p in candidates]


def find_existing_desktop_files(app_dir: Path) -> list[Path]:
    """Locate any .desktop files shipped inside an extracted directory."""
    found: list[Path] = []
    for root, dirs, files in os.walk(app_dir):
        depth = len(Path(root).relative_to(app_dir).parts)
        if depth > 4:
            dirs[:] = []
            continue
        for fname in files:
            if fname.lower().endswith(".desktop"):
                found.append(Path(root) / fname)
    return found


def find_best_icon(app_dir: Path, app_name: str) -> Optional[Path]:
    """Find the best application icon (.svg or largest .png) in app_dir."""
    icons: list[tuple[int, int, Path]] = []
    target_slug = re.sub(r"[^a-z0-9]+", "", app_name.lower())

    for root, dirs, files in os.walk(app_dir):
        depth = len(Path(root).relative_to(app_dir).parts)
        if depth > 6:
            dirs[:] = []
            continue
        for fname in files:
            ext = Path(fname).suffix.lower()
            if ext not in {".svg", ".png", ".xpm", ".ico"}:
                continue
            fpath = Path(root) / fname
            try:
                size = fpath.stat().st_size
            except OSError:
                continue
            if size < 100:
                continue

            lower_path = str(fpath).lower()
            stem_slug = re.sub(r"[^a-z0-9]+", "", fpath.stem.lower())
            score = 0
            if ext == ".svg":
                score += 40
            elif ext == ".png":
                score += 30
            if stem_slug == target_slug:
                score += 60
            elif target_slug and target_slug in stem_slug:
                score += 30
            if "icon" in lower_path or "logo" in lower_path or "pixmap" in lower_path:
                score += 20
            if any(sz in lower_path for sz in ("512", "256", "128")):
                score += 25
            if any(bad in lower_path for bad in ("16x16", "24x24", "cursor", "spinner", "tray")):
                score -= 20

            icons.append((score, size, fpath))

    if not icons:
        return None
    icons.sort(key=lambda item: (-item[0], -item[1]))
    return icons[0][2]


def looks_like_gui_app(app_dir: Path, existing_desktop_files: list[Path], icon_path: Optional[Path]) -> bool:
    """Heuristic check for whether an extracted app is a GUI application."""
    if existing_desktop_files:
        return True
    if icon_path is not None:
        return True
    for root, dirs, files in os.walk(app_dir):
        depth = len(Path(root).relative_to(app_dir).parts)
        if depth > 3:
            dirs[:] = []
            continue
        for fname in files:
            lower = fname.lower()
            if any(hint in lower for hint in GUI_HINTS):
                return True
    return False


def create_bin_symlinks(
    executables: list[Path],
    app_id: str,
    bin_dir: Path,
    log: LogFn,
    max_links: int = 5,
) -> list[str]:
    """Create symlinks in bin_dir for discovered executables."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    created: list[str] = []

    if not executables:
        return created

    # Pick which executables to symlink:
    # - Always link the top primary executable
    # - If there are other executables specifically in bin/ or usr/bin/, link up to max_links
    selected: list[Path] = [executables[0]]
    for exe in executables[1:]:
        if len(selected) >= max_links:
            break
        if exe.parent.name in ("bin", "sbin"):
            selected.append(exe)

    for idx, exe in enumerate(selected):
        ensure_executable(exe)
        link_name = exe.name
        # If the main executable has a generic name like 'run.sh' or 'start.sh' or 'app', use app_id
        if idx == 0 and exe.stem.lower() in {"run", "start", "launch", "app", "main"}:
            link_name = app_id
        elif idx == 0 and exe.suffix.lower() in {".appimage", ".sh"}:
            link_name = app_id

        link_path = bin_dir / link_name
        if link_path.exists() or link_path.is_symlink():
            if link_path.is_symlink():
                link_path.unlink()
            else:
                # Don't overwrite an unrelated real file
                alt_name = f"{app_id}-{link_name}" if link_name != app_id else f"{app_id}-app"
                link_path = bin_dir / alt_name
                if link_path.is_symlink():
                    link_path.unlink()
                elif link_path.exists():
                    log(f"Skipping symlink {link_path}: regular file already exists.")
                    continue

        link_path.symlink_to(exe)
        created.append(str(link_path))
        log(f"Linked CLI command: {link_path} -> {exe}")

    return created


def _patch_desktop_content(
    content: str,
    display_name: str,
    exec_path: Path,
    icon_path: Optional[Path],
) -> str:
    """Patch Exec= and Icon= lines inside an existing .desktop file."""
    quoted_exec = shlex.quote(str(exec_path))
    lines = content.splitlines()
    out_lines: list[str] = []
    has_exec = False
    has_icon = False
    in_desktop_entry = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("["):
            in_desktop_entry = stripped == "[Desktop Entry]"
            out_lines.append(line)
            continue

        if in_desktop_entry and stripped.startswith("Exec="):
            # Preserve field codes like %U or %F if present
            orig_val = stripped.split("=", 1)[1].strip()
            field_codes = [tok for tok in orig_val.split()[1:] if tok.startswith("%")]
            suffix = (" " + " ".join(field_codes)) if field_codes else " %U"
            out_lines.append(f"Exec={quoted_exec}{suffix}")
            has_exec = True
        elif in_desktop_entry and stripped.startswith("Icon=") and icon_path is not None:
            out_lines.append(f"Icon={icon_path}")
            has_icon = True
        elif in_desktop_entry and stripped.startswith("TryExec="):
            out_lines.append(f"TryExec={exec_path}")
        else:
            out_lines.append(line)

    if not has_exec:
        out_lines.append(f"Exec={quoted_exec} %U")
    if not has_icon and icon_path is not None:
        out_lines.append(f"Icon={icon_path}")
    return "\n".join(out_lines).rstrip() + "\n"


def create_desktop_entry(
    app_id: str,
    display_name: str,
    exec_path: Path,
    icon_path: Optional[Path],
    applications_dir: Path,
    existing_desktop_files: list[Path],
    terminal: bool,
    log: LogFn,
) -> list[str]:
    """Create or adapt a .desktop launcher in applications_dir."""
    applications_dir.mkdir(parents=True, exist_ok=True)
    desktop_path = applications_dir / f"kinstall-{app_id}.desktop"

    if existing_desktop_files:
        try:
            raw = existing_desktop_files[0].read_text(encoding="utf-8", errors="replace")
            content = _patch_desktop_content(raw, display_name, exec_path, icon_path)
        except OSError:
            content = ""
    else:
        content = ""

    if not content or "[Desktop Entry]" not in content:
        quoted_exec = shlex.quote(str(exec_path))
        icon_line = f"Icon={icon_path}\n" if icon_path else "Icon=application-x-executable\n"
        term_str = "true" if terminal else "false"
        pretty_name = display_name.replace("-", " ").replace("_", " ").title()
        content = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Version=1.0\n"
            f"Name={pretty_name}\n"
            f"Comment=Installed with Kali Universal Installer (kinstall)\n"
            f"Exec={quoted_exec} %U\n"
            f"{icon_line}"
            f"Terminal={term_str}\n"
            "Categories=Utility;Application;\n"
            f"StartupWMClass={app_id}\n"
        )

    desktop_path.write_text(content, encoding="utf-8")
    try:
        desktop_path.chmod(0o755)
    except OSError:
        pass
    refresh_desktop_database(applications_dir)
    log(f"Created desktop launcher: {desktop_path}")
    return [str(desktop_path)]


def refresh_desktop_database(applications_dir: Path) -> None:
    """Run update-desktop-database quietly if installed."""
    if shutil.which("update-desktop-database") and applications_dir.exists():
        try:
            subprocess.run(
                ["update-desktop-database", str(applications_dir)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
                check=False,
            )
        except Exception:
            pass
