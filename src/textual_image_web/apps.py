"""One list of your apps, for the terminal (sixel-term) and the browser.

The file (default ``~/.config/sixel-term/apps.toml``)::

    [windows]                          # terminal programs: only in sixel-term
    files = "yazi ~"

    [apps]                             # Textual apps: in sixel-term and in the browser
    wind = "python ~/apps/wind.py"

Commands are run by the shell, as you would type them.

@version 0.3.0
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path


def default_file() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sixel-term" / "apps.toml"


def load_apps(file: str | Path | None = None, table: str = "apps") -> dict[str, str]:
    """The apps of one table as {name: command}, in the order of the file."""
    path = Path(file).expanduser() if file else default_file()
    with open(path, "rb") as f:
        entries = tomllib.load(f).get(table, {})
    for name, command in entries.items():
        if not isinstance(command, str) or not command.strip():
            raise ValueError(f"{path}: [{table}] {name} must be a command in quotes")
    return entries
