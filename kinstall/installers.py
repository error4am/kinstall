"""Core installation, inspection, and uninstallation engine for kinstall."""

from __future__ import annotations

import os
import shutil
import subprocess
import tarfile
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from .desktop import (
    create_bin_symlinks,
    create_desktop_entry,
    ensure_executable,
    find_best_icon,
    find_candidate_executables,
    find_existing_desktop_files,
    looks_like_gui_app,
    refresh_desktop_database,
)
from .detector import PackageInfo, detect_package, format_size, slugify_app_name
from .registry import (
    InstallRegistry,
    InstalledRecord,
    get_user_applications_dir,
    get_user_bin_dir,
)

LogFn = Callable[[str], None]
ConfirmFn = Callable[[str], bool]


class InstallError(RuntimeError):
    """Raised when an installation or uninstallation fails."""


@dataclass
class InstallOptions:
    name: Optional[str] = None
    system_wide: bool = False
    create_desktop: bool = True
    create_bin_links: bool = True
    allow_scripts: bool = False
    dry_run: bool = False
    use_pkexec: bool = False


@dataclass
class InspectResult:
    package: PackageInfo
    details: list[str] = field(default_factory=list)


def _default_log(msg: str) -> None:
    print(msg, flush=True)


def _build_privileged_cmd(cmd: list[str], use_pkexec: bool = False) -> list[str]:
    """Wrap command with sudo or pkexec if not already root."""
    if os.geteuid() == 0:
        return cmd
    if use_pkexec and shutil.which("pkexec"):
        return ["pkexec", *cmd]
    if shutil.which("sudo"):
        return ["sudo", *cmd]
    if shutil.which("pkexec"):
        return ["pkexec", *cmd]
    raise InstallError("Root privileges are required, but neither sudo nor pkexec is installed.")


def _run_streaming(
    cmd: list[str],
    log: LogFn,
    cwd: Optional[Path] = None,
    env: Optional[dict[str, str]] = None,
) -> int:
    """Run a subprocess and stream combined stdout/stderr line-by-line to log()."""
    log(f"$ {' '.join(cmd)}")
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        log(line.rstrip("\r\n"))
    return proc.wait()


