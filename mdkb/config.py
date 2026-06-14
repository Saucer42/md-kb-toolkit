"""Load and validate the ``.mdkb.toml`` config file.

All keys are optional; every section ships working defaults so an unconfigured
knowledge base still does something useful. See Section 7 of the build plan.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_FILENAME = ".mdkb.toml"


@dataclass
class ScopeConfig:
    # Directories (relative to KB root) whose .md files are link SOURCES.
    include: list[str] = field(default_factory=lambda: ["."])
    # Path segments that exclude a directory entirely (never walked).
    exclude_segments: list[str] = field(
        default_factory=lambda: [
            "_archive",
            "raw",
            "drafts",
            ".git",
            ".obsidian",
            "node_modules",
        ]
    )
    # Filenames that are never link SOURCES but ARE valid link TARGETS.
    special_files: list[str] = field(
        default_factory=lambda: ["index.md", "README.md", "CHANGELOG.md"]
    )


@dataclass
class LinksConfig:
    # Validate #fragment against target headings (advisory).
    check_anchors: bool = True
    # Resolution bases tried (in order) for a bare relative target, after the
    # always-first file-relative base. Valid values: "root", "section".
    extra_bases: list[str] = field(default_factory=lambda: ["root"])


@dataclass
class IndexConfig:
    path: str = "index.md"
    # Frontmatter fields surfaced as columns, in order.
    columns: list[str] = field(
        default_factory=lambda: ["title", "category", "last_updated"]
    )
    # Frontmatter field to group rows under; "" = flat.
    group_by: str = "category"


@dataclass
class BacklinksConfig:
    # The H2 whose links are the declared backlinks.
    section_heading: str = "Used By"


@dataclass
class Config:
    scope: ScopeConfig = field(default_factory=ScopeConfig)
    links: LinksConfig = field(default_factory=LinksConfig)
    index: IndexConfig = field(default_factory=IndexConfig)
    backlinks: BacklinksConfig = field(default_factory=BacklinksConfig)


def _coerce_str_list(value: object, key: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ConfigError(f"{key} must be a list of strings")
    return list(value)


class ConfigError(ValueError):
    """Raised when ``.mdkb.toml`` contains an invalid value."""


def load_config(root: Path) -> Config:
    """Load ``.mdkb.toml`` from ``root``; return defaults if absent."""
    config = Config()
    path = root / CONFIG_FILENAME
    if not path.is_file():
        return config

    try:
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    except tomllib.TOMLDecodeError as exc:  # pragma: no cover - thin wrapper
        raise ConfigError(f"could not parse {CONFIG_FILENAME}: {exc}") from exc

    scope = data.get("scope", {})
    if "include" in scope:
        config.scope.include = _coerce_str_list(scope["include"], "scope.include")
    if "exclude_segments" in scope:
        config.scope.exclude_segments = _coerce_str_list(
            scope["exclude_segments"], "scope.exclude_segments"
        )
    if "special_files" in scope:
        config.scope.special_files = _coerce_str_list(
            scope["special_files"], "scope.special_files"
        )

    links = data.get("links", {})
    if "check_anchors" in links:
        if not isinstance(links["check_anchors"], bool):
            raise ConfigError("links.check_anchors must be a boolean")
        config.links.check_anchors = links["check_anchors"]
    if "extra_bases" in links:
        bases = _coerce_str_list(links["extra_bases"], "links.extra_bases")
        for base in bases:
            if base not in ("root", "section"):
                raise ConfigError(
                    f"links.extra_bases entries must be 'root' or 'section', got {base!r}"
                )
        config.links.extra_bases = bases

    index = data.get("index", {})
    if "path" in index:
        if not isinstance(index["path"], str):
            raise ConfigError("index.path must be a string")
        config.index.path = index["path"]
    if "columns" in index:
        config.index.columns = _coerce_str_list(index["columns"], "index.columns")
    if "group_by" in index:
        if not isinstance(index["group_by"], str):
            raise ConfigError("index.group_by must be a string")
        config.index.group_by = index["group_by"]

    backlinks = data.get("backlinks", {})
    if "section_heading" in backlinks:
        if not isinstance(backlinks["section_heading"], str):
            raise ConfigError("backlinks.section_heading must be a string")
        config.backlinks.section_heading = backlinks["section_heading"]

    return config
