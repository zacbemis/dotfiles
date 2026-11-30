#!/usr/bin/env python3
"""Read-only wallpaper discovery; JSON preserves spaces, Unicode and newlines."""
import json
import sys
from pathlib import Path


def scan(directories: list[Path], current: Path) -> list[dict]:
    selected = current.resolve()
    directory = next((candidate for candidate in directories if candidate.is_dir()), None)
    if directory is None:
        return []
    extensions = {".jpg", ".jpeg", ".png", ".webp"}
    return [
        {"path": str(path.absolute()), "name": path.name,
         "current": path.resolve() == selected}
        for path in sorted(directory.rglob("*"), key=lambda p: str(p).casefold())
        if path.suffix.lower() in extensions and path.is_file()
    ]


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("usage: wallpaper-scan.py DIR... CURRENT", file=sys.stderr)
        sys.exit(2)
    try:
        candidates = [Path(arg) for arg in sys.argv[1:-1]]
        print(json.dumps(scan(candidates, Path(sys.argv[-1]))))
    except OSError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
