"""Command-line interface for Kali Universal Installer (kinstall)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional

from . import __version__
from .installers import InstallError, InstallOptions, UniversalInstaller

SUBCOMMANDS = {"install", "inspect", "list", "ls", "uninstall", "remove", "rm", "gui"}


def _confirm_cli(prompt: str) -> bool:
    if not sys.stdin.isatty():
        return False
    try:
        answer = input(f"[?] {prompt} [y/N]: ").strip().lower()
        return answer in {"y", "yes"}
    except (EOFError, KeyboardInterrupt):
        return False


def _print_table(headers: list[str], rows: list[list[str]]) -> None:
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*headers))
    print("  ".join("-" * w for w in widths))
    for row in rows:
        print(fmt.format(*row))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kinstall",
        description=(
            "Kali Universal Installer — install & manage .deb, .tar.gz/.tgz/.tar.xz/.tar.bz2/.tar.zst/.trz, "
            ".zip, .7z, .AppImage, .rpm, .flatpak, .whl, .sh/.run, and ELF binaries."
        ),
        epilog="Tip: You can also run `kinstall <file>` directly as a shorthand for `kinstall install <file>`.",
    )
    parser.add_argument("-V", "--version", action="version", version=f"kinstall {__version__}")

    sub = parser.add_subparsers(dest="command")

    # install
    p_inst = sub.add_parser("install", help="Install a downloaded file")
    p_inst.add_argument("file", help="Path to .deb, archive, .AppImage, binary, or script")
    p_inst.add_argument("--name", help="Custom app name / ID")
    p_inst.add_argument("--system", action="store_true", help="Install system-wide (/opt/kinstall, /usr/local/bin)")
    p_inst.add_argument("--no-desktop", action="store_true", help="Do not create a .desktop menu entry")
    p_inst.add_argument("--no-bin", action="store_true", help="Do not create CLI symlinks in PATH")
    p_inst.add_argument(
        "-y",
        "--yes",
        "--allow-scripts",
        dest="allow_scripts",
        action="store_true",
        help="Auto-approve running installer scripts (.sh/.run/install.sh)",
    )
    p_inst.add_argument("--dry-run", action="store_true", help="Detect & preview without making changes")
    p_inst.add_argument("--pkexec", action="store_true", help="Use graphical pkexec instead of sudo for root")

    # inspect
    p_insp = sub.add_parser("inspect", help="Inspect a file without installing it")
    p_insp.add_argument("file", help="Path to inspect")

    # list
    sub.add_parser("list", aliases=["ls"], help="List all apps installed with kinstall")

    # uninstall
    p_un = sub.add_parser("uninstall", aliases=["remove", "rm"], help="Cleanly uninstall a tracked app")
    p_un.add_argument("app", help="App ID or name (see `kinstall list`)")
    p_un.add_argument("--pkexec", action="store_true", help="Use graphical pkexec instead of sudo for root")

    # gui
    p_gui = sub.add_parser("gui", help="Launch the drag-and-drop desktop GUI")
    p_gui.add_argument("file", nargs="?", help="Optional file to preload in the GUI")

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    raw_args = list(sys.argv[1:] if argv is None else argv)

    # Shorthand: `kinstall ~/Downloads/foo.tar.gz [flags...]` -> `kinstall install ~/Downloads/foo.tar.gz [flags...]`
    if raw_args and not raw_args[0].startswith("-") and raw_args[0] not in SUBCOMMANDS:
        raw_args = ["install", *raw_args]

    parser = build_parser()
    if not raw_args:
        parser.print_help()
        return 0

    args = parser.parse_args(raw_args)
    installer = UniversalInstaller()

    try:
        if args.command == "install":
            opts = InstallOptions(
                name=args.name,
                system_wide=args.system,
                create_desktop=not args.no_desktop,
                create_bin_links=not args.no_bin,
                allow_scripts=args.allow_scripts,
                dry_run=args.dry_run,
                use_pkexec=args.pkexec,
            )
            installer.install(args.file, options=opts, confirm=_confirm_cli)
            return 0

        if args.command == "inspect":
            result = installer.inspect(args.file)
            for line in result.details:
                print(line)
            return 0

        if args.command in ("list", "ls"):
            records = installer.registry.list_all()
            if not records:
                print("No apps installed with kinstall yet.")
                return 0
            rows = []
            for r in records:
                cmds = ", ".join(Path(s).name for s in r.symlinks) if r.symlinks else (r.deb_package or "-")
                loc = r.install_dir or (f"apt:{r.deb_package}" if r.deb_package else "-")
                rows.append([r.app_id, f"{r.format_type}/{r.subtype}", cmds, loc, r.installed_at[:10]])
            _print_table(["ID", "FORMAT", "COMMANDS/PKG", "LOCATION", "INSTALLED"], rows)
            return 0

        if args.command in ("uninstall", "remove", "rm"):
            installer.uninstall(args.app, use_pkexec=args.pkexec)
            return 0

        if args.command == "gui":
            from .gui import launch_gui

            return launch_gui(initial_file=args.file)

        parser.print_help()
        return 0

    except (InstallError, FileNotFoundError, IsADirectoryError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
