"""Allow running with `python3 -m kinstall`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
