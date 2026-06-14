"""Split YAML frontmatter and parse the fields we care about (Section 8.2-8.3).

This is intentionally a tiny, dependency-free parser. It handles the small
subset of YAML that knowledge-base frontmatter actually uses: scalar fields,
inline lists, and block lists. It is not a general YAML implementation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# An entry of a ``related:`` (or similar) list, with the 1-based line number it
# appeared on in the original file.
RelatedEntry = tuple[str, int]

_COMMENT_RE = re.compile(r"\s+#.*$")


@dataclass
class Frontmatter:
    # Scalar and list fields, lowercased keys -> str or list[str].
    fields: dict[str, object] = field(default_factory=dict)
    # ``related:`` entries with their 1-based source line numbers.
    related: list[RelatedEntry] = field(default_factory=list)
    # The body text (everything after the closing frontmatter delimiter).
    body: str = ""
    # 1-based line number in the original file where ``body`` begins.
    body_start_line: int = 1
    # Whether a frontmatter block was present at all.
    present: bool = False

    def get_scalar(self, key: str) -> str | None:
        value = self.fields.get(key.lower())
        if isinstance(value, str):
            return value
        return None


def _strip_value(raw: str) -> str:
    """Strip a trailing ``# comment`` and surrounding quotes."""
    value = _COMMENT_RE.sub("", raw).strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1]
    return value.strip()


def _split_inline_list(raw: str) -> list[str]:
    inner = raw.strip()
    if inner.startswith("[") and inner.endswith("]"):
        inner = inner[1:-1]
    items = []
    for part in inner.split(","):
        item = _strip_value(part)
        if item:
            items.append(item)
    return items


def split_frontmatter(text: str) -> Frontmatter:
    """Split ``text`` into frontmatter fields and body.

    A file has frontmatter iff its first non-empty line is exactly ``---``. The
    block ends at the next line that is ``---`` or ``...``.
    """
    lines = text.split("\n")

    # Find the first non-empty line.
    first_idx = None
    for i, line in enumerate(lines):
        if line.strip() != "":
            first_idx = i
            break

    if first_idx is None or lines[first_idx].strip() != "---":
        # No frontmatter; the whole file is body.
        return Frontmatter(body=text, body_start_line=1, present=False)

    # Collect frontmatter lines until the closing delimiter.
    fm_lines: list[tuple[int, str]] = []  # (1-based line number, text)
    close_idx = None
    for i in range(first_idx + 1, len(lines)):
        stripped = lines[i].strip()
        if stripped in ("---", "..."):
            close_idx = i
            break
        fm_lines.append((i + 1, lines[i]))

    if close_idx is None:
        # Unterminated frontmatter: treat the whole file as body, fail soft.
        return Frontmatter(body=text, body_start_line=1, present=False)

    body_lines = lines[close_idx + 1 :]
    body = "\n".join(body_lines)
    body_start_line = close_idx + 2  # 1-based line of first body line

    fm = Frontmatter(body=body, body_start_line=body_start_line, present=True)
    _parse_fields(fm_lines, fm)
    return fm


def _parse_fields(fm_lines: list[tuple[int, str]], fm: Frontmatter) -> None:
    i = 0
    while i < len(fm_lines):
        lineno, line = fm_lines[i]
        # Skip blanks and comments.
        if line.strip() == "" or line.lstrip().startswith("#"):
            i += 1
            continue
        # Only treat unindented lines as top-level keys.
        if line[:1] in (" ", "\t"):
            i += 1
            continue
        match = re.match(r"([^:]+):(.*)$", line)
        if not match:
            i += 1
            continue
        key = match.group(1).strip().lower()
        rest = match.group(2)

        if rest.strip() == "":
            # Could be a block list: gather following indented "- item" lines.
            items: list[str] = []
            item_lines: list[tuple[int, str]] = []
            j = i + 1
            while j < len(fm_lines):
                jl, jtext = fm_lines[j]
                if jtext.strip() == "":
                    j += 1
                    continue
                if jtext[:1] not in (" ", "\t"):
                    break
                bullet = re.match(r"\s*-\s+(.*)$", jtext)
                if not bullet:
                    break
                value = _strip_value(bullet.group(1))
                if value:
                    items.append(value)
                    item_lines.append((jl, value))
                j += 1
            if items:
                fm.fields[key] = items
                if key == "related":
                    fm.related.extend((v, ln) for ln, v in item_lines)
            else:
                fm.fields[key] = ""
            i = j
            continue

        if rest.strip().startswith("["):
            items = _split_inline_list(rest)
            fm.fields[key] = items
            if key == "related":
                fm.related.extend((v, lineno) for v in items)
        else:
            value = _strip_value(rest)
            fm.fields[key] = value
            if key == "related" and value:
                fm.related.append((value, lineno))
        i += 1
