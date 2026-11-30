#!/usr/bin/env python3
"""Resolve GTK's logical-size icon variant; never rasterize or modify the theme."""
import json
import os
from pathlib import Path
import sys


def status_icon(theme_name, name, size):
    if not theme_name or "/" in name or name in (".", ".."):
        return ""
    search_roots = []
    xdg_data_home = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
    search_roots.append(Path(xdg_data_home) / "icons")
    search_roots.append(Path.home() / ".icons")
    for base in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":"):
        if base:
            search_roots.append(Path(base) / "icons")
    dirs = ("status/16", "status/22", "status/24", "status/32") if size <= 20 else ("status/22", "status/24", "status/16", "status/32")
    for root in search_roots:
        theme_dir = root / theme_name
        if not theme_dir.is_dir():
            continue
        for subdir in dirs:
            for ext in (".svg", ".png"):
                candidate = theme_dir / subdir / (name + ext)
                if candidate.is_file():
                    return str(candidate)
        symbolic = theme_dir / "status/symbolic" / (name if name.endswith("-symbolic") else f"{name}-symbolic")
        for ext in (".svg", ".png"):
            candidate = Path(str(symbolic) + ext)
            if candidate.is_file():
                return str(candidate)
    return ""


name = sys.argv[1]
result = {"name": name, "path": ""}
try:
    size = int(sys.argv[2])
    scale = max(1, round(float(sys.argv[3])))
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    settings = Gtk.Settings.get_default()
    theme_name = settings.get_property("gtk-icon-theme-name") if settings else ""
    path = status_icon(theme_name, name, size)
    if not path:
        icon = Gtk.IconTheme.get_default().lookup_icon_for_scale(
            name, size, scale, Gtk.IconLookupFlags.FORCE_SIZE
        )
        if icon:
            path = icon.get_filename() or ""
    result["path"] = path
except (ImportError, ValueError, AttributeError):
    # Quickshell's native icon source remains the fallback without PyGObject.
    pass
print(json.dumps(result))
