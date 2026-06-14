"""Index regeneration with marker-based regen and a diff preview (Section 10)."""

from __future__ import annotations

import difflib
from dataclasses import dataclass
from pathlib import Path

from .config import Config
from .frontmatter import split_frontmatter
from .links import page_title
from .walk import enumerate_sources, read_text

MARKER_START = "<!-- mdkb:index:start -->"
MARKER_END = "<!-- mdkb:index:end -->"


@dataclass
class IndexResult:
    path: Path
    current: str
    generated: str
    changed: bool

    def diff(self) -> str:
        rel = self.path.name
        return "".join(
            difflib.unified_diff(
                self.current.splitlines(keepends=True),
                self.generated.splitlines(keepends=True),
                fromfile=f"a/{rel}",
                tofile=f"b/{rel}",
            )
        )


def _escape_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def _row(rel: str, columns: list[str], titles: dict, fm) -> list[str]:
    cells = []
    for col in columns:
        if col == "title":
            cells.append(_escape_cell(titles[rel]))
        else:
            value = fm.fields.get(col, "")
            if isinstance(value, list):
                value = ", ".join(value)
            cells.append(_escape_cell(str(value)))
    return cells


def build_table(root: Path, config: Config) -> str:
    """Render the generated index table (no markers), grouped per config."""
    sources = enumerate_sources(root, config)
    columns = config.index.columns
    group_by = config.index.group_by

    rows: list[tuple[str, str, list[str]]] = []  # (group, rel, cells)
    titles: dict[str, str] = {}
    for rel in sources:
        text = read_text(root / rel)
        fm = split_frontmatter(text)
        titles[rel] = page_title(rel, fm.body, fm)
        group = ""
        if group_by:
            gv = fm.fields.get(group_by, "")
            if isinstance(gv, list):
                gv = ", ".join(gv)
            group = str(gv).strip() or "Uncategorized"
        rows.append((group, rel, _row(rel, columns, titles, fm)))

    header = "| " + " | ".join(c.replace("_", " ").title() for c in columns) + " | Page |"
    sep = "| " + " | ".join("---" for _ in columns) + " | --- |"

    def render_rows(group_rows):
        lines = [header, sep]
        for _group, rel, cells in sorted(group_rows, key=lambda r: r[1]):
            link = f"[{rel}]({rel})"
            lines.append("| " + " | ".join(cells) + f" | {link} |")
        return lines

    out: list[str] = []
    if group_by:
        groups = sorted({g for g, _, _ in rows})
        for group in groups:
            group_rows = [r for r in rows if r[0] == group]
            out.append(f"### {group}")
            out.append("")
            out.extend(render_rows(group_rows))
            out.append("")
        if not groups:
            out.extend(render_rows([]))
    else:
        out.extend(render_rows(rows))

    return "\n".join(out).rstrip() + "\n"


def _splice(current: str, block: str) -> str:
    """Insert the generated block between markers, preserving everything else."""
    marked = f"{MARKER_START}\n{block.rstrip()}\n{MARKER_END}\n"
    if MARKER_START in current and MARKER_END in current:
        start = current.index(MARKER_START)
        end = current.index(MARKER_END) + len(MARKER_END)
        # Keep a trailing newline after the end marker if present.
        tail = current[end:]
        return current[:start] + marked.rstrip("\n") + tail if tail else current[:start] + marked
    if current.strip() == "":
        return f"# Index\n\n{marked}"
    # Preserve hand-written content; append the generated block at the end.
    sep = "" if current.endswith("\n") else "\n"
    return f"{current}{sep}\n{marked}"


def regenerate(root: Path, config: Config) -> IndexResult:
    path = root / config.index.path
    current = read_text(path) if path.is_file() else ""
    block = build_table(root, config)
    generated = _splice(current, block)
    return IndexResult(
        path=path,
        current=current,
        generated=generated,
        changed=current != generated,
    )
