# HomePage — Liquid Glass × Material 3

A personal start page with **one global search** (index links pinned on top, then
folder matches, then every bookmark page) and bookmark pages that are **generated
from your browser exports** — you never hand-edit HTML anymore.

| File / folder | What it is |
|---|---|
| `index.html` | Home. Search box + buttons for every bookmark page + quick tiles |
| `bookmarks.html`, `favorites.html`, `ungoogled.html`, `DuckDuckGo.html` | **Auto-generated** page shells (one per bookmark export) |
| `data/*.json` | **Auto-generated** search index & bookmark trees — do not edit |
| `Bk/` | ← **Put your browser bookmark exports here** |
| `fav/` | Site favicon set (`favicon.ico`, `favicon.png`, …) + `fav/icons/` per-site icons |
| `script.js` | The only file you edit manually — the index/home links |
| `styles.css`, `app.js` | Glass UI + runtime (no need to touch) |
| `bookmark_parser.py` | The engine: parses `Bk/` → everything else |
| `setup.bat` / `setup.sh` | One-time setup on a new machine |
| `update.bat` / `update.sh` | Run every time you update bookmarks |
| `CHANGES.md` | Version history (current version: **1.1.0**) |

The project is tracked in git; the `update.*` scripts never commit, so you stay
in control of what gets published.

---

## 1. Setup on any new system (do this once)

**Windows**
1. Install [git](https://git-scm.com) and open this repository:
   ```bat
   git clone https://github.com/YOUR_USER/hp.git
   cd hp
   ```
2. Double-click **`setup.bat`**
   (installs Python via winget if missing, creates folders, generates data)

**Linux / macOS / WSL**
```bash
git clone https://github.com/YOUR_USER/hp.git
cd hp
bash setup.sh
```

That's it — Python standard library only, no pip packages, no build step.

## 2. Update bookmarks (do this again and again)

1. In each browser: **Export bookmarks** — you get a `bookmarks.html`
   (Netscape format) file.
2. **Paste the export straight into the project root folder** (next to
   `index.html`) — any file name works. `update.bat`/`update.sh` automatically
   moves every bookmark export found in the root into `Bk/` and regenerates
   the matching page. (You can also drop exports into `Bk/` yourself:
   Brave → `bookmarks.html`, Edge → `favorites.html`, Ungoogled →
   `ungoogled.html`, DuckDuckGo → `DuckDuckGo.html`.)
3. Run:
   ```
   update.bat     (Windows)
   bash update.sh (Linux/macOS)
   ```
   It re-parses **all** exports, regenerates every page shell with the current
   glass CSS, **rebuilds the search index** (`data/*.json`, `data/trees.js`,
   the trees embedded in `index.html`) and cleans up leftovers: stale
   `data/*.json`, stale generated page shells and unused files in `fav/icons/`
   from removed/renamed bookmark exports are deleted automatically. Each page
   also has its bookmark data embedded, so pages render correctly even when
   opened by double-click (file://). If **no** export is present, the update
   keeps the existing pages and search index untouched (nothing is deleted).
   Favicons are fetched from **seven sources in order** (Google S2 64/128 px,
   DuckDuckGo, icon.horse, favicon.im, Yandex, and finally the site's own
   `/favicon.ico`), with each response validated as a real image — so a
   blocked or flaky service doesn't leave domains icon-less. Domains that
   could never resolve publicly (localhost, intranet names, bare IPs) are
   skipped instead of hammered with requests. Sites still without any icon
   show a neutral globe placeholder that keeps the text spacing uniform, and
   the browser retries the same provider chain at runtime.
4. The script is **local only** — it never touches git. When you're ready to
   publish, push manually:
   ```
   git add -A && git commit -m "Bookmark update" && git push
   ```

Done — after your manual `git push` GitHub Pages deploys the update.

## 3. Adding / editing home-page links (index)

Open `script.js`, add one line inside the list:

```js
{ href: "https://example.com/", text: "Example" },
```

All of these links appear on `index.html` (complete list, with favicons) and the
search on `index.html` (and the home block pinned above everything on every
page) reads them immediately — no re-run needed. Run `update.bat`/`update.sh`
once afterwards so new favicons get downloaded into `fav/icons/`.

## 4. Adding a new browser / device

Simply save any new export file into `Bk/` (any name, e.g. `MyPhone.html`)
and run the update — a matching page `MyPhone.html` is generated automatically and
a button for it appears on the home page. Folder structure, ordering and
duplicate folder names (same name under different parents) are all preserved
exactly — nothing is merged.

## 5. Previewing locally

Everything — including cross-page search — works by double-clicking
`index.html` (data is embedded or loaded via script tags, no server needed).
To preview over HTTP instead:

```bash
python -m http.server 8080    # then open http://localhost:8080
```

## 6. Design notes

- **Liquid Glass**: translucent blurred cards, real specular borders, colour
  blobs behind the glass, spring-motion buttons.
- **Material 3**: indigo seed colour roles, state layers, tonal pills, M3 light/dark
  schemes via the toggle in the top bar (persisted in `localStorage`).
- Everything is centre-aligned on the page; link cells are laid out in the
  original **rows of 4** (2 on tablets, 1 on phones), with favicon + left-
  aligned text in each cell. Nested folders still render as reddit-comment-style
  threads (indented rails per level).
- `index.html` keeps the original header: browser icons (Brave / Edge) on the
  left of the search bar and (Ungoogled / DuckDuckGo) on the right, the marquee
  quote, the search box, and the complete home link table. Every bookmark page
  uses the same icon layout, with the current page highlighted.
- All pages use the **Comic Sans MS** font family and scale with screen size /
  resolution (root `font-size` is clamped to the viewport width).
- Press **`/`** anywhere to jump to the search box, on every page.
- **Results always come to you**: after a search renders, the page jumps to the
  **top of the result list**, just below the sticky search bar — typing while
  scrolled deep into a folder no longer leaves the answers off-screen. The jump
  is instant (no smooth-scroll lag per keystroke), respects
  `prefers-reduced-motion`, and never interferes with folder deep-links.
- **Fast search**: results are computed from a **prebuilt lowercase index**
  (`buildSearchIndex`, built once per tree) and keystrokes are **debounced**
  (160 ms), so typing stays instant even with 10,000+ links. Result grids are
  built through `DocumentFragment`s (one reflow).
- **Fast browsing**: offscreen folder cards are skipped by the renderer
  (`content-visibility: auto` with per-card height estimates), so a page with
  6,944 links only paints what is on screen. Tree favicons load lazily — an
  eager load would fire 6,944 file reads / HTTP requests at page open.
- **No scroll flicker**: backgrounds are not `background-attachment: fixed`,
  glass layers are compositor-isolated (`translateZ(0)`), and search-result
  favicons load eagerly (only ~100 cells) so they never pop in.
- **Accurate folder deep-links**: `page.html#f=<path>` jumps instantly to the
  folder and a short pin loop keeps it fixed below the search bar while the
  surrounding cards settle to their real heights.
- **Security**: every page ships a `Content-Security-Policy` meta tag
  (`script-src 'self'` — no inline scripts, no `onclick=` handlers anywhere),
  `object-src`/`frame-ancestors`/`form-action`/`base-uri` locked down, and
  `referrer: no-referrer`. All external links use `rel="noopener noreferrer"`.
- **Search is always cross-page**: whatever page you're on (home or any
  bookmark page), one search covers the **index AND every bookmark page** —
  home links pinned on top, then text matches per page, then folder matches.
  Every page loads the full tree map (`data/trees.js`) on first search, so no
  page is searched "locally only".
- In the search results, every matched folder's links are available in full:
  the first **120** cells render immediately (typing a single letter can match
  10,000+ folder links — rendering them all at once froze the browser), and a
  **`Show all N`** button loads the rest instantly in the background. The
  header count is always the true total. The order is: index/home links pinned
  on top, then **text matches** (link names/addresses across every page — the
  default), then **folder matches**. The single **`FOLDER MATCHES · <page> —
  N`** link always takes you to that folder — navigating to its page when the
  folder lives elsewhere, or restoring the tree view and jumping when it lives
  on the page you're already on — landing **below the search bar** (never
  hidden behind it, on any screen size). The cycle repeats: land on a folder,
  search again, click another folder — every time.
