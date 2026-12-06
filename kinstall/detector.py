"""Smart package/archive/binary format detection using extensions and magic bytes."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class PackageInfo:
    """Metadata describing a detected downloadable installer/package."""

    path: Path
    format_type: str  # deb, archive, appimage, binary, script, rpm, flatpak, wheel, unknown
    subtype: str  # e.g. tar.gz, zip, 7z, elf, shell, deb
    suggested_name: str
    size_bytes: int
    metadata: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


COMPOUND_ARCHIVE_EXTS = (
    ".tar.gz",
    ".tar.xz",
    ".tar.bz2",
    ".tar.zst",
    ".tar.lz",
    ".tar.lzma",
    ".tgz",
    ".txz",
    ".tbz2",
    ".tbz",
    ".tzst",
    ".trz",
    ".tar",
    ".zip",
    ".7z",
)


def slugify_app_name(raw_name: str) -> str:
    """Derive a clean, filesystem-safe app identifier from a filename."""
    name = raw_name.strip()
    lower = name.lower()

    # Strip known extensions (including compound archive suffixes)
    for ext in (
        *COMPOUND_ARCHIVE_EXTS,
        ".deb",
        ".rpm",
        ".appimage",
        ".flatpakref",
        ".flatpak",
        ".whl",
        ".run",
        ".sh",
        ".bin",
    ):
        if lower.endswith(ext):
            name = name[: -len(ext)]
            lower = name.lower()
            break

    # Strip common version/arch suffixes like -1.2.3-linux-amd64, _v2.0_x86_64
    name = re.sub(
        r"[-_](?:v?\d+(?:\.\d+)+|linux|amd64|x86_64|x64|arm64|aarch64|i386|all|portable|setup|installer).*$",
        "",
        name,
        flags=re.IGNORECASE,
    )
    name = re.sub(r"[^a-zA-Z0-9._-]+", "-", name).strip("-_.")
    return (name or "installed-app").lower()


def _read_magic(path: Path, n: int = 32) -> bytes:
    try:
        with path.open("rb") as fh:
            return fh.read(n)
    except OSError:
        return b""


def _is_elf(magic: bytes) -> bool:
    return magic.startswith(b"\x7fELF")


def _is_appimage_magic(magic: bytes) -> bool:
    # Type 2 AppImage: ELF header with 'AI\x02' at offset 8; Type 1: 'AI\x01'
    return _is_elf(magic) and len(magic) >= 11 and magic[8:11] in (b"AI\x02", b"AI\x01")


def _inspect_deb_metadata(path: Path) -> dict[str, str]:
    meta: dict[str, str] = {}
    try:
        out = subprocess.check_output(
            ["dpkg-deb", "-f", str(path), "Package", "Version", "Architecture", "Description"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=10,
        )
        for line in out.splitlines():
            if ":" in line and not line.startswith(" "):
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
    except Exception:
        pass
    return meta


def detect_package(file_path: str | Path) -> PackageInfo:
    """Detect the format of a downloaded file using both filename and magic bytes."""
    path = Path(file_path).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")
    if path.is_dir():
        raise IsADirectoryError(f"Expected a file, got a directory: {path}")

    size_bytes = path.stat().st_size
    fname = path.name
    lower = fname.lower()
    magic = _read_magic(path, 64)
    suggested_name = slugify_app_name(fname)
    metadata: dict[str, str] = {}
    warnings: list[str] = []

    # 1. Debian package (.deb)
    if lower.endswith(".deb") or (magic.startswith(b"!<arch>\n") and b"debian-binary" in magic):
        metadata = _inspect_deb_metadata(path)
        if "Package" in metadata:
            suggested_name = metadata["Package"]
        return PackageInfo(
            path=path,
            format_type="deb",
            subtype="deb",
            suggested_name=suggested_name,
            size_bytes=size_bytes,
            metadata=metadata,
            warnings=warnings,
        )

    # 2. AppImage (extension or magic bytes)
    if lower.endswith(".appimage") or _is_appimage_magic(magic):
        return PackageInfo(
            path=path,
            format_type="appimage",
            subtype="appimage",
            suggested_name=suggested_name,
            size_bytes=size_bytes,
            metadata={"Type": "AppImage portable executable"},
            warnings=warnings,
        )

    # 3. RPM package
    if lower.endswith(".rpm") or magic.startswith(b"\xed\xab\xee\xdb"):
        return PackageInfo(
            path=path,
            format_type="rpm",
            subtype="rpm",
            suggested_name=suggested_name,
            size_bytes=size_bytes,
            metadata={"Type": "RPM package (converts via alien)"},
            warnings=warnings,
        )

    # 4. Flatpak
    if lower.endswith(".flatpak") or lower.endswith(".flatpakref"):
        return PackageInfo(
            path=path,
            format_type="flatpak",
            subtype=path.suffix.lstrip(".").lower(),
            suggested_name=suggested_name,
            size_bytes=size_bytes,
            metadata={"Type": "Flatpak bundle/reference"},
            warnings=warnings,
        )

    # 5. Python wheel
    if lower.endswith(".whl"):
        return PackageInfo(
            path=path,
            format_type="wheel",
            subtype="whl",
            suggested_name=suggested_name,
            size_bytes=size_bytes,
            metadata={"Type": "Python wheel package"},
            warnings=warnings,
        )

    # 6. Archives by extension
    for ext in COMPOUND_ARCHIVE_EXTS:
        if lower.endswith(ext):
            subtype = ext.lstrip(".")
            if subtype == "trz":
                # Handle common .trz (tar+gzip/xz/zstd/etc.) shorthand gracefully
                if magic.startswith(b"\x1f\x8b"):
                    subtype = "tar.gz"
                elif magic.startswith(b"\xfd7zXZ\x00"):
                    subtype = "tar.xz"
                elif magic.startswith(b"BZh"):
                    subtype = "tar.bz2"
                elif magic.startswith(b"\x28\xb5\x2f\xfd"):
                    subtype = "tar.zst"
                elif magic.startswith(b"PK\x03\x04"):
                    subtype = "zip"
                else:
                    subtype = "tar"
            return PackageInfo(
                path=path,
                format_type="archive",
                subtype=subtype,
                suggested_name=suggested_name,
                size_bytes=size_bytes,
                metadata={"Archive Format": subtype},
                warnings=warnings,
            )

    # 7. Archives by magic bytes (even if extension was stripped/renamed)
    if magic.startswith(b"PK\x03\x04"):
        return PackageInfo(path, "archive", "zip", suggested_name, size_bytes, {"Archive Format": "zip"})
    if magic.startswith(b"\x1f\x8b"):
        return PackageInfo(path, "archive", "tar.gz", suggested_name, size_bytes, {"Archive Format": "tar.gz"})
    if magic.startswith(b"\xfd7zXZ\x00"):
        return PackageInfo(path, "archive", "tar.xz", suggested_name, size_bytes, {"Archive Format": "tar.xz"})
    if magic.startswith(b"BZh"):
        return PackageInfo(path, "archive", "tar.bz2", suggested_name, size_bytes, {"Archive Format": "tar.bz2"})
    if magic.startswith(b"7z\xbc\xaf\x27\x1c"):
        return PackageInfo(path, "archive", "7z", suggested_name, size_bytes, {"Archive Format": "7z"})
    if magic.startswith(b"\x28\xb5\x2f\xfd"):
        return PackageInfo(path, "archive", "tar.zst", suggested_name, size_bytes, {"Archive Format": "tar.zst"})

    # 8. Installer scripts (.sh, .run, .bin with shebang)
    if lower.endswith((".sh", ".run")) or magic.startswith(b"#!"):
        warnings.append("Installer scripts execute arbitrary shell commands; review before running.")
        return PackageInfo(
            path=path,
            format_type="script",
            subtype=path.suffix.lstrip(".").lower() or "sh",
            suggested_name=suggested_name,
            size_bytes=size_bytes,
            metadata={"Type": "Executable installer script"},
            warnings=warnings,
        )

    # 9. Standalone ELF binary (e.g., downloaded CLI tool or .bin ELF)
    if _is_elf(magic):
        return PackageInfo(
            path=path,
            format_type="binary",
            subtype="elf",
            suggested_name=suggested_name,
            size_bytes=size_bytes,
            metadata={"Type": "Standalone Linux ELF executable"},
            warnings=warnings,
        )

    # 10. .bin fallback
    if lower.endswith(".bin"):
        warnings.append("Unrecognized .bin installer; will execute directly if confirmed.")
        return PackageInfo(
            path=path,
            format_type="script",
            subtype="bin",
            suggested_name=suggested_name,
            size_bytes=size_bytes,
            metadata={"Type": "Binary installer (.bin)"},
            warnings=warnings,
        )

    return PackageInfo(
        path=path,
        format_type="unknown",
        subtype=path.suffix.lstrip(".").lower() or "unknown",
        suggested_name=suggested_name,
        size_bytes=size_bytes,
        metadata={},
        warnings=["Unrecognized file format."],
    )


def format_size(num_bytes: int) -> str:
    """Human-readable byte size."""
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{value:.1f} TB"
