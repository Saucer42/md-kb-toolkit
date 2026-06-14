"""argparse dispatch: links | backlinks | index | lint (Section 6).

Exit codes:
  0  clean
  1  hard findings present (broken links; or index drift under --check)
  2  usage error
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .config import ConfigError, load_config


def _add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("path", nargs="?", default=".", help="knowledge-base root")
    p.add_argument("--json", dest="json_out", metavar="OUT", help="write JSON report to OUT")
    p.add_argument(
        "--format",
        choices=["md", "json"],
        default="md",
        help="stdout format (default: md)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mdkb",
        description="Keep a markdown knowledge base structurally healthy.",
    )
    parser.add_argument("--version", action="version", version=f"mdkb {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_links = sub.add_parser("links", help="resolve internal links")
    _add_common(p_links)
    p_links.add_argument(
        "--no-anchors", action="store_true", help="skip anchor validation"
    )

    p_back = sub.add_parser("backlinks", help="reverse index + reciprocity")
    _add_common(p_back)
    p_back.add_argument(
        "--write", action="store_true", help="regenerate each page's Used By section"
    )
    p_back.add_argument(
        "--yes", action="store_true", help="apply --write without confirmation"
    )

    p_index = sub.add_parser("index", help="regenerate the table-of-contents index")
    p_index.add_argument("path", nargs="?", default=".", help="knowledge-base root")
    p_index.add_argument("--write", action="store_true", help="write the new index")
    p_index.add_argument(
        "--check", action="store_true", help="exit non-zero if the index has drifted"
    )

    p_lint = sub.add_parser("lint", help="full structural-health report")
    _add_common(p_lint)

    return parser


def _emit(markdown: str, data: dict, args) -> None:
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    if getattr(args, "format", "md") == "json":
        print(json.dumps(data, indent=2, sort_keys=True))
    else:
        print(markdown, end="")


def _cmd_links(args, config) -> int:
    from .links import STATUS_BROKEN, scan_links
    from .report import links_json, render_links_md

    if args.no_anchors:
        config.links.check_anchors = False
    scan = scan_links(Path(args.path), config)
    _emit(render_links_md(scan), links_json(scan), args)
    broken = any(f.status == STATUS_BROKEN for f in scan.findings)
    return 1 if broken else 0


def _cmd_backlinks(args, config) -> int:
    from .graph import build_graph
    from .links import scan_links
    from .report import backlinks_json, render_backlinks_md

    root = Path(args.path)
    scan = scan_links(root, config)
    graph = build_graph(root, scan, config)

    if args.write:
        return _write_used_by(root, scan, graph, config, args)

    _emit(render_backlinks_md(scan, graph), backlinks_json(scan, graph), args)
    return 0


def _write_used_by(root, scan, graph, config, args) -> int:
    import difflib

    from .graph import render_used_by_section
    from .walk import read_text

    section = config.backlinks.section_heading
    changes: list[tuple[Path, str, str]] = []
    for target in sorted(graph.reverse):
        path = root / target
        if not path.is_file():
            continue
        current = read_text(path)
        block = render_used_by_section(target, graph.reverse[target], section)
        new = _replace_section(current, section, block)
        if new != current:
            changes.append((path, current, new))

    if not changes:
        print("All Used By sections are up to date.")
        return 0

    for path, current, new in changes:
        rel = path.relative_to(root).as_posix() if path.is_relative_to(root) else str(path)
        diff = "".join(
            difflib.unified_diff(
                current.splitlines(keepends=True),
                new.splitlines(keepends=True),
                fromfile=f"a/{rel}",
                tofile=f"b/{rel}",
            )
        )
        print(diff, end="")

    if not args.yes:
        print(
            f"\n{len(changes)} file(s) would change. Re-run with --write --yes to apply.",
            file=sys.stderr,
        )
        return 0

    for path, _current, new in changes:
        path.write_text(new, encoding="utf-8")
    print(f"\nUpdated {len(changes)} file(s).", file=sys.stderr)
    return 0


def _replace_section(current: str, section: str, block: str) -> str:
    import re

    lines = current.split("\n")
    h2_re = re.compile(r"^##\s+(.*?)\s*#*\s*$")
    any_heading = re.compile(r"^#{1,6}\s+")
    start = None
    for i, line in enumerate(lines):
        m = h2_re.match(line)
        if m and m.group(1).strip().lower() == section.strip().lower():
            start = i
            break
    block_lines = block.rstrip("\n").split("\n")
    if start is None:
        sep = "" if current.endswith("\n") or current == "" else "\n"
        prefix = current if current == "" else current.rstrip("\n") + "\n\n"
        return prefix + block.rstrip("\n") + "\n"
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if any_heading.match(lines[j]):
            end = j
            break
    new_lines = lines[:start] + block_lines + [""] + lines[end:]
    return "\n".join(new_lines)


def _cmd_index(args, config) -> int:
    from .index_cmd import regenerate

    root = Path(args.path)
    result = regenerate(root, config)

    if args.check:
        if result.changed:
            print(result.diff(), end="")
            print(
                f"\nIndex drift detected in {config.index.path}.", file=sys.stderr
            )
            return 1
        print("Index is up to date.")
        return 0

    if args.write:
        result.path.write_text(result.generated, encoding="utf-8")
        if result.changed:
            print(f"Wrote {config.index.path}.")
        else:
            print(f"{config.index.path} already up to date.")
        return 0

    if result.changed:
        print(result.diff(), end="")
        print(
            f"\nRun `mdkb index --write` to apply, or `--check` to gate CI.",
            file=sys.stderr,
        )
    else:
        print("Index is up to date.")
    return 0


def _cmd_lint(args, config) -> int:
    from .lint import run_lint

    result = run_lint(Path(args.path), config)
    _emit(result.markdown, result.data, args)
    return 1 if result.hard_findings else 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 2

    root = Path(args.path)
    if not root.exists():
        print(f"error: path does not exist: {args.path}", file=sys.stderr)
        return 2

    try:
        config = load_config(root)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    dispatch = {
        "links": _cmd_links,
        "backlinks": _cmd_backlinks,
        "index": _cmd_index,
        "lint": _cmd_lint,
    }
    return dispatch[args.command](args, config)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
