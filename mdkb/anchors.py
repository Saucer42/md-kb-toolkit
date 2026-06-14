"""Collect valid heading / explicit-id anchors and compute GitHub slugs (8.7).

Slugging varies between renderers, so anchor validation is advisory only.
"""

from __future__ import annotations

import re

_TAG_RE = re.compile(r"<[^>]+>")
_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_STRIP_CHARS = str.maketrans("", "", "`*_~")
_NONWORD_RE = re.compile(r"[^\w\s-]", re.UNICODE)
_WS_RE = re.compile(r"\s")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^\s*(```+|~~~+)")
_CUSTOM_ID_RE = re.compile(r"\{#([^}]+)\}\s*$")
_NAME_ATTR_RE = re.compile(r"""<a\s+[^>]*name\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
_ID_ATTR_RE = re.compile(r"""\bid\s*=\s*["']([^"']+)["']""", re.IGNORECASE)


def gh_slug(text: str) -> str:
    """Compute a GitHub-style heading slug.

    lowercase; strip HTML tags; collapse markdown links to their text; strip
    `` ` * _ ~ ``; drop remaining non-word/space/hyphen chars; replace each
    whitespace char with one hyphen (runs are NOT collapsed - GitHub maps
    ``  /  `` to ``--``); trim leading/trailing hyphens.
    """
    s = text
    s = _TAG_RE.sub("", s)
    s = _MD_LINK_RE.sub(lambda m: m.group(1), s)
    s = s.lower()
    s = s.translate(_STRIP_CHARS)
    s = _NONWORD_RE.sub("", s)
    s = _WS_RE.sub("-", s)
    s = s.strip("-")
    return s


def collect_anchors(text: str) -> set[str]:
    """Return the set of valid anchors (slugs + explicit ids) for a file."""
    anchors: set[str] = set()
    slug_counts: dict[str, int] = {}
    in_fence = False
    fence_marker = ""

    for line in text.split("\n"):
        fence = _FENCE_RE.match(line)
        if fence:
            marker = fence.group(1)[:3]
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif marker == fence_marker:
                in_fence = False
                fence_marker = ""
            continue
        if in_fence:
            continue

        # Explicit anchors anywhere on the line.
        for m in _NAME_ATTR_RE.finditer(line):
            anchors.add(m.group(1).lower())
        for m in _ID_ATTR_RE.finditer(line):
            anchors.add(m.group(1).lower())

        heading = _HEADING_RE.match(line)
        if not heading:
            continue
        heading_text = heading.group(2)

        # Explicit {#custom-id} on a heading.
        custom = _CUSTOM_ID_RE.search(heading_text)
        if custom:
            anchors.add(custom.group(1).lower())
            heading_text = _CUSTOM_ID_RE.sub("", heading_text).strip()

        slug = gh_slug(heading_text)
        if not slug:
            continue
        count = slug_counts.get(slug, 0)
        slug_counts[slug] = count + 1
        anchors.add(slug if count == 0 else f"{slug}-{count}")

    return anchors


_LINE_RANGE_RE = re.compile(r"^L\d+(-L\d+)?$")


def anchor_is_valid(fragment: str, anchors: set[str]) -> bool:
    """Validate ``fragment`` against a file's anchor set (advisory)."""
    if _LINE_RANGE_RE.match(fragment):
        # Line-range anchors (#L10-L20) are a GitHub source-view feature; skip.
        return True
    candidates = {fragment, fragment.lower(), gh_slug(fragment)}
    return bool(candidates & anchors)
