"""Enumerate in-scope ``.md`` source files (Section 8.1)."""

from __future__ import annotations

import os
from pathlib import Path

from .config import Config


def read_text(path: Path) -> str:
    """Read a file, never crashing on undecodable bytes (design principle 6)."""
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def enumerate_sources(root: Path, config: Config) -> list[str]:
    """Return sorted, de-duplicated KB-root-relative POSIX paths of source pages.

    Walk each ``[scope].include`` dir, pruning excluded segments in place, and
    collect ``*.md`` files whose basename is not a special file and whose path
    contains no excluded segment.
    """
    exclude = set(config.scope.exclude_segments)
    special = set(config.scope.special_files)
    found: set[str] = set()

    for include in config.scope.include:
        base = (root / include).resolve()
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            # Prune excluded directories in place so we never descend into them.
            dirnames[:] = sorted(d for d in dirnames if d not in exclude)
            for name in filenames:
                if not name.endswith(".md") or name in special:
                    continue
                abs_path = Path(dirpath) / name
                try:
                    rel = abs_path.resolve().relative_to(root.resolve())
                except ValueError:
                    continue
                parts = rel.parts
                if any(part in exclude for part in parts):
                    continue
                found.add(rel.as_posix())

    return sorted(found)
