#!/usr/bin/env python3
"""Track and link explicit tool configs without exporting local private state.

No credentials, project trust, sessions or package caches are exported.
No tools, hooks, extensions or network installers are executed.
"""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
CREDENTIAL = re.compile(r"-----BEGIN (?:OPENSSH |RSA |EC )?PRIVATE KEY-----|\bgh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|\bsk-[A-Za-z0-9_-]{20,}|Bearer\s+[A-Za-z0-9._-]{12,}")
PRIVATE_KEY = re.compile(r"^(?:auth|authInfo|oauth|api[_-]?key|access[_-]?token|refresh[_-]?token|password|secret|copilot_tokens|trustedWorkspaces|trusted_hash|projects)$", re.I)


def jsonc(text):
    # Preserve strings verbatim while removing comments and trailing commas.
    strings = r'("(?:\\.|[^"\\])*")'
    text = re.sub(strings + r'|//[^\r\n]*|/\*[\s\S]*?\*/', lambda m: m[1] or " ", text)
    text = re.sub(strings + r'|,(\s*[}\]])', lambda m: m[1] or m[2], text)
    return json.loads(text)


def check_preferences(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if PRIVATE_KEY.fullmatch(key):
                raise ValueError(f"Private state cannot be exported: {key}")
            check_preferences(item)
    elif isinstance(value, list):
        for item in value:
            check_preferences(item)
    elif isinstance(value, str) and CREDENTIAL.search(value):
        raise ValueError("Credential-shaped value cannot be exported")


def backup(path, home, directory):
    if path.exists() or path.is_symlink():
        target = directory / path.relative_to(home)
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        shutil.copy2(path, target, follow_symlinks=False)


def managed_files(root):
    for name in json.loads((root / "tool-settings/manifest.json").read_text())["files"]:
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Manifest paths must be relative to HOME")
        if not (root / relative).is_file():
            raise ValueError(f"Missing tracked config: {relative}")
        yield relative


def link_status(source, path):
    if path.resolve() == source.resolve():
        return "absolute" if path.is_symlink() and os.path.isabs(os.readlink(path)) else "linked"
    if not path.is_file():
        return "missing"
    return "matches" if path.read_bytes() == source.read_bytes() else "differs"


def link(root, home, directory, only=None):
    files = list(managed_files(root))
    if only is not None:
        selected = {Path(name) for name in only}
        unknown = selected - set(files)
        if unknown:
            raise ValueError("Unmanaged paths requested: " + ", ".join(sorted(map(str, unknown))))
        files = [relative for relative in files if relative in selected]
    for relative in files:
        source, path = root / relative, home / relative
        # A Stow-folded parent can expose the actual source file, not a leaf
        # symlink. Never replace that file with a link to itself.
        if not path.is_symlink() and path.resolve() == source.resolve():
            continue
        target = os.path.relpath(source.resolve(), path.parent.resolve())
        if path.is_symlink() and os.readlink(path) == target and path.resolve() == source.resolve():
            continue
        backup(path, home, directory)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + f".dotfiles-{os.getpid()}")
        temporary.symlink_to(target)
        temporary.replace(path)
        print(f"Linked: {relative}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "link"))
    parser.add_argument("--only", nargs="+", metavar="PATH", help="Link only these managed paths")
    args = parser.parse_args()
    if args.only is not None and args.action != "link":
        parser.error("--only is supported only for link")
    home = Path.home()
    if args.action == "status":
        for relative in managed_files(ROOT):
            source, path = ROOT / relative, home / relative
            state = link_status(source, path)
            print(f"{state:8} {relative}")
    else:
        directory = Path(os.environ.get("XDG_STATE_HOME", str(home / ".local/state"))) / "dotfiles-tool-settings" / (datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{os.getpid()}")
        directory.mkdir(parents=True, mode=0o700)
        link(ROOT, home, directory, only=args.only)
        print(f"Existing files backed up under {directory}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(f"tool-settings: {error}")
