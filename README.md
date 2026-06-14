# md-kb-toolkit

A small, fast, dependency-free toolkit that keeps a markdown knowledge base
healthy. It resolves every internal link, builds a bidirectional backlink
graph, regenerates the table-of-contents index, and runs a structural health
lint — **deterministically, read-only, and gating every fix on a human.**

Markdown knowledge bases (Obsidian vaults, Docusaurus sites, `docs/` folders,
internal wikis) rot in predictable ways: links break when files move, reference
pages forget who cites them, the hand-maintained index drifts from what's
actually on disk, and orphan pages accumulate. Existing markdown linters check
*style*; this toolkit checks *structural integrity and graph consistency*.

The design philosophy is the selling point: **a deterministic script finds the
problems and prints a human-readable report; a human decides what to fix.** No
magic auto-rewrites. The only commands that write (`index --write` and
`backlinks --write`) show you a diff first and gate on confirmation.

```console
$ mdkb lint docs/
# KB health report

## Summary

- [HIGH] Broken links: 1
- [HIGH] Orphan pages: 1
- [MED]  Missing backlinks: 1
- [MED]  Stale backlinks: 1
- [MED]  Index drift: yes
- [LOW]  Bad anchors (advisory): 1
...
```

## Install

Requires Python 3.11+ (uses the standard-library `tomllib`). No other
dependencies.

```bash
pipx install md-kb-toolkit      # recommended
# or
pip install md-kb-toolkit
```

### Pre-commit hook

```yaml
# .pre-commit-config.yaml
repos:
  - repo: local
    hooks:
      - id: mdkb-lint
        name: mdkb lint
        entry: mdkb lint
        language: system
        pass_filenames: false
```

### GitHub Action

```yaml
# .github/workflows/docs.yml
jobs:
  kb-health:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: saucer42/md-kb-toolkit@v1
        with:
          path: docs
          command: lint
```

## Commands

```
mdkb links     [PATH] [--json OUT] [--format md|json] [--no-anchors]
mdkb backlinks [PATH] [--json OUT] [--write] [--yes]
mdkb index     [PATH] [--write] [--check]
mdkb lint      [PATH] [--json OUT] [--format md|json]
mdkb --version
```

`PATH` defaults to the current directory and is the knowledge-base root.
Exit codes: `0` clean, `1` hard findings (broken links, or index drift under
`--check`), `2` usage error.

### `mdkb links`

Resolves every internal markdown link and every frontmatter `related:` entry
against the filesystem and reports broken links and bad heading anchors. Anchor
checks are advisory because heading slugging varies between renderers; disable
them with `--no-anchors`.

### `mdkb backlinks`

Builds the reverse index (target page → pages that cite it), detects orphan
pages, and reconciles each page's `## Used By` section against the real graph
(missing and stale backlinks). `mdkb backlinks --write` regenerates each
`## Used By` section from the reverse index — it prints a diff and only applies
when you add `--yes`.

### `mdkb index`

Regenerates a table-of-contents from page frontmatter, grouped and columned per
config. By default it prints a unified diff and writes nothing.

- `mdkb index --write` writes the new index.
- `mdkb index --check` exits non-zero if the on-disk index has drifted (a CI
  drift gate).

The generated table lives between `<!-- mdkb:index:start -->` and
`<!-- mdkb:index:end -->` markers, so any hand-written preamble in `index.md` is
preserved across regenerations.

### `mdkb lint`

Composes the resolver and graph into one severity-tagged report (broken links,
bad anchors, orphans, reciprocity gaps, index drift). Exits non-zero only on
hard findings (broken links).

## Configuration (`.mdkb.toml`)

Drop a `.mdkb.toml` at the KB root. Every key is optional; the defaults shown
make an unconfigured vault do something useful.

```toml
[scope]
# Directories (relative to KB root) whose .md files are link SOURCES.
include = ["."]
# Path segments that exclude a directory entirely (never walked).
exclude_segments = ["_archive", "raw", "drafts", ".git", ".obsidian", "node_modules"]
# Filenames that are never link SOURCES but ARE valid link TARGETS.
special_files = ["index.md", "README.md", "CHANGELOG.md"]

[links]
check_anchors = true        # validate #fragment against target headings (advisory)
# Extra resolution bases tried (in order) for a bare relative target, after the
# always-first file-relative base. Valid values: "root", "section".
extra_bases = ["root"]

[index]
path = "index.md"
columns = ["title", "category", "last_updated"]  # frontmatter fields as columns
group_by = "category"       # frontmatter field to group rows under; "" = flat

[backlinks]
section_heading = "Used By"  # the H2 whose links are the declared backlinks
```

## How link resolution works

Transparency here builds trust, so the rules are simple and explicit:

1. **File-relative first, always.** Both body links *and* `related:` entries
   resolve relative to the **source file's directory**, not the KB root.
2. **Dot-relative is file-relative only.** A target starting with `./` or `../`
   has exactly one interpretation: relative to the source file.
3. **Root-relative** targets start with `/` (relative to the KB root).
4. **Bare relative** targets (e.g. `other.md`) try the file-relative candidate
   first, then each base in `[links].extra_bases` — `root` (relative to KB root)
   and `section` (relative to the top-level section directory), in order.
5. The **first candidate that exists on disk** (file *or* directory) wins.
   Candidates that escape the KB root are skipped. A link to a directory is
   valid (many tools link to folders).

External links (`http(s)://`, `mailto:`, `tel:`, `//`, `data:`) are ignored.

## Comparison

| Capability                        | markdown-link-check | **md-kb-toolkit** |
| --------------------------------- | :-----------------: | :---------------: |
| Broken internal links             |          ✅          |         ✅         |
| Heading-anchor validation         |          ⚠️          |    ✅ (advisory)   |
| Frontmatter-aware scope & config  |          ❌          |         ✅         |
| `related:` frontmatter edges      |          ❌          |         ✅         |
| Reverse index / backlinks         |          ❌          |         ✅         |
| Reciprocity (`## Used By`) checks |          ❌          |         ✅         |
| Orphan-page detection             |          ❌          |         ✅         |
| Index regeneration + drift gate   |          ❌          |         ✅         |
| External/HTTP liveness checks     |          ✅          |    ❌ (by design)  |

## Contributing

```bash
git clone https://github.com/saucer42/md-kb-toolkit
cd md-kb-toolkit
pip install -e .
pip install pytest
pytest
```

The fixture KBs under `tests/fixtures/` and their golden reports enforce
determinism: any output change must be reflected in the golden files.

## License

MIT — see [LICENSE](LICENSE).
