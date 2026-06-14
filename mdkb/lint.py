"""Lint composition: the full structural-health report (Section 11).

Severities:
  [HIGH] broken internal link; orphan page
  [MED]  reciprocity gaps; index drift
  [LOW]  bad-anchor heuristic hits

Exit non-zero only on HARD findings (broken links / index drift).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import Config
from .graph import build_graph
from .index_cmd import regenerate
from .links import STATUS_BAD_ANCHOR, STATUS_BROKEN, scan_links
from .report import _group_by_source


@dataclass
class LintResult:
    markdown: str
    data: dict
    hard_findings: bool  # True -> CI should fail


def run_lint(root: Path, config: Config) -> LintResult:
    scan = scan_links(root, config)
    graph = build_graph(root, scan, config)
    index = regenerate(root, config)

    broken = [f for f in scan.findings if f.status == STATUS_BROKEN]
    bad_anchors = [f for f in scan.findings if f.status == STATUS_BAD_ANCHOR]
    orphans = graph.orphans
    missing = graph.reciprocity.missing
    stale = graph.reciprocity.stale
    drift = index.changed

    hard = bool(broken)

    out: list[str] = []
    out.append("# KB health report")
    out.append("")
    out.append("## Summary")
    out.append("")
    out.append(f"- [HIGH] Broken links: {len(broken)}")
    out.append(f"- [HIGH] Orphan pages: {len(orphans)}")
    out.append(f"- [MED]  Missing backlinks: {len(missing)}")
    out.append(f"- [MED]  Stale backlinks: {len(stale)}")
    out.append(f"- [MED]  Index drift: {'yes' if drift else 'no'}")
    out.append(f"- [LOW]  Bad anchors (advisory): {len(bad_anchors)}")
    out.append("")

    out.append("## [HIGH] Broken links")
    out.append("")
    if not broken:
        out.append("None found.")
    else:
        for source, items in _group_by_source(broken):
            out.append(f"### {source}")
            for f in items:
                note = " (image)" if f.is_image else ""
                out.append(f"- L{f.line}: `{f.raw_target}` [{f.kind}]{note}")
            out.append("")
    out.append("")

    out.append("## [LOW] Bad anchors (advisory)")
    out.append("")
    if not bad_anchors:
        out.append("None found.")
    else:
        for source, items in _group_by_source(bad_anchors):
            out.append(f"### {source}")
            for f in items:
                target = f.resolved or "(self)"
                out.append(f"- L{f.line}: `#{f.fragment}` -> `{target}`")
            out.append("")
    out.append("")

    out.append("## [HIGH] Orphan pages")
    out.append("")
    if not orphans:
        out.append("None found.")
    else:
        for rel in orphans:
            out.append(f"- {rel}")
    out.append("")

    out.append("## [MED] Reciprocity gaps")
    out.append("")
    if not missing and not stale:
        out.append("None found.")
    else:
        for target, source in missing:
            out.append(f"- missing: `{target}` should list `{source}`")
        for target, source in stale:
            out.append(f"- stale: `{target}` lists `{source}` but no link back exists")
    out.append("")

    out.append("## [MED] Index drift")
    out.append("")
    if not drift:
        out.append("Index is up to date.")
    else:
        out.append(f"`{config.index.path}` is out of date. Run `mdkb index --write`.")
    markdown = "\n".join(out).rstrip() + "\n"

    data = {
        "summary": {
            "broken_links": len(broken),
            "orphans": len(orphans),
            "missing_backlinks": len(missing),
            "stale_backlinks": len(stale),
            "index_drift": drift,
            "bad_anchors": len(bad_anchors),
        },
        "hard_findings": hard,
        "broken_links": [
            {
                "source": f.source,
                "line": f.line,
                "raw_target": f.raw_target,
                "kind": f.kind,
                "is_image": f.is_image,
            }
            for f in broken
        ],
        "bad_anchors": [
            {
                "source": f.source,
                "line": f.line,
                "fragment": f.fragment,
                "resolved": f.resolved,
            }
            for f in bad_anchors
        ],
        "orphans": orphans,
        "missing_backlinks": [{"target": t, "source": s} for t, s in missing],
        "stale_backlinks": [{"target": t, "source": s} for t, s in stale],
        "index_drift": drift,
    }

    return LintResult(markdown=markdown, data=data, hard_findings=hard)
