"""The link resolver - core algorithm (Section 8).

Both body links AND ``related:`` entries resolve relative to the *source file's
directory*, not the KB root. Dot-relative targets are file-relative only.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

from . import anchors as anchors_mod
from .config import Config
from .frontmatter import split_frontmatter
from .walk import enumerate_sources, read_text

# Section 8.8: optional leading ! (image), link text, target (supporting
# <...> angle-bracket targets), optional title.
BODY_LINK_RE = re.compile(
    r"""(!?)\[([^\]]*)\]\(\s*(<[^>]+>|[^)\s]+)(?:\s+"[^"]*")?\s*\)"""
)
_FENCE_RE = re.compile(r"^\s*(```+|~~~+)")
_EXTERNAL_RE = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//|#)")
_EXTERNAL_SCHEMES = ("http://", "https://", "mailto:", "tel:", "data:")

# Statuses a link can resolve to.
STATUS_OK = "ok"  # resolves to an existing non-md file
STATUS_BROKEN = "broken"
STATUS_EXTERNAL = "external"
STATUS_DIR = "dir"
STATUS_MD = "md"  # resolves to an existing .md file
STATUS_BAD_ANCHOR = "bad_anchor"
STATUS_IN_PAGE = "in_page"  # empty target, pure #fragment into the source itself


@dataclass
class LinkFinding:
    source: str  # KB-relative POSIX path of the page containing the link
    line: int  # 1-based line number in the original file
    raw_target: str  # the link target as written
    kind: str  # "body" or "related"
    status: str
    resolved: str | None = None  # KB-relative target path if it exists
    fragment: str | None = None
    is_image: bool = False
    escapes_root: bool = False
    text: str = ""  # link text (body links)
    annotation: str = ""  # trailing bullet text, for "Used By" generation


@dataclass
class Edge:
    source: str
    target: str  # KB-relative .md target
    kind: str  # "body" or "related"
    title: str = ""
    annotation: str = ""


@dataclass
class ScanResult:
    sources: list[str] = field(default_factory=list)
    findings: list[LinkFinding] = field(default_factory=list)
    edges: list[Edge] = field(default_factory=list)
    titles: dict[str, str] = field(default_factory=dict)
    # body text per source, used by the graph for "Used By" parsing.
    bodies: dict[str, str] = field(default_factory=dict)


def is_external(target: str) -> bool:
    """True if the target is an external/non-filesystem reference (8.6)."""
    t = target.strip()
    if t.startswith("//"):
        return True
    lower = t.lower()
    if any(lower.startswith(s) for s in _EXTERNAL_SCHEMES):
        return True
    # Any URI scheme like "ftp:" counts as external, but a Windows-free bare
    # path with a colon is rare; require a scheme followed by something.
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", t):
        return True
    return False


def candidate_paths(
    source_rel: str, raw_target: str, extra_bases: list[str]
) -> tuple[list[str], str, str]:
    """Resolve a raw target into ordered candidate KB-relative paths (8.4).

    Returns ``(candidates, fragment, primary)`` where ``primary`` is the
    file-relative interpretation (shown when reporting a break).
    """
    decoded = unquote(raw_target.strip())
    if decoded.startswith("<") and decoded.endswith(">"):
        decoded = decoded[1:-1]

    fragment = ""
    if "#" in decoded:
        path_part, fragment = decoded.split("#", 1)
    else:
        path_part = decoded

    source_dir = posixpath.dirname(source_rel)

    # Empty target -> in-page anchor; candidate is the source file itself.
    if path_part == "":
        return [source_rel], fragment, source_rel

    def file_relative() -> str:
        return posixpath.normpath(posixpath.join(source_dir, path_part))

    # Root-relative.
    if path_part.startswith("/"):
        cand = posixpath.normpath(path_part.lstrip("/"))
        return [cand], fragment, cand

    # Dot-relative: unambiguously file-relative.
    if path_part.startswith("./") or path_part.startswith("../"):
        cand = file_relative()
        return [cand], fragment, cand

    # Bare relative: try file-relative first, then each configured extra base.
    primary = file_relative()
    candidates = [primary]
    top_section = source_rel.split("/", 1)[0] if "/" in source_rel else ""
    for base in extra_bases:
        if base == "root":
            candidates.append(posixpath.normpath(path_part))
        elif base == "section":
            if top_section:
                candidates.append(
                    posixpath.normpath(posixpath.join(top_section, path_part))
                )

    # De-dup, preserve order.
    seen: set[str] = set()
    deduped: list[str] = []
    for c in candidates:
        if c not in seen:
            seen.add(c)
            deduped.append(c)
    return deduped, fragment, primary


def _escapes_root(candidate: str) -> bool:
    return candidate == ".." or candidate.startswith("../")


def pick_existing(candidates: list[str], root: Path) -> str | None:
    """First candidate that exists on disk (file or dir) wins; skip escapes."""
    for cand in candidates:
        if _escapes_root(cand):
            continue
        if (root / cand).exists():
            return cand
    return None


def _first_h1(body: str) -> str | None:
    in_fence = False
    fence_marker = ""
    for line in body.split("\n"):
        fence = _FENCE_RE.match(line)
        if fence:
            marker = fence.group(1)[:3]
            if not in_fence:
                in_fence, fence_marker = True, marker
            elif marker == fence_marker:
                in_fence, fence_marker = False, ""
            continue
        if in_fence:
            continue
        m = re.match(r"^#\s+(.*?)\s*#*\s*$", line)
        if m:
            return m.group(1).strip()
    return None