def _safe_extract_tar(archive_path: Path, dest_dir: Path) -> None:
    """Safely extract tar/tar.gz/tar.xz/tar.bz2/tar.zst guarding against path traversal."""
    dest_resolved = dest_dir.resolve()

    if archive_path.name.lower().endswith((".zst", ".tzst")) or _is_zstd(archive_path):
        if not shutil.which("tar"):
            raise InstallError("`tar` is required to extract .tar.zst archives.")
        # First inspect entries for traversal
        listing = subprocess.check_output(
            ["tar", "--zstd", "-tf", str(archive_path)],
            text=True,
            stderr=subprocess.STDOUT,
        )
        for member_name in listing.splitlines():
            _validate_member_path(member_name, dest_resolved)
        res = subprocess.run(
            ["tar", "--zstd", "-xf", str(archive_path), "-C", str(dest_dir)],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise InstallError(f"Failed to extract zstd tar archive: {res.stderr.strip()}")
        return

    with tarfile.open(archive_path, "r:*") as tf:
        members = tf.getmembers()
        for member in members:
            _validate_member_path(member.name, dest_resolved)
            if member.issym() or member.islnk():
                link_target = Path(member.linkname)
                if link_target.is_absolute():
                    raise InstallError(f"Blocked unsafe absolute symlink in archive: {member.name} -> {member.linkname}")
                resolved_link = (dest_resolved / Path(member.name).parent / link_target).resolve()
                if not _is_within(resolved_link, dest_resolved):
                    raise InstallError(f"Blocked symlink escaping destination: {member.name} -> {member.linkname}")
        tf.extractall(path=dest_dir, members=members, filter="data" if hasattr(tarfile, "data_filter") else None)


def _is_zstd(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            return fh.read(4) == b"\x28\xb5\x2f\xfd"
    except OSError:
        return False


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def _validate_member_path(member_name: str, dest_resolved: Path) -> None:
    if not member_name or member_name in (".", "./"):
        return
    p = Path(member_name)
    if p.is_absolute():
        raise InstallError(f"Blocked unsafe absolute path in archive: {member_name}")
    target = (dest_resolved / p).resolve()
    if not _is_within(target, dest_resolved):
        raise InstallError(f"Blocked path traversal in archive: {member_name}")


def _safe_extract_zip(archive_path: Path, dest_dir: Path) -> None:
    """Safely extract .zip guarding against Zip Slip and restoring Unix permissions."""
    dest_resolved = dest_dir.resolve()
    with zipfile.ZipFile(archive_path, "r") as zf:
        for info in zf.infolist():
            _validate_member_path(info.filename, dest_resolved)
        for info in zf.infolist():
            extracted = Path(zf.extract(info, path=dest_dir))
            # Restore Unix execute permissions stored in zip external_attr
            unix_mode = info.external_attr >> 16
            if unix_mode and not info.is_dir():
                try:
                    extracted.chmod(unix_mode & 0o777)
                except OSError:
                    pass


def _safe_extract_7z(archive_path: Path, dest_dir: Path) -> None:
    seven_z = shutil.which("7z") or shutil.which("7za") or shutil.which("7zr")
    if not seven_z:
        raise InstallError("`7z` is required to extract .7z archives. Install with: sudo apt install p7zip-full")
    res = subprocess.run(
        [seven_z, "x", "-y", f"-o{dest_dir}", str(archive_path)],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise InstallError(f"7z extraction failed: {res.stderr.strip() or res.stdout.strip()}")


def _extract_archive(archive_path: Path, subtype: str, dest_dir: Path) -> None:
    if subtype == "zip":
        _safe_extract_zip(archive_path, dest_dir)
    elif subtype == "7z":
        _safe_extract_7z(archive_path, dest_dir)
    else:
        _safe_extract_tar(archive_path, dest_dir)


def _unwrap_single_root(extract_dir: Path) -> Path:
    """If an archive extracts into a single top-level directory, return that directory."""
    entries = [p for p in extract_dir.iterdir() if p.name != "__MACOSX"]
    if len(entries) == 1 and entries[0].is_dir():
        return entries[0]
    return extract_dir


class UniversalInstaller:
    """Main orchestrator for inspecting, installing, and uninstalling Linux packages/apps."""

    def __init__(self, registry: Optional[InstallRegistry] = None) -> None:
        self.registry = registry or InstallRegistry()

    def inspect(self, file_path: str | Path) -> InspectResult:
        """Inspect a package or archive without installing anything."""
        pkg = detect_package(file_path)
        details: list[str] = [
            f"File: {pkg.path.name} ({format_size(pkg.size_bytes)})",
            f"Detected Format: {pkg.format_type} ({pkg.subtype})",
            f"Suggested App ID: {pkg.suggested_name}",
        ]
        for k, v in pkg.metadata.items():
            details.append(f"{k}: {v}")

        if pkg.format_type == "archive":
            entries = self._preview_archive_entries(pkg.path, pkg.subtype)
            if entries:
                details.append(f"Archive Entries: {len(entries)} item(s)")
                sample = entries[:12]
                details.append("Sample Contents:\n  " + "\n  ".join(sample))
                if len(entries) > 12:
                    details.append(f"  ... and {len(entries) - 12} more")
        elif pkg.format_type == "script":
            try:
                head = pkg.path.read_text(encoding="utf-8", errors="replace").splitlines()[:10]
                if head:
                    details.append("Script Header:\n  " + "\n  ".join(head))
            except OSError:
                pass

        for w in pkg.warnings:
            details.append(f"Warning: {w}")

        return InspectResult(package=pkg, details=details)

    def _preview_archive_entries(self, archive_path: Path, subtype: str) -> list[str]:
        try:
            if subtype == "zip":
                with zipfile.ZipFile(archive_path, "r") as zf:
                    return zf.namelist()
            if subtype == "7z":
                seven_z = shutil.which("7z")
                if not seven_z:
                    return []
                out = subprocess.check_output([seven_z, "l", "-slt", str(archive_path)], text=True, stderr=subprocess.DEVNULL)
                return [line.split(" = ", 1)[1] for line in out.splitlines() if line.startswith("Path = ")][1:]
            if subtype in ("tar.zst", "tzst") or _is_zstd(archive_path):
                out = subprocess.check_output(["tar", "--zstd", "-tf", str(archive_path)], text=True, stderr=subprocess.DEVNULL)
                return out.splitlines()
            with tarfile.open(archive_path, "r:*") as tf:
                return tf.getnames()
        except Exception:
            return []

    def install(
        self,
        file_path: str | Path,
        options: Optional[InstallOptions] = None,
        log: LogFn = _default_log,
        confirm: Optional[ConfirmFn] = None,
    ) -> InstalledRecord:
        """Install any supported package, archive, AppImage, binary, or script."""
        opts = options or InstallOptions()
        pkg = detect_package(file_path)
        app_id = slugify_app_name(opts.name) if opts.name else pkg.suggested_name
        display_name = opts.name or pkg.suggested_name

        log(f"Detected [{pkg.format_type}/{pkg.subtype}] -> app id '{app_id}' ({format_size(pkg.size_bytes)})")

        if opts.dry_run:
            log("[DRY RUN] No changes will be made to your system.")
            return InstalledRecord(
                app_id=app_id,
                name=display_name,
                format_type=pkg.format_type,
                subtype=pkg.subtype,
                source_file=str(pkg.path),
                system_wide=opts.system_wide,
                notes="Dry run only",
            )

        if pkg.format_type == "deb":
            record = self._install_deb(pkg, app_id, display_name, opts, log)
        elif pkg.format_type == "archive":
            record = self._install_archive(pkg, app_id, display_name, opts, log, confirm)
        elif pkg.format_type == "appimage":
            record = self._install_appimage(pkg, app_id, display_name, opts, log)
        elif pkg.format_type == "binary":
            record = self._install_binary(pkg, app_id, display_name, opts, log)
        elif pkg.format_type == "rpm":
            record = self._install_rpm(pkg, app_id, display_name, opts, log)
        elif pkg.format_type == "flatpak":
            record = self._install_flatpak(pkg, app_id, display_name, opts, log)
        elif pkg.format_type == "wheel":
            record = self._install_wheel(pkg, app_id, display_name, opts, log)
        elif pkg.format_type == "script":
            record = self._install_script(pkg, app_id, display_name, opts, log, confirm)
        else:
            raise InstallError(
                f"Unsupported file format: {pkg.path.name}. "
                "Supported: .deb, .tar.gz/.tgz/.tar.xz/.tar.bz2/.tar.zst/.trz, .zip, .7z, .AppImage, .rpm, .flatpak, .whl, .sh/.run, ELF binaries."
            )

        self.registry.upsert(record)
        self._check_path_hint(record, log)
        log(f"Successfully installed '{record.name}' (id: {record.app_id}).")
        return record

    def _check_path_hint(self, record: InstalledRecord, log: LogFn) -> None:
        if not record.symlinks:
            return
        bin_dir = str(Path(record.symlinks[0]).parent)
        path_entries = os.environ.get("PATH", "").split(os.pathsep)
        if bin_dir not in path_entries:
            log(f"Note: {bin_dir} is not currently in your PATH. Add `export PATH=\"{bin_dir}:$PATH\"` to ~/.zshrc or ~/.bashrc.")

    def _get_target_dirs(self, app_id: str, system_wide: bool) -> tuple[Path, Path, Path]:
        if system_wide:
            return Path("/opt/kinstall") / app_id, Path("/usr/local/bin"), Path("/usr/local/share/applications")
        return self.registry.apps_dir / app_id, get_user_bin_dir(), get_user_applications_dir()

    def _install_deb(
        self,
        pkg: PackageInfo,
        app_id: str,
        display_name: str,
        opts: InstallOptions,
        log: LogFn,
    ) -> InstalledRecord:
        deb_pkg_name = pkg.metadata.get("Package") or app_id
        log(f"Installing Debian package '{deb_pkg_name}' via apt (resolving dependencies automatically)...")
        env = os.environ.copy()
        env["DEBIAN_FRONTEND"] = "noninteractive"
        cmd = _build_privileged_cmd(["apt", "install", "-y", str(pkg.path)], use_pkexec=opts.use_pkexec)
        rc = _run_streaming(cmd, log, env=env)
        if rc != 0:
            raise InstallError(f"apt install failed with exit code {rc}.")

        return InstalledRecord(
            app_id=app_id,
            name=display_name,
            format_type="deb",
            subtype="deb",
            source_file=str(pkg.path),
            system_wide=True,
            deb_package=deb_pkg_name,
            notes=f"Installed via apt ({pkg.metadata.get('Version', 'unknown version')})",
        )

    def _install_rpm(
        self,
        pkg: PackageInfo,
        app_id: str,
        display_name: str,
        opts: InstallOptions,
        log: LogFn,
    ) -> InstalledRecord:
        if not shutil.which("alien"):
            raise InstallError("Installing .rpm packages requires `alien`. Install it with: sudo apt install alien")
        with tempfile.TemporaryDirectory(prefix="kinstall-rpm-") as tmp:
            tmp_dir = Path(tmp)
            log("Converting .rpm package to .deb using alien...")
            cmd = _build_privileged_cmd(["alien", "--to-deb", "--scripts", str(pkg.path)], use_pkexec=opts.use_pkexec)
            rc = _run_streaming(cmd, log, cwd=tmp_dir)
            if rc != 0:
                raise InstallError(f"alien failed to convert {pkg.path.name} (exit code {rc}).")
            debs = list(tmp_dir.glob("*.deb"))
            if not debs:
                raise InstallError("alien finished without producing a .deb file.")
            deb_info = detect_package(debs[0])
            rec = self._install_deb(deb_info, app_id, display_name, opts, log)
            rec.format_type = "rpm"
            rec.subtype = "rpm->deb"
            rec.source_file = str(pkg.path)
            return rec

    def _install_flatpak(
        self,
        pkg: PackageInfo,
        app_id: str,
        display_name: str,
        opts: InstallOptions,
        log: LogFn,
    ) -> InstalledRecord:
        if not shutil.which("flatpak"):
            raise InstallError("`flatpak` is not installed. Install it with: sudo apt install flatpak")
        scope = "--system" if opts.system_wide else "--user"
        cmd = ["flatpak", "install", "-y", scope, str(pkg.path)]
        if opts.system_wide:
            cmd = _build_privileged_cmd(cmd, use_pkexec=opts.use_pkexec)
        rc = _run_streaming(cmd, log)
        if rc != 0:
            raise InstallError(f"flatpak install failed with exit code {rc}.")
        return InstalledRecord(
            app_id=app_id,
            name=display_name,
            format_type="flatpak",
            subtype=pkg.subtype,
            source_file=str(pkg.path),
            system_wide=opts.system_wide,
            flatpak_ref=app_id,
            notes="Installed via flatpak",
        )

    def _install_wheel(
        self,
        pkg: PackageInfo,
        app_id: str,
        display_name: str,
        opts: InstallOptions,
        log: LogFn,
    ) -> InstalledRecord:
        if shutil.which("pipx"):
            log("Installing Python wheel in an isolated environment via pipx...")
            rc = _run_streaming(["pipx", "install", "--force", str(pkg.path)], log)
            if rc != 0:
                raise InstallError(f"pipx install failed with exit code {rc}.")
            return InstalledRecord(
                app_id=app_id,
                name=display_name,
                format_type="wheel",
                subtype="whl",
                source_file=str(pkg.path),
                system_wide=False,
                pipx_package=app_id,
                notes="Installed via pipx",
            )
        raise InstallError(
            "Kali/Debian uses externally-managed Python environments. Install `pipx` (`sudo apt install pipx`) to safely install .whl apps."
        )

    def _install_archive(
        self,
        pkg: PackageInfo,
        app_id: str,
        display_name: str,
        opts: InstallOptions,
        log: LogFn,
        confirm: Optional[ConfirmFn],
    ) -> InstalledRecord:
        if opts.system_wide and os.geteuid() != 0:
            raise InstallError("System-wide archive installation (--system) must be run with sudo / root privileges.")

        with tempfile.TemporaryDirectory(prefix="kinstall-extract-") as tmp:
            extract_root = Path(tmp)
            log(f"Safely extracting {pkg.path.name} ({pkg.subtype})...")
            _extract_archive(pkg.path, pkg.subtype, extract_root)

            content_root = _unwrap_single_root(extract_root)

            # Check if the archive simply wraps a single .deb package
            deb_files = list(content_root.glob("*.deb"))
            non_hidden = [p for p in content_root.iterdir() if not p.name.startswith(".")]
            if len(deb_files) == 1 and len(non_hidden) <= 3:
                log(f"Archive contains a Debian package ({deb_files[0].name}); installing via apt...")
                deb_pkg = detect_package(deb_files[0])
                rec = self._install_deb(deb_pkg, app_id, display_name, opts, log)
                rec.source_file = str(pkg.path)
                rec.notes = f"Extracted from {pkg.path.name} and installed via apt"
                return rec

            install_dir, bin_dir, applications_dir = self._get_target_dirs(app_id, opts.system_wide)
            if install_dir.exists():
                log(f"Replacing previous installation at {install_dir}...")
                shutil.rmtree(install_dir)
            install_dir.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(content_root, install_dir, symlinks=True)
            log(f"Installed application files to {install_dir}")

        # Discover executables, icons, desktop entries
        executables = find_candidate_executables(install_dir, app_id)
        existing_desktops = find_existing_desktop_files(install_dir)
        icon_path = find_best_icon(install_dir, app_id)

        symlinks: list[str] = []
        desktop_files: list[str] = []
        notes_parts: list[str] = []

        if executables:
            log(f"Found {len(executables)} executable(s); primary: {executables[0].relative_to(install_dir)}")
            if opts.create_bin_links:
                symlinks = create_bin_symlinks(executables, app_id, bin_dir, log)

            if opts.create_desktop:
                is_gui = looks_like_gui_app(install_dir, existing_desktops, icon_path)
                if is_gui:
                    desktop_files = create_desktop_entry(
                        app_id=app_id,
                        display_name=display_name,
                        exec_path=executables[0],
                        icon_path=icon_path,
                        applications_dir=applications_dir,
                        existing_desktop_files=existing_desktops,
                        terminal=False,
                        log=log,
                    )
                else:
                    notes_parts.append("CLI tool detected; skipped GUI desktop shortcut")
                    log("CLI-only tool detected; skipped creating a desktop menu icon (linked to PATH instead).")
        else:
            # Check for source/installer hints
            installer_script = next(
                (install_dir / n for n in ("install.sh", "setup.sh", "configure", "Makefile") if (install_dir / n).exists()),
                None,
            )
            if installer_script:
                notes_parts.append(f"Extracted source/installer containing {installer_script.name}")
                log(f"No prebuilt binary found. Detected `{installer_script.name}` inside {install_dir}.")
                if installer_script.name.endswith(".sh") and (opts.allow_scripts or (confirm and confirm(f"Run bundled installer script {installer_script}?"))):
                    ensure_executable(installer_script)
                    rc = _run_streaming(["bash", str(installer_script)], log, cwd=install_dir)
                    if rc != 0:
                        log(f"Warning: bundled {installer_script.name} exited with code {rc}.")
                else:
                    log(f"Review and run manually if needed: cd {install_dir}")
            else:
                notes_parts.append("Extracted files (no executable auto-detected)")
                log("No executable binary auto-detected inside archive; files remain extracted in install directory.")

        return InstalledRecord(
            app_id=app_id,
            name=display_name,
            format_type="archive",
            subtype=pkg.subtype,
            source_file=str(pkg.path),
            system_wide=opts.system_wide,
            install_dir=str(install_dir),
            symlinks=symlinks,
            desktop_files=desktop_files,
            notes="; ".join(notes_parts),
        )

    def _install_appimage(
        self,
        pkg: PackageInfo,
        app_id: str,
        display_name: str,
        opts: InstallOptions,
        log: LogFn,
    ) -> InstalledRecord:
        if opts.system_wide and os.geteuid() != 0:
            raise InstallError("System-wide AppImage installation (--system) must be run with sudo / root privileges.")

        install_dir, bin_dir, applications_dir = self._get_target_dirs(app_id, opts.system_wide)
        if install_dir.exists():
            shutil.rmtree(install_dir)
        install_dir.mkdir(parents=True, exist_ok=True)

        target_appimage = install_dir / f"{app_id}.AppImage"
        shutil.copy2(pkg.path, target_appimage)
        ensure_executable(target_appimage)
        log(f"Installed AppImage to {target_appimage}")

        # Try extracting icon / .desktop metadata from the AppImage (best-effort)
        icon_path: Optional[Path] = None
        existing_desktops: list[Path] = []
        icon_path, existing_desktops = self._extract_appimage_metadata(target_appimage, install_dir, app_id, log)

        symlinks: list[str] = []
        if opts.create_bin_links:
            symlinks = create_bin_symlinks([target_appimage], app_id, bin_dir, log, max_links=1)

        desktop_files: list[str] = []
        if opts.create_desktop:
            desktop_files = create_desktop_entry(
                app_id=app_id,
                display_name=display_name,
                exec_path=target_appimage,
                icon_path=icon_path,
                applications_dir=applications_dir,
                existing_desktop_files=existing_desktops,
                terminal=False,
                log=log,
            )

        return InstalledRecord(
            app_id=app_id,
            name=display_name,
            format_type="appimage",
            subtype="appimage",
            source_file=str(pkg.path),
            system_wide=opts.system_wide,
            install_dir=str(install_dir),
            symlinks=symlinks,
            desktop_files=desktop_files,
            notes="Portable AppImage integrated with PATH and desktop menu",
        )

    def _extract_appimage_metadata(
        self,
        appimage_path: Path,
        install_dir: Path,
        app_id: str,
        log: LogFn,
    ) -> tuple[Optional[Path], list[Path]]:
        """Best-effort extraction of icon and .desktop file from an AppImage."""
        try:
            with tempfile.TemporaryDirectory(prefix="kinstall-ai-") as tmp:
                tmp_dir = Path(tmp)
                res = subprocess.run(
                    [str(appimage_path), "--appimage-extract", "*.desktop"],
                    cwd=str(tmp_dir),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                    check=False,
                )
                subprocess.run(
                    [str(appimage_path), "--appimage-extract", "*.png"],
                    cwd=str(tmp_dir),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                    check=False,
                )
                subprocess.run(
                    [str(appimage_path), "--appimage-extract", "*.svg"],
                    cwd=str(tmp_dir),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                    check=False,
                )
                squash = tmp_dir / "squashfs-root"
                if not squash.exists() or res.returncode not in (0, 1):
                    return None, []

                saved_desktops: list[Path] = []
                for dfile in find_existing_desktop_files(squash):
                    dst = install_dir / dfile.name
                    shutil.copy2(dfile, dst)
                    saved_desktops.append(dst)
                    break

                best_icon = find_best_icon(squash, app_id)
                saved_icon: Optional[Path] = None
                if best_icon:
                    saved_icon = install_dir / f"{app_id}-icon{best_icon.suffix}"
                    shutil.copy2(best_icon, saved_icon)
                    log(f"Extracted AppImage icon: {saved_icon.name}")
                return saved_icon, saved_desktops
        except Exception:
            return None, []

    def _install_binary(
        self,
        pkg: PackageInfo,
        app_id: str,
        display_name: str,
        opts: InstallOptions,
        log: LogFn,
    ) -> InstalledRecord:
        if opts.system_wide and os.geteuid() != 0:
            raise InstallError("System-wide binary installation (--system) must be run with sudo / root privileges.")

        install_dir, bin_dir, _ = self._get_target_dirs(app_id, opts.system_wide)
        if install_dir.exists():
            shutil.rmtree(install_dir)
        install_dir.mkdir(parents=True, exist_ok=True)

        target_bin = install_dir / app_id
        shutil.copy2(pkg.path, target_bin)
        ensure_executable(target_bin)
        log(f"Installed standalone binary to {target_bin}")

        symlinks: list[str] = []
        if opts.create_bin_links:
            symlinks = create_bin_symlinks([target_bin], app_id, bin_dir, log, max_links=1)

        return InstalledRecord(
            app_id=app_id,
            name=display_name,
            format_type="binary",
            subtype="elf",
            source_file=str(pkg.path),
            system_wide=opts.system_wide,
            install_dir=str(install_dir),
            symlinks=symlinks,
            notes="Standalone ELF binary",
        )

    def _install_script(
        self,
        pkg: PackageInfo,
        app_id: str,
        display_name: str,
        opts: InstallOptions,
        log: LogFn,
        confirm: Optional[ConfirmFn],
    ) -> InstalledRecord:
        if not opts.allow_scripts:
            prompt = f"Execute installer script '{pkg.path.name}'? Scripts run arbitrary commands on your system."
            if not confirm or not confirm(prompt):
                raise InstallError("Script execution cancelled (pass --allow-scripts / --yes to authorize running installer scripts).")

        ensure_executable(pkg.path)
        cmd = [str(pkg.path)]
        if opts.system_wide:
            cmd = _build_privileged_cmd(cmd, use_pkexec=opts.use_pkexec)
        log(f"Executing installer script {pkg.path.name}...")
        rc = _run_streaming(cmd, log, cwd=pkg.path.parent)
        if rc != 0:
            raise InstallError(f"Installer script exited with code {rc}.")

        return InstalledRecord(
            app_id=app_id,
            name=display_name,
            format_type="script",
            subtype=pkg.subtype,
            source_file=str(pkg.path),
            system_wide=opts.system_wide,
            notes="Executed external installer script (may require vendor uninstaller)",
        )

    def uninstall(
        self,
        app_id: str,
        log: LogFn = _default_log,
        use_pkexec: bool = False,
    ) -> InstalledRecord:
        """Cleanly remove a previously tracked app, its symlinks, desktop files, and package."""
        record = self.registry.get(app_id)
        if not record:
            raise InstallError(f"App '{app_id}' is not tracked in kinstall. Run `kinstall list` to view installed apps.")

        log(f"Uninstalling '{record.name}' ({record.format_type})...")

        if record.deb_package:
            env = os.environ.copy()
            env["DEBIAN_FRONTEND"] = "noninteractive"
            cmd = _build_privileged_cmd(["apt", "remove", "-y", record.deb_package], use_pkexec=use_pkexec)
            rc = _run_streaming(cmd, log, env=env)
            if rc != 0:
                raise InstallError(f"apt remove failed for '{record.deb_package}' (exit code {rc}).")

        if record.flatpak_ref and shutil.which("flatpak"):
            scope = "--system" if record.system_wide else "--user"
            cmd = ["flatpak", "uninstall", "-y", scope, record.flatpak_ref]
            if record.system_wide:
                cmd = _build_privileged_cmd(cmd, use_pkexec=use_pkexec)
            _run_streaming(cmd, log)

        if record.pipx_package and shutil.which("pipx"):
            _run_streaming(["pipx", "uninstall", record.pipx_package], log)

        # Remove symlinks
        for sym in record.symlinks:
            sym_path = Path(sym)
            if sym_path.is_symlink() or sym_path.exists():
                try:
                    sym_path.unlink()
                    log(f"Removed CLI link: {sym_path}")
                except OSError as exc:
                    log(f"Warning: could not remove {sym_path}: {exc}")

        # Remove .desktop files
        affected_app_dirs: set[Path] = set()
        for dfile in record.desktop_files:
            dpath = Path(dfile)
            if dpath.exists() or dpath.is_symlink():
                try:
                    dpath.unlink()
                    affected_app_dirs.add(dpath.parent)
                    log(f"Removed desktop launcher: {dpath}")
                except OSError as exc:
                    log(f"Warning: could not remove {dpath}: {exc}")

        for adir in affected_app_dirs:
            refresh_desktop_database(adir)

        # Remove install directory (only if inside managed roots!)
        if record.install_dir:
            idir = Path(record.install_dir).resolve()
            managed_roots = [self.registry.apps_dir.resolve(), Path("/opt/kinstall").resolve()]
            if idir.exists():
                if any(_is_within(idir, root) and idir != root for root in managed_roots):
                    shutil.rmtree(idir)
                    log(f"Removed install directory: {idir}")
                else:
                    log(f"Safety check: skipped deleting unmanaged path {idir}")

        self.registry.remove(record.app_id)
        log(f"Uninstalled '{record.name}'.")
        return record
