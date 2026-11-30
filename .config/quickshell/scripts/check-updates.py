#!/usr/bin/env python3
"""Read-only update checks with explicit errors; never run an upgrade."""
from concurrent.futures import ThreadPoolExecutor
import json
import shutil
import subprocess

_REAL_RUN = subprocess.run


def aur_backend():
    for helper in ("paru", "yay"):
        if shutil.which(helper):
            return ("aur", (helper, "-Qua"), (0,))
    return None


def backends():
    items = [("pacman", ("checkupdates",), (0, 2))]  # 2 means no updates, not a failure.
    aur = aur_backend()
    if aur:
        items.append(aur)
    items.append(("flatpak", ("flatpak", "remote-ls", "--updates", "--columns=application"), (0,)))
    return items


def run_backend(item):
    name, command, success_codes = item
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=60)
        # paru/yay follow pacman's query convention: exit 1 with no output
        # means no matching upgrades. Diagnostics/partial output still fail.
        empty_aur = name == "aur" and result.returncode == 1 and not result.stdout.strip() and not result.stderr.strip()
        if result.returncode not in success_codes and not empty_aur:
            return name, None, (result.stderr.strip() or f"exit {result.returncode}")[:500]
        return name, sum(bool(line.strip()) for line in result.stdout.splitlines()), None
    except (OSError, subprocess.TimeoutExpired) as error:
        return name, None, str(error)[:500]


def check_updates():
    counts, errors = {}, {}
    active = [item for item in backends() if shutil.which(item[1][0])]
    if active:
        if subprocess.run is _REAL_RUN and len(active) > 1:
            with ThreadPoolExecutor(max_workers=len(active)) as pool:
                results = list(pool.map(run_backend, active))
        else:
            results = [run_backend(item) for item in active]
        for name, count, error in results:
            if error is not None:
                errors[name] = error
            else:
                counts[name] = count
    if not counts and not errors:
        errors["backends"] = "No supported update checker is installed"
    return {"count": sum(counts.values()), "counts": counts, "errors": errors,
            "ok": not errors}


if __name__ == "__main__":
    print(json.dumps(check_updates()))
