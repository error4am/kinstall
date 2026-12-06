"""Persistent JSON registry for tracking installed apps and clean uninstallation."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


def get_kinstall_home() -> Path:
    """Return the base directory for kinstall state and user-installed apps."""
    override = os.environ.get("KINSTALL_HOME")
    if override:
        return Path(override).expanduser().resolve()
    xdg_data = os.environ.get("XDG_DATA_HOME")
    if xdg_data:
        return Path(xdg_data).expanduser().resolve() / "kinstall"
    return Path.home() / ".local" / "share" / "kinstall"


def get_user_bin_dir() -> Path:
    override = os.environ.get("KINSTALL_BIN_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".local" / "bin"


def get_user_applications_dir() -> Path:
    override = os.environ.get("KINSTALL_APPS_MENU_DIR")
    if override:
        return Path(override).expanduser().resolve()
    xdg_data = os.environ.get("XDG_DATA_HOME")
    if xdg_data:
        return Path(xdg_data).expanduser().resolve() / "applications"
    return Path.home() / ".local" / "share" / "applications"


@dataclass
class InstalledRecord:
    """Single installed application record."""

    app_id: str
    name: str
    format_type: str
    subtype: str
    source_file: str
    installed_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    )
    system_wide: bool = False
    install_dir: Optional[str] = None
    symlinks: list[str] = field(default_factory=list)
    desktop_files: list[str] = field(default_factory=list)
    deb_package: Optional[str] = None
    flatpak_ref: Optional[str] = None
    pipx_package: Optional[str] = None
    notes: str = ""


class InstallRegistry:
    """Read/write registry stored at <KINSTALL_HOME>/registry.json."""

    def __init__(self, home_dir: Optional[Path] = None) -> None:
        self.home_dir = home_dir or get_kinstall_home()
        self.apps_dir = self.home_dir / "apps"
        self.registry_path = self.home_dir / "registry.json"

    def _ensure_dirs(self) -> None:
        self.home_dir.mkdir(parents=True, exist_ok=True)
        self.apps_dir.mkdir(parents=True, exist_ok=True)

    def _load_raw(self) -> dict[str, dict]:
        if not self.registry_path.exists():
            return {}
        try:
            data = json.loads(self.registry_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
        return {}

    def _save_raw(self, data: dict[str, dict]) -> None:
        self._ensure_dirs()
        tmp_path = self.registry_path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
        tmp_path.replace(self.registry_path)

    def list_all(self) -> list[InstalledRecord]:
        raw = self._load_raw()
        records = [InstalledRecord(**item) for item in raw.values()]
        records.sort(key=lambda r: r.installed_at, reverse=True)
        return records

    def get(self, app_id: str) -> Optional[InstalledRecord]:
        raw = self._load_raw()
        item = raw.get(app_id)
        if item:
            return InstalledRecord(**item)
        # Case-insensitive fallback or match by display name / deb package
        lower = app_id.lower()
        for rec in self.list_all():
            if (
                rec.app_id.lower() == lower
                or rec.name.lower() == lower
                or (rec.deb_package and rec.deb_package.lower() == lower)
            ):
                return rec
        return None

    def upsert(self, record: InstalledRecord) -> None:
        raw = self._load_raw()
        raw[record.app_id] = asdict(record)
        self._save_raw(raw)

    def remove(self, app_id: str) -> bool:
        raw = self._load_raw()
        if app_id in raw:
            del raw[app_id]
            self._save_raw(raw)
            return True
        return False
