"""Comprehensive tests for Kali Universal Installer (kinstall)."""

from __future__ import annotations

import io
import os
import stat
import subprocess
import tarfile
import zipfile
from pathlib import Path
from unittest import mock

import pytest

from kinstall.cli import main as cli_main
from kinstall.detector import detect_package, slugify_app_name
from kinstall.installers import InstallError, InstallOptions, UniversalInstaller
from kinstall.registry import InstallRegistry


@pytest.fixture
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    home = tmp_path / "kinstall_home"
    bin_dir = tmp_path / "bin"
    apps_dir = tmp_path / "applications"
    monkeypatch.setenv("KINSTALL_HOME", str(home))
    monkeypatch.setenv("KINSTALL_BIN_DIR", str(bin_dir))
    monkeypatch.setenv("KINSTALL_APPS_MENU_DIR", str(apps_dir))
    return {"home": home, "bin": bin_dir, "apps": apps_dir, "tmp": tmp_path}


def _make_elf_stub(path: Path, is_appimage: bool = False) -> Path:
    header = bytearray(b"\x7fELF" + b"\x02\x01\x01\x00" + (b"AI\x02" if is_appimage else b"\x00\x00\x00") + b"\x00" * 53)
    path.write_bytes(bytes(header))
    return path


def _make_tar_gz(archive_path: Path, files: dict[str, tuple[bytes, int]]) -> Path:
    with tarfile.open(archive_path, "w:gz") as tf:
        for rel, (data, mode) in files.items():
            info = tarfile.TarInfo(name=rel)
            info.size = len(data)
            info.mode = mode
            tf.addfile(info, io.BytesIO(data))
    return archive_path


def _make_zip(archive_path: Path, files: dict[str, tuple[bytes, int]]) -> Path:
    with zipfile.ZipFile(archive_path, "w") as zf:
        for rel, (data, mode) in files.items():
            zi = zipfile.ZipInfo(rel)
            zi.external_attr = (mode & 0xFFFF) << 16
            zf.writestr(zi, data)
    return archive_path


def test_slugify_app_name():
    assert slugify_app_name("BurpSuite-2025.1-linux-x64.tar.gz") == "burpsuite"
    assert slugify_app_name("ffuf_2.1.0_linux_amd64.trz") == "ffuf"
    assert slugify_app_name("Obsidian-1.7.4.AppImage") == "obsidian"
    assert slugify_app_name("code_1.95.0_amd64.deb") == "code"


def test_detect_real_deb(tmp_path: Path):
    pkg_root = tmp_path / "demo_pkg"
    (pkg_root / "DEBIAN").mkdir(parents=True)
    (pkg_root / "DEBIAN" / "control").write_text(
        "Package: kali-demo-tool\n"
        "Version: 1.2.3\n"
        "Architecture: all\n"
        "Maintainer: Test <test@example.com>\n"
        "Description: Demo package for kinstall tests\n",
        encoding="utf-8",
    )
    deb_path = tmp_path / "demo.deb"
    subprocess.run(["dpkg-deb", "--build", str(pkg_root), str(deb_path)], check=True, stdout=subprocess.DEVNULL)

    info = detect_package(deb_path)
    assert info.format_type == "deb"
    assert info.suggested_name == "kali-demo-tool"
    assert info.metadata["Version"] == "1.2.3"


def test_detect_trz_and_magic_bytes(tmp_path: Path):
    trz_path = _make_tar_gz(tmp_path / "mytool-1.0.trz", {"mytool/bin/mytool": (b"#!/bin/sh\necho hi\n", 0o755)})
    info = detect_package(trz_path)
    assert info.format_type == "archive"
    assert info.subtype == "tar.gz"
    assert info.suggested_name == "mytool"

    # File with no extension detected via ELF / AppImage magic
    ai = _make_elf_stub(tmp_path / "CoolApp", is_appimage=True)
    ai_info = detect_package(ai)
    assert ai_info.format_type == "appimage"

    elf = _make_elf_stub(tmp_path / "standalone-cli", is_appimage=False)
    elf_info = detect_package(elf)
    assert elf_info.format_type == "binary"