- Every results block uses the same padding, so Brave / Edge / Ungoogled /
  DuckDuckGo results look identical.
- Favicons live only in `fav/` — the pages reference `fav/icons/<hash>.png`
  paths written into `data/*.json`.

## 7. Design / review tooling

These are **agent skills installed on this machine, not site dependencies** —
the pages remain plain HTML/CSS/JS and still work by double-click, offline:

| Tool | How it was installed | What it is used for |
|---|---|---|
| Impeccable | `npx impeccable install` | mechanical slop detector, UX critique / technical audit |
| UI UX Pro Max | `npm i -g ui-ux-pro-max-cli` + `uipro init --ai opencode --global` | searchable UX rules, palettes, type and design-system guidance |
| Hallmark | installed agent skill | `sloplint` quality floor + rendered-page checks |
| Taste Skill | `npx skills add https://github.com/Leonxlnx/taste-skill --skill design-taste-frontend -g -a opencode -y` | anti-slop frontend review and browser checks |
| REA | installed agent skill + MCP server | reverse-engineering / binary and browser inspection |

Only findings that respect the pinned brief were adopted: a
`prefers-reduced-motion` fallback, `overflow-x: clip`, a visible focus ring on
the theme toggle, a meta description in every generated page, and the
search-results scroll position. Hallmark's generic defaults (swap the font,
drop the glass, remove the M3 palette/gradient) deliberately do **not** apply
here — this design is intentional.

## 8. Deploying (GitHub Pages)

The update scripts are **local only** — they never touch git. After running
one, deploy manually:

```
git add -A && git commit -m "Bookmark update" && git push
```

Make sure Pages is enabled: **Settings → Pages → Source: main branch /root**.
Your site will serve at `https://YOUR_USER.github.io/hp/`.
