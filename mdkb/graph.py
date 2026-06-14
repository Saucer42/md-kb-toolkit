"""Reverse index, orphans, and reciprocity reconciliation (Section 9)."""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

from .config import Config
from .links import BODY_LINK_RE, ScanResult, is_external

_FENCE_RE = re.compile(r"^\s*(```+|~~~+)")
_H2_RE = re.compile(r"^##\s+(.*?)\s*#*\s*$")
_ANY_HEADING_RE = re.compile(r"^#{1,6}\s+")


@dataclass
class Reciprocity:
    # (target, source): T's Used By omits S even though S -> T exists.
    missing: list[tuple[str, str]] = field(default_factory=list)
    # (target, source): T's Used By lists S but no S -> T edge exists.
    stale: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class GraphResult:
    # target -> list of {source, kind, title, annotation}
    reverse: dict[str, list[dict]] = field(default_factory=dict)
    orphans: list[str] = field(default_factory=list)
    reciprocity: Reciprocity = field(default_factory=Reciprocity)


def build_reverse_index(scan: ScanResult) -> dict[str, list[dict]]:
    """target_md -> [{source, kind, title, annotation}], deterministically."""
    reverse: dict[str, list[dict]] = {}
    seen: dict[str, set[tuple]] = {}
    for edge in scan.edges:
        if edge.target == edge.source:
            continue  # self-links are not backlinks
        key = (edge.source, edge.kind, edge.annotation)
        if key in seen.setdefault(edge.target, set()):
            continue  # collapse multiple identical links from the same source
        seen[edge.target].add(key)
        reverse.setdefault(edge.target, []).append(
            {
                "source": edge.source,
                "kind": edge.kind,
                "title": edge.title,
                "annotation": edge.annotation,
            }
        )
    for target in reverse:
        reverse[target].sort(key=lambda e: (e["source"], e["kind"]))
    return reverse


def find_orphans(scan: ScanResult, reverse: dict[str, list[dict]]) -> list[str]:
    """In-scope pages that appear as a source but never as a target."""
    targeted = set(reverse.keys())
    return sorted(rel for rel in scan.sources if rel not in targeted)


def _used_by_targets(
    root: Path, source_rel: str, body: str, section_heading: str, config: Config
) -> set[str]:
    """Resolve the link targets declared under a page's ``## <section>`` H2."""
    from .links import candidate_paths, pick_existing

    targets: set[str] = set()
    in_section = False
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
        h2 = _H2_RE.match(line)
        if h2:
            in_section = h2.group(1).strip().lower() == section_heading.strip().lower()
            continue
        if in_section and _ANY_HEADING_RE.match(line):
            # A new heading of any level ends the section.
            in_section = False
        if not in_section:
            continue
        for m in BODY_LINK_RE.finditer(line):
            raw_target = m.group(3)
            if is_external(raw_target):
                continue
            cands, _frag, _primary = candidate_paths(
                source_rel, raw_target, config.links.extra_bases
            )
            existing = pick_existing(cands, root)
            if existing and existing.endswith(".md"):
                targets.add(existing)
    return targets


def has_used_by_section(body: str, section_heading: str) -> bool:
    for line in body.split("\n"):
        h2 = _H2_RE.match(line)
        if h2 and h2.group(1).strip().lower() == section_heading.strip().lower():
            return True
    return False


def reconcile(
    root: Path, scan: ScanResult, reverse: dict[str, list[dict]], config: Config
) -> Reciprocity:
    """Compute missing and stale backlink findings (both advisory)."""
    section = config.backlinks.section_heading
    declared: dict[str, set[str]] = {}
    has_section: dict[str, bool] = {}
    for rel in scan.sources:
        body = scan.bodies.get(rel, "")
        has_section[rel] = has_used_by_section(body, section)
        declared[rel] = _used_by_targets(root, rel, body, section, config)

    recip = Reciprocity()

    # Missing: S has a related-edge to T, but T's Used By omits S.
    related_edges = {
        (e.source, e.target) for e in scan.edges if e.kind == "related"
    }
    for source, target in sorted(related_edges):
        if source == target:
            continue
        if not has_section.get(target, False):
            continue
        if source not in declared.get(target, set()):
            recip.missing.append((target, source))

    # Stale: T's Used By lists S, but no actual S -> T edge exists.
    actual_edges = {(e.source, e.target) for e in scan.edges}
    for target in sorted(declared):
        for source in sorted(declared[target]):
            if source == target:
                continue
            if (source, target) not in actual_edges:
                recip.stale.append((target, source))

    recip.missing.sort()
    recip.stale.sort()
    return recip


def build_graph(root: Path, scan: ScanResult, config: Config) -> GraphResult:
    reverse = build_reverse_index(scan)
    orphans = find_orphans(scan, reverse)
    reciprocity = reconcile(root, scan, reverse, config)
    return GraphResult(reverse=reverse, orphans=orphans, reciprocity=reciprocity)


def render_used_by_section(
    target: str, entries: list[dict], section_heading: str
) -> str:
    """Render a ``## <section>`` block for a page from its reverse-index entries."""
    lines = [f"## {section_heading}", ""]
    if not entries:
        lines.append("_No internal pages link here yet._")
        lines.append("")
        return "\n".join(lines)
    target_dir = posixpath.dirname(target)
    seen_sources: set[str] = set()
    for entry in entries:
        source = entry["source"]
        if source in seen_sources:
            continue  # one backlink per source page, regardless of link kind
        seen_sources.add(source)
        rel = posixpath.relpath(source, target_dir) if target_dir else source
        title = entry.get("title") or posixpath.basename(source)
        annotation = entry.get("annotation") or ""
        line = f"- [{title}]({rel})"
        if annotation:
            line += f" - {annotation}"
        lines.append(line)
    lines.append("")
    return "\n".join(lines)
