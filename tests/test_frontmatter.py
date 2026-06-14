"""Unit tests for frontmatter parsing and fence-skipping."""

from mdkb.anchors import collect_anchors
from mdkb.frontmatter import split_frontmatter


def test_related_inline_list():
    fm = split_frontmatter("---\nrelated: [a.md, b.md]\n---\nbody\n")
    assert [v for v, _ in fm.related] == ["a.md", "b.md"]
    assert fm.body.strip() == "body"


def test_related_block_list():
    text = "---\nrelated:\n  - a.md\n  - b.md  # note\n---\nbody\n"
    fm = split_frontmatter(text)
    values = [v for v, _ in fm.related]
    assert values == ["a.md", "b.md"]
    # block-list line numbers are tracked
    lines = [ln for _, ln in fm.related]
    assert lines == [3, 4]


def test_related_scalar():
    fm = split_frontmatter("---\nrelated: a.md\n---\nbody\n")
    assert [v for v, _ in fm.related] == ["a.md"]


def test_quotes_and_comments_stripped():
    fm = split_frontmatter('---\ntitle: "Hello"  # a comment\n---\nbody\n')
    assert fm.get_scalar("title") == "Hello"


def test_body_start_line_tracked():
    fm = split_frontmatter("---\ntitle: X\n---\n\n# Heading\n")
    # body begins on the line after the closing delimiter (1-based)
    assert fm.body_start_line == 4
    assert fm.present is True


def test_no_frontmatter():
    fm = split_frontmatter("# Just a heading\n\ntext\n")
    assert fm.present is False
    assert fm.related == []
    assert fm.body.startswith("# Just a heading")


def test_fence_skipping_in_anchors():
    text = "# Real Heading\n\n```\n# Not A Heading\n```\n\n## Second\n"
    anchors = collect_anchors(text)
    assert "real-heading" in anchors
    assert "second" in anchors
    assert "not-a-heading" not in anchors


def test_duplicate_heading_slugs():
    text = "# Dup\n\n# Dup\n\n# Dup\n"
    anchors = collect_anchors(text)
    assert {"dup", "dup-1", "dup-2"} <= anchors


def test_custom_id_anchor():
    anchors = collect_anchors("# Heading {#custom-id}\n")
    assert "custom-id" in anchors
