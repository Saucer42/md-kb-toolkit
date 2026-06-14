"""Markdown + JSON renderers shared by all commands (Section 3, 11).

Every command prints a readable markdown report AND can emit ``--json``. The
markdown is deterministic: the only non-deterministic element (a generated-at
stamp) is confined to a header line that diff tooling can ignore.
"""

from __future__ import annotations

from .links import (
    STATUS_BAD_ANCHOR,
    STATUS_BROKEN,
    ScanResult,
)


def _broken_links(scan: ScanResult):
    return [f for f in scan.findings if f.status == STATUS_BROKEN]


def _bad_anchors(scan: ScanResult):
    return [f for f in scan.findings if f.status == STATUS_BAD_ANCHOR]


# --------------------------------------------------------------------------- #
# links command
# --------------------------------------------------------------------------- #
def render_links_md(scan: ScanResult) -> str:
    broken = _broken_links(scan)
    bad_anchors = _bad_anchors(scan)
    out: list[str] = []
    out.append("# Link report")
    out.append("")
    out.append(f"- Pages scanned: {len(scan.sources)}")
    out.append(f"- Internal link edges: {len(scan.edges)}")
    out.append(f"- Broken links: {len(broken)}")
    out.append(f"- Bad anchors (advisory): {len(bad_anchors)}")
    out.append("")

    out.append("## Broken links")
    out.append("")
    if not broken:
        out.append("No broken links found.")
    else:
        for source, items in _group_by_source(broken):
            out.append(f"### {source}")
            for f in items:
                note = []
                if f.is_image:
                    note.append("image")
                if f.escapes_root:
                    note.append("escapes repo root")
                suffix = f" ({', '.join(note)})" if note else ""
                out.append(f"- L{f.line}: `{f.raw_target}` [{f.kind}]{suffix}")
            out.append("")
    out.append("")

    out.append("## Bad anchors (advisory)")
    out.append("")
    out.append(
        "_Heading slugging varies between renderers, so these are advisory only._"
    )
    out.append("")
    if not bad_anchors:
        out.append("No bad anchors found.")
    else:
        for source, items in _group_by_source(bad_anchors):
            out.append(f"### {source}")
            for f in items:
                target = f.resolved or "(self)"
                out.append(
                    f"- L{f.line}: `#{f.fragment}` -> `{target}` [{f.kind}]"
                )
            out.append("")
    return "\n".join(out).rstrip() + "\n"


def links_json(scan: ScanResult) -> dict:
    return {
        "pages_scanned": len(scan.sources),
        "edges": len(scan.edges),
        "broken_links": [_finding_dict(f) for f in _broken_links(scan)],
        "bad_anchors": [_finding_dict(f) for f in _bad_anchors(scan)],
    }


def _finding_dict(f) -> dict:
    return {
        "source": f.source,
        "line": f.line,
        "raw_target": f.raw_target,
        "kind": f.kind,
        "status": f.status,
        "resolved": f.resolved,
        "fragment": f.fragment,
        "is_image": f.is_image,
        "escapes_root": f.escapes_root,
    }


def _group_by_source(findings):
    groups: dict[str, list] = {}
    for f in findings:
        groups.setdefault(f.source, []).append(f)
    for source in sorted(groups):
        yield source, groups[source]


# --------------------------------------------------------------------------- #
# backlinks command
# --------------------------------------------------------------------------- #
def render_backlinks_md(scan: ScanResult, graph) -> str:
    out: list[str] = []
    out.append("# Backlinks report")
    out.append("")
    out.append(f"- Pages with inbound links: {len(graph.reverse)}")
    out.append(f"- Orphan pages: {len(graph.orphans)}")
    out.append(f"- Missing backlinks: {len(graph.reciprocity.missing)}")
    out.append(f"- Stale backlinks: {len(graph.reciprocity.stale)}")
    out.append("")

    out.append("## Reverse index")
    out.append("")
    if not graph.reverse:
        out.append("No internal links found.")
    else:
        for target in sorted(graph.reverse):
            out.append(f"### {target}")
            for e in graph.reverse[target]:
                out.append(f"- {e['source']} [{e['kind']}]")
            out.append("")
    out.append("")

    out.append("## Orphan pages")
    out.append("")
    if not graph.orphans:
        out.append("No orphan pages found.")
    else:
        for rel in graph.orphans:
            out.append(f"- {rel}")
    out.append("")

    out.append("## Missing backlinks (advisory)")
    out.append("")
    if not graph.reciprocity.missing:
        out.append("No missing backlinks found.")
    else:
        for target, source in graph.reciprocity.missing:
            out.append(f"- {target} should list {source}")
    out.append("")

    out.append("## Stale backlinks (advisory)")
    out.append("")
    if not graph.reciprocity.stale:
        out.append("No stale backlinks found.")
    else:
        for target, source in graph.reciprocity.stale:
            out.append(f"- {target} lists {source} but no link back exists")
    return "\n".join(out).rstrip() + "\n"


def backlinks_json(scan: ScanResult, graph) -> dict:
    return {
        "reverse": graph.reverse,
        "orphans": graph.orphans,
        "missing_backlinks": [
            {"target": t, "source": s} for t, s in graph.reciprocity.missing
        ],
        "stale_backlinks": [
            {"target": t, "source": s} for t, s in graph.reciprocity.stale
        ],
    }
