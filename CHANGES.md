# Changelog

All notable changes to this homepage. Versions follow the `VERSION` constant in
`bookmark_parser.py`.

## 1.1.1 - 2026-05-15

### Added
- **Folder share links**: every bookmark folder header now has a small link icon
  (left of the folder name, revealed on hover/focus) that copies a direct deep
  link to that folder (e.g. `favorites.html#f=Favorites%20bar%20%E2%80%BA%20Personal%20%E2%80%BA%20Clothing`).
  A toast confirms copy; the icon hides after copy. Works on top-level and
  nested folder headers and on `file://` pages.

### Changed
- `update.bat`/`update.sh`/`setup.bat`/`setup.sh` refreshed: clearer messaging,
  consistent folder creation, explicit local-only/deploy-manual notes, and
  safer Windows quoting.

## 1.1.0 — 2026-11-23

### Added
- **Search scroll position** — after any cross-page search renders, the page
  jumps to the top of the results, just below the sticky search bar. Works on
  the home page and on every bookmark page, with instant (not smooth) scrolling
  so rapid typing stays responsive (`app.js`, `#search-results`
  `scroll-margin-top` in `styles.css`).
- **Design / review toolchain installed**: Impeccable, UI UX Pro Max, Hallmark,
  Taste Skill and REA. Their non-conflicting findings were applied:
  `prefers-reduced-motion` fallback, `overflow-x: clip` on `html`/`body`, a
  visible focus ring on the theme toggle, and a meta description on every page.
- `setup.bat` / `setup.sh` for one-time setup on a new machine (the README
  referenced them but they were missing).
- `CHANGES.md` and a `VERSION` constant in `bookmark_parser.py`; the parser now
  prints its version on every update run.
- Meta description added to the generated page template, so regenerating pages
  never drops it.

### Changed
- README: documents the installed toolchain, the search-results scroll
  behaviour, versioning and the current favicon pipeline.
- Generator docstring now records that runtime search / scroll-to-results
  belongs to `app.js` and that the shell's meta tags must stay in sync.

### Notes
- Hallmark's generic defaults (replace Comic Sans, remove the glass surfaces /
  M3 palette / gradient hero) were intentionally **not** applied: the existing
  design is a pinned requirement.

## 1.0.0 — 2026-11-12

### Added
- Cross-page search shared by `index.html` and all generated bookmark pages:
  home links pinned first, then link-text matches, then folder matches. Folder
  headers are a single `FOLDER MATCHES · <page> — N` deep-link.
- Folder deep-links (`page.html#f=<path>`) with instant jump and a short pin
  loop so the target lands below the sticky bar, even after searching from the
  same page.
- Local favicon library with runtime fallback to the same provider chain and a
  neutral globe placeholder for the rare unreachable domain.

### Changed
- Search performance: prebuilt lowercase indexes, `WeakMap` caching,
  single-flight loaders, 160 ms debounce, `DocumentFragment` batching and a
  120-cell first-paint cap with a `Show all N` loader.
- Favicon retrieval: seven independent providers (Google S2 64/128, DuckDuckGo,
  icon.horse, favicon.im, Yandex, direct `/favicon.ico`), real-image payload
  validation and local/intranet domain skipping.
- Update scripts are local only — they never run git commands.

### Fixed
- Browser freeze when a one-letter query matched thousands of folder links.
- Search state after navigating to a folder and back; repeat
  search → folder → search → folder cycles.
- Missing icons caused by a blocked Google S2 endpoint — the extended provider
  chain recovered all 356 pending domains.
- Invisible icons (white/transparent PNGs, including the GitHub logo embedded
  in the Brave export): pure-stdlib PNG inspection now rejects them, purges
  stored copies, re-downloads a visible variant and saves SVG responses with
  the correct extension. Full library scan: 0 invisible icons in 8,039 PNGs.
- Scroll flicker from fixed backgrounds and eager tree favicon loads.
