"""Unit tests for candidate_paths across the five target shapes (Section 8.4)."""

from mdkb.links import candidate_paths

SRC = "docs/guide/a.md"


def test_empty_target_is_in_page_anchor():
    cands, frag, primary = candidate_paths(SRC, "#section", ["root"])
    assert cands == [SRC]
    assert frag == "section"
    assert primary == SRC


def test_root_relative():
    cands, frag, primary = candidate_paths(SRC, "/x/y.md", ["root"])
    assert cands == ["x/y.md"]
    assert primary == "x/y.md"


def test_dot_relative_is_file_relative_only():
    assert candidate_paths(SRC, "./b.md", ["root"])[0] == ["docs/guide/b.md"]
    assert candidate_paths(SRC, "../c.md", ["root"])[0] == ["docs/c.md"]


def test_bare_relative_tries_file_then_root():
    cands, _frag, primary = candidate_paths(SRC, "b.md", ["root"])
    assert cands == ["docs/guide/b.md", "b.md"]
    assert primary == "docs/guide/b.md"


def test_bare_relative_with_section_base():
    cands, _frag, _primary = candidate_paths(SRC, "b.md", ["root", "section"])
    assert cands == ["docs/guide/b.md", "b.md", "docs/b.md"]


def test_fragment_split_and_url_decode():
    cands, frag, _primary = candidate_paths(SRC, "my%20file.md#a-b", ["root"])
    assert cands[0] == "docs/guide/my file.md"
    assert frag == "a-b"


def test_angle_bracket_target():
    cands, _frag, _primary = candidate_paths(SRC, "<spaced name.md>", ["root"])
    assert cands[0] == "docs/guide/spaced name.md"
