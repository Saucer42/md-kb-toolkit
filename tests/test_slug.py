"""Unit tests for the GitHub slug algorithm (Section 8.7)."""

import pytest

from mdkb.anchors import gh_slug

# Known GitHub renderings. The ``foo / bar`` case pins the no-run-collapse rule.
CASES = [
    ("Hello World", "hello-world"),
    ("Hello, World!", "hello-world"),
    ("C++ Programming", "c-programming"),
    ("foo / bar", "foo--bar"),
    ("  Leading and trailing  ", "leading-and-trailing"),
    ("Section 1.2.3", "section-123"),
    ("Already-Hyphenated", "already-hyphenated"),
    ("`code` heading", "code-heading"),
    ("Q&A", "qa"),
    ("100% sure", "100-sure"),
    ("Heading with [a link](http://x)", "heading-with-a-link"),
    ("Café", "café"),
    ("**Bold** _italic_", "bold-italic"),
]


@pytest.mark.parametrize("text,expected", CASES)
def test_gh_slug(text, expected):
    assert gh_slug(text) == expected