def page_title(rel: str, body: str, fm) -> str:
    """Frontmatter title -> first H1 -> filename stem (Section 10)."""
    title = fm.get_scalar("title")
    if title:
        return title
    h1 = _first_h1(body)
    if h1:
        return h1
    return posixpath.splitext(posixpath.basename(rel))[0]


def scan_links(root: Path, config: Config) -> ScanResult:
    """Scan every in-scope page, producing findings, edges, and titles."""
    sources = enumerate_sources(root, config)
    result = ScanResult(sources=list(sources))
    anchor_cache: dict[str, set[str]] = {}

    parsed: dict[str, tuple] = {}
    for rel in sources:
        text = read_text(root / rel)
        fm = split_frontmatter(text)
        title = page_title(rel, fm.body, fm)
        result.titles[rel] = title
        result.bodies[rel] = fm.body
        parsed[rel] = (text, fm, title)

    def anchors_for(rel: str) -> set[str]:
        if rel not in anchor_cache:
            if rel in parsed:
                anchor_cache[rel] = anchors_mod.collect_anchors(parsed[rel][0])
            else:
                anchor_cache[rel] = anchors_mod.collect_anchors(read_text(root / rel))
        return anchor_cache[rel]

    for rel in sources:
        _text, fm, title = parsed[rel]
        findings: list[LinkFinding] = []

        # --- body links ---
        in_fence = False
        fence_marker = ""
        body_lines = fm.body.split("\n")
        for idx, line in enumerate(body_lines):
            fence = _FENCE_RE.match(line)
            if fence:
                marker = fence.group(1)[:3]
                if not in_fence:
                    in_fence, fence_marker = True, marker
                elif marker == fence_marker:
                    in_fence, fence_marker = False, ""
                continue
            if in_fence:
                continue
            file_line = fm.body_start_line + idx
            bullet = re.match(r"^\s*[-*+]\s+", line)
            for m in BODY_LINK_RE.finditer(line):
                is_image = m.group(1) == "!"
                text = m.group(2)
                raw_target = m.group(3)
                annotation = ""
                if bullet:
                    trailing = line[m.end() :].strip()
                    trailing = re.sub(r"^[\s\-:|,.]+", "", trailing).strip()
                    annotation = trailing
                findings.append(
                    _resolve_one(
                        root,
                        rel,
                        raw_target,
                        "body",
                        file_line,
                        config,
                        anchors_for,
                        is_image=is_image,
                        text=text,
                        annotation=annotation,
                    )
                )

        # --- related: entries ---
        for value, lineno in fm.related:
            findings.append(
                _resolve_one(
                    root, rel, value, "related", lineno, config, anchors_for
                )
            )

        for f in findings:
            result.findings.append(f)
            if f.status in (STATUS_MD, STATUS_BAD_ANCHOR) and f.resolved:
                result.edges.append(
                    Edge(
                        source=rel,
                        target=f.resolved,
                        kind=f.kind,
                        title=title,
                        annotation=f.annotation,
                    )
                )

    result.findings.sort(key=lambda f: (f.source, f.line, f.raw_target))
    result.edges.sort(key=lambda e: (e.target, e.source, e.kind))
    return result


def _resolve_one(
    root: Path,
    source_rel: str,
    raw_target: str,
    kind: str,
    line: int,
    config: Config,
    anchors_for,
    *,
    is_image: bool = False,
    text: str = "",
    annotation: str = "",
) -> LinkFinding:
    if is_external(raw_target):
        return LinkFinding(
            source=source_rel,
            line=line,
            raw_target=raw_target,
            kind=kind,
            status=STATUS_EXTERNAL,
            is_image=is_image,
            text=text,
            annotation=annotation,
        )

    candidates, fragment, primary = candidate_paths(
        source_rel, raw_target, config.links.extra_bases
    )
    fragment = fragment or None

    # Pure in-page anchor (empty path part).
    decoded_path = raw_target.split("#", 1)[0].strip()
    if decoded_path in ("", "<>"):
        status = STATUS_IN_PAGE
        if config.links.check_anchors and fragment:
            if not anchors_mod.anchor_is_valid(fragment, anchors_for(source_rel)):
                status = STATUS_BAD_ANCHOR
        return LinkFinding(
            source=source_rel,
            line=line,
            raw_target=raw_target,
            kind=kind,
            status=status,
            resolved=source_rel,
            fragment=fragment,
            is_image=is_image,
            text=text,
            annotation=annotation,
        )

    existing = pick_existing(candidates, root)
    if existing is None:
        return LinkFinding(
            source=source_rel,
            line=line,
            raw_target=raw_target,
            kind=kind,
            status=STATUS_BROKEN,
            resolved=None,
            fragment=fragment,
            is_image=is_image,
            escapes_root=_escapes_root(primary),
            text=text,
            annotation=annotation,
        )

    abs_target = root / existing
    if abs_target.is_dir():
        status = STATUS_DIR
    elif existing.endswith(".md"):
        status = STATUS_MD
        if config.links.check_anchors and fragment:
            if not anchors_mod.anchor_is_valid(fragment, anchors_for(existing)):
                status = STATUS_BAD_ANCHOR
    else:
        status = STATUS_OK

    return LinkFinding(
        source=source_rel,
        line=line,
        raw_target=raw_target,
        kind=kind,
        status=status,
        resolved=existing,
        fragment=fragment,
        is_image=is_image,
        text=text,
        annotation=annotation,
    )