def test_install_and_uninstall_gui_tar_gz(isolated_env: dict[str, Path]):
    tmp = isolated_env["tmp"]
    fake_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 200
    archive = _make_tar_gz(
        tmp / "CyberNotes-1.0-linux-amd64.tar.gz",
        {
            "CyberNotes-1.0/bin/cybernotes": (b"#!/bin/sh\necho running-cybernotes\n", 0o755),
            "CyberNotes-1.0/share/icons/cybernotes.png": (fake_png, 0o644),
        },
    )

    installer = UniversalInstaller()
    logs: list[str] = []
    rec = installer.install(archive, log=logs.append)

    assert rec.app_id == "cybernotes"
    assert len(rec.symlinks) == 1
    assert len(rec.desktop_files) == 1

    sym = Path(rec.symlinks[0])
    desktop = Path(rec.desktop_files[0])
    install_dir = Path(rec.install_dir)

    assert sym.is_symlink()
    assert desktop.exists()
    assert install_dir.exists()
    assert "cybernotes.png" in desktop.read_text(encoding="utf-8")

    # Actually execute the symlinked tool!
    out = subprocess.check_output([str(sym)], text=True).strip()
    assert out == "running-cybernotes"

    # Now cleanly uninstall and confirm everything is gone
    installer.uninstall("cybernotes", log=logs.append)
    assert not sym.exists() and not sym.is_symlink()
    assert not desktop.exists()
    assert not install_dir.exists()
    assert installer.registry.get("cybernotes") is None


def test_install_and_uninstall_cli_zip(isolated_env: dict[str, Path]):
    tmp = isolated_env["tmp"]
    archive = _make_zip(
        tmp / "reconscan_2.0_linux_amd64.zip",
        {
            "reconscan": (b"#!/bin/sh\necho recon-ok\n", 0o755),
            "README.md": (b"# ReconScan\n", 0o644),
        },
    )
    installer = UniversalInstaller()
    rec = installer.install(archive, log=lambda _: None)

    assert rec.app_id == "reconscan"
    assert len(rec.symlinks) == 1
    # Pure CLI tool should not clutter the GUI application menu
    assert rec.desktop_files == []
    assert subprocess.check_output([rec.symlinks[0]], text=True).strip() == "recon-ok"

    installer.uninstall("reconscan", log=lambda _: None)
    assert not Path(rec.symlinks[0]).exists()
    assert not Path(rec.install_dir).exists()


def test_install_and_uninstall_appimage(isolated_env: dict[str, Path]):
    tmp = isolated_env["tmp"]
    ai_path = _make_elf_stub(tmp / "MyApp-3.2.1-x86_64.AppImage", is_appimage=True)

    installer = UniversalInstaller()
    rec = installer.install(ai_path, log=lambda _: None)

    assert rec.app_id == "myapp"
    assert rec.format_type == "appimage"
    assert len(rec.symlinks) == 1
    assert len(rec.desktop_files) == 1
    assert Path(rec.install_dir, "myapp.AppImage").stat().st_mode & stat.S_IXUSR

    installer.uninstall("myapp", log=lambda _: None)
    assert not Path(rec.desktop_files[0]).exists()
    assert not Path(rec.symlinks[0]).exists()
    assert not Path(rec.install_dir).exists()


def test_install_and_uninstall_standalone_binary(isolated_env: dict[str, Path]):
    tmp = isolated_env["tmp"]
    bin_file = _make_elf_stub(tmp / "chisel_1.9.1_linux_amd64", is_appimage=False)

    installer = UniversalInstaller()
    rec = installer.install(bin_file, log=lambda _: None)

    assert rec.app_id == "chisel"
    assert rec.format_type == "binary"
    assert len(rec.symlinks) == 1
    assert Path(rec.symlinks[0]).name == "chisel"

    installer.uninstall("chisel", log=lambda _: None)
    assert not Path(rec.symlinks[0]).exists()


