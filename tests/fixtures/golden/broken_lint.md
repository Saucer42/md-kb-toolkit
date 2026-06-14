# KB health report

## Summary

- [HIGH] Broken links: 1
- [HIGH] Orphan pages: 1
- [MED]  Missing backlinks: 1
- [MED]  Stale backlinks: 1
- [MED]  Index drift: yes
- [LOW]  Bad anchors (advisory): 1

## [HIGH] Broken links

### docs/page1.md
- L9: `nope.md` [body]


## [LOW] Bad anchors (advisory)

### docs/page1.md
- L10: `#nonexistent` -> `docs/page2.md`


## [HIGH] Orphan pages

- docs/orphan.md

## [MED] Reciprocity gaps

- missing: `docs/page2.md` should list `docs/page1.md`
- stale: `docs/page2.md` lists `docs/page3.md` but no link back exists

## [MED] Index drift

`index.md` is out of date. Run `mdkb index --write`.
