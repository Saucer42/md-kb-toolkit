"""Golden-file and exit-code tests over the fixture KBs (Section 12)."""

import io
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from mdkb.cli import main

FIXTURES = Path(__file__).parent / "fixtures"
GOLDEN = FIXTURES / "golden"


def run(argv):
    """Run the CLI in-process, returning (exit_code, stdout)."""
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = main(argv)
    return code, buf.getvalue()


def test_clean_lint_exit_zero():
    code, _ = run(["lint", str(FIXTURES / "clean")])
    assert code == 0


def test_broken_lint_exit_one():
    code, _ = run(["lint", str(FIXTURES / "broken")])
    assert code == 1


def test_broken_links_exit_one():
    code, _ = run(["links", str(FIXTURES / "broken")])
    assert code == 1


def test_index_check_clean_passes():
    code, _ = run(["index", "--check", str(FIXTURES / "clean")])
    assert code == 0


def test_index_check_broken_drifts():
    code, _ = run(["index", "--check", str(FIXTURES / "broken")])
    assert code == 1


GOLDEN_CASES = [
    (["lint", str(FIXTURES / "clean")], "clean_lint.md"),
    (["lint", str(FIXTURES / "broken")], "broken_lint.md"),
    (["links", str(FIXTURES / "broken")], "broken_links.md"),
    (["backlinks", str(FIXTURES / "broken")], "broken_backlinks.md"),
    (["lint", str(FIXTURES / "broken"), "--format", "json"], "broken_lint.json"),
    (
        ["backlinks", str(FIXTURES / "broken"), "--format", "json"],
        "broken_backlinks.json",
    ),
]


@pytest.mark.parametrize("argv,golden", GOLDEN_CASES)
def test_golden_output(argv, golden):
    _code, out = run(argv)
    expected = (GOLDEN / golden).read_text(encoding="utf-8")
    assert out == expected


@pytest.mark.parametrize("argv,_golden", GOLDEN_CASES)
def test_output_is_deterministic(argv, _golden):
    _c1, a = run(argv)
    _c2, b = run(argv)
    assert a == b