def test_script_requires_confirmation(isolated_env: dict[str, Path]):
    tmp = isolated_env["tmp"]
    marker = tmp / "script_ran.txt"
    script = tmp / "setup-tool.sh"
    script.write_text(f"#!/bin/sh\necho ok > '{marker}'\n", encoding="utf-8")

    installer = UniversalInstaller()
    # Refused without confirmation
    with pytest.raises(InstallError):
        installer.install(script, log=lambda _: None)
    assert not marker.exists()

    # Succeeds when explicitly allowed
    rec = installer.install(script, options=InstallOptions(allow_scripts=True), log=lambda _: None)
    assert marker.exists()
    assert rec.format_type == "script"


def test_blocks_zip_slip_and_tar_traversal(isolated_env: dict[str, Path]):
    tmp = isolated_env["tmp"]

    bad_zip = tmp / "evil.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../../escaped.txt", "pwn")

    bad_tar = tmp / "evil.tar.gz"
    with tarfile.open(bad_tar, "w:gz") as tf:
        info = tarfile.TarInfo(name="../escaped.txt")
        data = b"pwn"
        info.size = len(data)
        tf.addfile(info, io.BytesIO(data))

    installer = UniversalInstaller()
    with pytest.raises(InstallError, match="Blocked path traversal"):
        installer.install(bad_zip, log=lambda _: None)
    with pytest.raises(InstallError, match="Blocked path traversal"):
        installer.install(bad_tar, log=lambda _: None)


def test_deb_install_and_uninstall_mocked_apt(isolated_env: dict[str, Path]):
    tmp = isolated_env["tmp"]
    pkg_root = tmp / "mockpkg"
    (pkg_root / "DEBIAN").mkdir(parents=True)
    (pkg_root / "DEBIAN" / "control").write_text(
        "Package: mock-kali-app\nVersion: 0.1\nArchitecture: all\nMaintainer: T <t@e.com>\nDescription: test\n",
        encoding="utf-8",
    )
    deb_path = tmp / "mock-kali-app.deb"
    subprocess.run(["dpkg-deb", "--build", str(pkg_root), str(deb_path)], check=True, stdout=subprocess.DEVNULL)

    installer = UniversalInstaller()
    with mock.patch("kinstall.installers._run_streaming", return_value=0) as mock_run:
        rec = installer.install(deb_path, log=lambda _: None)
        assert rec.deb_package == "mock-kali-app"
        assert "apt" in mock_run.call_args[0][0]
        assert "install" in mock_run.call_args[0][0]

        installer.uninstall("mock-kali-app", log=lambda _: None)
        assert "remove" in mock_run.call_args[0][0]
        assert "mock-kali-app" in mock_run.call_args[0][0]


def test_cli_shorthand_list_inspect_uninstall(isolated_env: dict[str, Path], capsys: pytest.CaptureFixture[str]):
    tmp = isolated_env["tmp"]
    trz = _make_tar_gz(tmp / "fasttool-1.0.trz", {"fasttool": (b"#!/bin/sh\necho fast\n", 0o755)})

    # inspect
    assert cli_main(["inspect", str(trz)]) == 0
    assert "Detected Format: archive (tar.gz)" in capsys.readouterr().out

    # shorthand install: `kinstall <file>`
    assert cli_main([str(trz)]) == 0
    assert "Successfully installed" in capsys.readouterr().out

    # list
    assert cli_main(["list"]) == 0
    out = capsys.readouterr().out
    assert "fasttool" in out

    # uninstall
    assert cli_main(["uninstall", "fasttool"]) == 0
    assert "Uninstalled" in capsys.readouterr().out


def test_gui_headless_smoke(isolated_env: dict[str, Path], monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    from kinstall.gui import MainWindow

    app = QApplication.instance() or QApplication([])
    tmp = isolated_env["tmp"]
    trz = _make_tar_gz(tmp / "guicheck-1.0.tar.gz", {"guicheck": (b"#!/bin/sh\necho ok\n", 0o755)})

    win = MainWindow(initial_file=str(trz))
    assert win.name_input.text() == "guicheck"
    assert win.install_btn.isEnabled()
    win.close()
    app.processEvents()
