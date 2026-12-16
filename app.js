/* ============================================================================
   app.js — Liquid Glass runtime shared by every page.
   ----------------------------------------------------------------------------
   - Renders generated bookmark data (data/*.json written by bookmark_parser.py)
   - One global search: results from index.html are ALWAYS pinned on top,
     followed by folder matches and page results.
   - Favicons always load from the fav/ folder first, with a network fallback.
   ============================================================================ */

(() => {
  "use strict";

  /* ------------------------------ theme ------------------------------ */
  function applyTheme(dark) {
    document.body.classList.toggle("dark-mode", dark);
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", dark ? "#141218" : "#f7f3fa");
    try { localStorage.setItem("theme", dark ? "dark" : "light"); } catch (e) {}
  }

  function initTheme() {
    let dark = false;
    try { dark = localStorage.getItem("theme") === "dark"; } catch (e) {}
    applyTheme(dark);
    const toggle = document.getElementById("theme-toggle");
    if (toggle) {
      toggle.checked = dark;
      toggle.addEventListener("change", () => applyTheme(toggle.checked));
    }
    if (!document.querySelector(".blob")) {
      const b = document.createElement("div");
      b.className = "blob c";
      document.body.appendChild(b);
    }
  }

  /* ---------------------------- favicons ----------------------------- */
  const googleFavicon = (url, sz = 32) => {
    try {
      const host = new URL(url).hostname;
      return `https://www.google.com/s2/favicons?sz=${sz}&domain=${host}`;
    } catch (e) { return ""; }
  };

  /* generic globe placeholder — keeps every cell's text spacing identical
     even when no icon could be found anywhere */
  const FALLBACK_ICON = "data:image/svg+xml;utf8," + encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">' +
    '<circle cx="12" cy="12" r="10" fill="#8a8794"/>' +
    '<path d="M2 12h20M12 2c3 3 3 17 0 20M12 2c-3 3-3 17 0 20" ' +
    'stroke="#f6f3f8" stroke-width="1.4" fill="none"/></svg>');

  function attachFallback(img, url) {
    img.addEventListener("error", () => {
      const candidates = [];
      try {
        const host = new URL(url).hostname;
        // same provider order as the parser's ICON_PROVIDERS (minus the
        // direct-site fetch, which browsers block via mixed-content rules)
        candidates.push(`https://www.google.com/s2/favicons?sz=32&domain=${host}`);
        candidates.push(`https://icons.duckduckgo.com/ip3/${host}.ico`);
        candidates.push(`https://icon.horse/icon/${host}`);
        candidates.push(`https://favicon.im/${host}?larger=true`);
        candidates.push(`https://favicon.yandex.net/favicon/${host}`);
      } catch (e) { /* not a web url */ }
      candidates.push(FALLBACK_ICON);   // placeholder keeps the text spacing
      const next = candidates.find(c => c !== img.src);
      if (next) img.src = next;
      else img.style.display = "none";
    });
  }

  function favImg(link, eager) {
    const img = document.createElement("img");
    img.className = "favicon";
    img.decoding = "async";
    img.alt = "";
    // tree cells load LAZY: bookmarks.html has 6,944 icons — eager loading
    // fires 6,944 file reads/requests at page open (seconds of stall, and a
    // request storm on GitHub Pages). The few search-result cells are eager
    // so icons never pop in while scrolling results.
    if (!eager) img.loading = "lazy";
    if (link.i) {
      img.src = `fav/${link.i}`;              // 1st choice: local fav/ folder
    } else {
      img.src = googleFavicon(link.h, 32);    // fallback: network icon
    }
    attachFallback(img, link.h);
    return img;
  }

  function makeCell(link, badgeText, eager) {
    const a = document.createElement("a");
    a.className = "link-cell";
    a.href = link.h;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.title = link.t || link.h;     // hover shows the name (path can be set later)
    a.appendChild(favImg(link, eager));

    const span = document.createElement("span");
    span.className = "txt";
    span.textContent = link.t || link.h;
    a.appendChild(span);

    if (badgeText) a.appendChild(badgeNode(badgeText, "folder"));
    return a;
  }

  /* --------------------------- data loading -------------------------- */
  /* every loader is SINGLE-FLIGHT (one shared promise): concurrent callers
     (e.g. Promise.all in createCrossSearch) must share one instance, or a
     second call would build a second empty manifest and the search would
     iterate the wrong one. */
  async function fetchJSON(path) {
    const res = await fetch(path, { cache: "no-store" });
    if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
    return res.json();
  }

  /* home links: prefer data/home.json (has local favicons); fall back to
     window.HOME_LINKS from script.js when the data file is not deployed */
  let _homePromise = null;
  function loadHome() {
    if (!_homePromise) {
      _homePromise = (async () => {
        try {
          const j = await fetchJSON("data/home.json");
          if (j && j.links && j.links.length) return j.links;
        } catch (e) { /* not deployed yet */ }
        return (window.HOME_LINKS || []).map(l => ({ t: l.text, h: l.href, i: "" }));
      })();
    }
    return _homePromise;
  }

  const FALLBACK_TITLES = {
    bookmarks: "Brave Bookmarks",
    favorites: "Edge Favorites",
    ungoogled: "Ungoogled Bookmarks",
    "DuckDuckGo": "DuckDuckGo Favorites",
  };

  /* pages manifest: data/pages.json, falling back to the localStorage copy */
  let _pagesPromise = null;
  function loadPages() {
    if (!_pagesPromise) {
      _pagesPromise = (async () => {
        let pages;
        try {
          const manifest = await fetchJSON("data/pages.json");
          pages = manifest.pages || [];
        } catch (e) {
          console.warn("pages.json not found — using cached manifest if any.", e);
          try { pages = JSON.parse(localStorage.getItem("hp-pages") || "[]"); }
          catch (e2) { pages = []; }
        }
        try { localStorage.setItem("hp-pages", JSON.stringify(pages)); } catch (e) {}
        return pages;
      })();
    }
    return _pagesPromise;
  }

  /* ALL page trees — from any page (search is always cross-page):
     1) inline <script id="page-trees"> embedded by the parser in index.html —
        the most reliable source, works on file:// without any request
     2) data/trees.js via a script tag — also works on file:// (fetch blocked)
     3) fetch data/<id>.json — needs a local web server */
  let _treesPromise = null;
  function loadAllTrees() {
    if (!_treesPromise) {
      _treesPromise = (async () => {
        const pages = await loadPages();
        let trees = null;
        const inlineTrees = document.getElementById("page-trees");
        if (inlineTrees) {
          try {
            const inline = JSON.parse(inlineTrees.textContent);
            if (inline && Object.keys(inline).length) trees = inline;
          } catch (e) { /* empty or corrupt — try the other sources */ }
        }
        if (!trees) {
          if (window.PAGE_TREES) trees = window.PAGE_TREES;
          if (!trees) {
            await new Promise(resolve => {
              const s = document.createElement("script");
              s.src = "data/trees.js";
              s.onload = resolve;
              s.onerror = resolve;
              document.head.appendChild(s);
            });
            if (window.PAGE_TREES) trees = window.PAGE_TREES;
          }
        }
        if (!trees) {
          trees = {};
          await Promise.all(pages.map(async p => {
            try { trees[p.id] = (await fetchJSON(`data/${p.id}.json`)).tree; }
            catch (e) { console.warn(p.id, e); }
          }));
        }
        // every generated page must be searchable even when pages.json itself
        // could not be loaded (file:// without cache) — rebuild from the trees
        const known = new Set(pages.map(p => p.id));
        Object.keys(trees).forEach(id => {
          if (!known.has(id)) {
            pages.push({ id, title: FALLBACK_TITLES[id] || id, file: `${id}.html`,
                         links: 0, updated: "", source: "" });
          }
        });
        return trees;
      })();
    }
    return _treesPromise;
  }

  /* prebuilt search indexes for every page */
  let _idxPromise = null;
  function loadAllIndexes() {
    if (!_idxPromise) {
      _idxPromise = (async () => {
        const trees = await loadAllTrees();
        const idx = {};
        Object.entries(trees).forEach(([id, t]) => { idx[id] = buildSearchIndex(t); });
        return idx;
      })();
    }
    return _idxPromise;
  }

  /* --------------------------------------------------------------------
     CROSS-PAGE SEARCH — used by index.html AND every bookmark page, so a
     search always covers the index AND all bookmarks, wherever you are.
     Folder results deep-link to page.html#f=<path> (or #f=<path> when the
     folder lives on the page you are already on).
     hooks: { onEmpty: () => void, onResults: () => void }  (both optional)
     -------------------------------------------------------------------- */
  function createCrossSearch(input, resultsEl, currentId, hooks) {
    let lastQ = "";
    // exposes the internal query state so deep-links can reset it after
    // clearing the input (otherwise re-typing the same query is skipped)
    function resetSearch() { lastQ = ""; }
    const run = debounce(async () => {
      const q = input.value.trim().toLowerCase();
      if (!q) {
        lastQ = "";
        resultsEl.innerHTML = "";
        resultsEl.classList.add("hidden");
        if (hooks && hooks.onEmpty) hooks.onEmpty();
        return;
      }
      if (q === lastQ) return;         // nothing changed — skip the rebuild
      lastQ = q;

      const [pages, idxs, home] =
        await Promise.all([loadPages(), loadAllIndexes(), loadHome()]);

      resultsEl.innerHTML = "";        // clear the previous query's results
      if (hooks && hooks.onResults) hooks.onResults();

      // 1) index.html results — always pinned on top
      const homeHits = home.filter(l =>
        esc(l.t).includes(q) || esc(l.h).includes(q));

      // 2) folder-name matches across all pages
      const folderBlocks = [];
      // 3) link matches per page (kept separate)
      const pageBlocks = [];
      let total = homeHits.length;

      for (const p of pages) {
        const idx = idxs[p.id];
        if (!idx) continue;
        const fmap = folderMatches(idx, q);
        const fmapKeys = new Set([...fmap.keys()]);
        const lhits = textMatches(idx, q).filter(r => !fmapKeys.has(r.link.h + "\u0000" + r.link.t));
        total += fmap.size + lhits.length;

        if (fmap.size) {
          const grid = document.createElement("div");
          grid.className = "link-grid";
          // cap the first paint, then "Show all N" loads the rest in chunks —
          // rendering 10k cells at once froze the browser
          const rows = [...fmap.values()];
          appendCellsLazy(grid, rows, r => `${r.folderPath || "folder"} — ${r.link.t || r.link.h}`, 120);
          // remember the first matched folder so the header deep-links there
          folderBlocks.push({ page: p, grid, count: fmap.size, firstPath: rows[0].folderPath || "" });
        }

        if (lhits.length) {
          const grid = document.createElement("div");
          grid.className = "link-grid";
          const shown = appendCells(grid, lhits,
            r => `${r.folderPath || r.folderName} — ${r.link.t || r.link.h}`, 60);
          const more = (lhits.length > shown && p.id !== currentId) ? p : null;
          pageBlocks.push({ page: p, grid, count: lhits.length, more });
        }
      }

      resultsEl.classList.remove("hidden");
      resultsEl.appendChild(resultsHeader(total, ""));

      const homeBlock = document.createElement("div");
      homeBlock.className = "home-block";
      if (homeHits.length) {
        const grid = document.createElement("div");
        grid.className = "link-grid";
        homeHits.forEach(l => grid.appendChild(makeCell(l, "", true)));
        homeBlock.appendChild(grid);
      }
      if (homeHits.length) resultsEl.appendChild(homeBlock);

      // text (link-name/href) matches first — the default — then folder matches
      pageBlocks.forEach(pb => {
        const block = document.createElement("div");
        block.appendChild(badgeNode(pb.page.title, "page"));
        block.appendChild(pb.grid);
        if (pb.more) {
          block.insertAdjacentHTML("beforeend",
            `<a class='result-badge page' href='${pb.more.id}.html'>Open ${pb.more.title} — ${pb.count} matches</a>`);
        }
        resultsEl.appendChild(block);
      });

      folderBlocks.forEach(fb => {
        const block = document.createElement("div");
        // one single link: header + count together, deep-linking to the folder
        const folderHref = `${fb.page.id}.html#f=${encodeURIComponent(fb.firstPath)}`;
        block.appendChild(Object.assign(document.createElement("a"), {
          className: "result-badge folder",
          textContent: `FOLDER MATCHES · ${fb.page.title} — ${fb.count}`,
          href: folderHref,
          title: `Open “${fb.firstPath}” in ${fb.page.title}`
        }));
        block.appendChild(fb.grid);
        resultsEl.appendChild(block);
      });

      if (!total) {
        resultsEl.innerHTML = "";
        resultsEl.appendChild(resultsHeader(0, ""));
      }

      // The search bar is sticky, so it can be used from anywhere on a long
      // page. Bring the top of the fresh result list into view right under
      // it — otherwise typing from deep in the tree leaves the results far
      // above the fold. "instant" beats the CSS scroll-behavior: smooth here
      // (smooth scrolling on every keystroke feels laggy and fights debounce).
      resultsEl.scrollIntoView({ block: "start", behavior: "instant" });
    }, 160);
    return { run, reset: resetSearch };
  }

  /* ------------------------- tree rendering -------------------------- */
  async function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try { await navigator.clipboard.writeText(text); return true; } catch (e) { /* fallback below */ }
    }
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    ta.remove();
    return ok;
  }

  let toastEl, toastTimer;
  function showToast(msg) {
    if (!toastEl) {
      toastEl = document.createElement("div");
      toastEl.className = "copy-toast";
      toastEl.setAttribute("role", "status");
      toastEl.setAttribute("aria-live", "polite");
      toastEl.setAttribute("aria-atomic", "true");
      document.body.appendChild(toastEl);
    }
    toastEl.textContent = msg;
    toastEl.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove("show"), 1600);
  }

  function folderHead(name, path, depth = 1) {
    const head = document.createElement("div");
    head.className = "folder-head";
    head.appendChild(Object.assign(document.createElement("span"), {
      textContent: name || "Links"
    }));
    const pathStr = (path || []).filter(Boolean).join(" › ");
    // breadcrumb only on top-level sections; nested threads stay clean
    const crumb = depth === 1 ? pathStr : "";
    if (crumb) {
      head.appendChild(Object.assign(document.createElement("span"), {
        className: "crumb", textContent: crumb
      }));
    }
    // share/copy deep-link for every folder header (hidden until hover/focus)
    if (pathStr) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "copy-link-btn";
      btn.title = "Copy link to this folder";
      btn.setAttribute("aria-label", `Copy link to ${name || "folder"}`);
      btn.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
        + '<path fill="currentColor" d="M3.9 12A3.1 3.1 0 0 1 7 8.9h3V7H7a5 5 0 1 0 0 10h3v-1.9H7A3.1 3.1 0 0 1 3.9 12Zm4.6 1h7v-2h-7v2ZM17 7h-3v1.9h3a3.1 3.1 0 1 1 0 6.2h-3V17h3a5 5 0 1 0 0-10Z"/>'
        + '</svg>';
      btn.addEventListener("click", async (e) => {
        e.preventDefault();
        e.stopPropagation();
        const url = location.href.split("#")[0] + "#f=" + encodeURIComponent(pathStr);
        const ok = await copyText(url);
        btn.classList.toggle("copied", ok);
        btn.title = ok ? "Copied" : "Copy failed";
        showToast(ok ? "Folder link copied" : "Could not copy link");
        clearTimeout(btn._t);
        btn._t = setTimeout(() => {
          btn.classList.remove("copied");
          btn.title = "Copy link to this folder";
          btn.blur(); // hide the icon again after copying
        }, 1400);
      });
      head.appendChild(btn);
    }
    return head;
  }

  /* Recursive folder renderer. depth 1 = top-level glass section, deeper
     folders render as indented reddit-comment-style threads. Each card gets
     a data-path so search results can deep-link to it via #f=<path>. */
  function renderFolder(folder, depth = 1) {
    const nested = depth > 1;
    const card = document.createElement("div");
    card.className = "folder-card" + (nested ? " nested" : " glass hoverable");

    const pathStr = (folder.path || []).filter(Boolean).join(" › ");
    if (pathStr) {
      card.dataset.path = pathStr;
      card.id = "f-" + md5ish(pathStr);
    }

    if (folder.name) card.appendChild(folderHead(folder.name, folder.path, depth));

    if (folder.links.length) {
      const grid = document.createElement("div");
      grid.className = "link-grid";
      folder.links.forEach(l => grid.appendChild(makeCell(l)));
      card.appendChild(grid);
    }

    if (folder.children && folder.children.length) {
      const thread = document.createElement("div");
      thread.className = "thread";
      folder.children.forEach(child => thread.appendChild(renderFolder(child, depth + 1)));
      card.appendChild(thread);
    }

    if (!folder.links.length && !folder.children.length) {
      card.appendChild(Object.assign(document.createElement("p"), {
        className: "empty-hint", textContent: "Empty folder"
      }));
    }

    /* realistic height estimate for content-visibility — the fixed 420px
       guess made deep-link landings drift tens of thousands of pixels when
       real card heights replaced the estimates. Rows of 4 ≈ 44px each. */
    const est = estimateHeight(folder);
    card.style.containIntrinsicSize = `auto ${est}px`;
    return card;
  }

  /* rough rendered height of a folder card: header + rows of 4 links +
     nested children, recursively (±20% is plenty — the deep-link pin loop
     corrects the remainder) */
  function estimateHeight(folder) {
    const rows = Math.ceil((folder.links ? folder.links.length : 0) / 4);
    let h = 52 + rows * 44 + 24;               // header + grid + padding
    (folder.children || []).forEach(c => { h += estimateHeight(c) + 10; });
    return Math.max(h, 120);
  }

  /* md5-ish short hash for stable folder anchor ids */
  function md5ish(s) {
    let h = 5381;
    for (let i = 0; i < s.length; i++) h = ((h << 5) + h + s.charCodeAt(i)) >>> 0;
    return h.toString(36);
  }

  const esc = (s) => (s || "").toLowerCase();

  /* (linkMatches/folderMatchSet were replaced by the prebuilt fast search
     index — buildSearchIndex/textMatches/folderMatches above) */

  /* --------------------------------------------------------------------
     FAST SEARCH INDEX — built once per tree, reused for every keystroke.
     Storing the pre-lowercased haystack removes ~40k toLowerCase() calls
     from each keystroke (this was why typing felt slow).
     -------------------------------------------------------------------- */
  const _searchIdx = new WeakMap();
  function buildSearchIndex(tree) {
    if (!tree) return { items: [], folders: [] };
    if (_searchIdx.has(tree)) return _searchIdx.get(tree);
    const items = [];     // { link, folderName, folderPath, hay }
    const folders = [];   // { folderName, folderPath, links }
    const visit = (folder) => {
      const pathStr = (folder.path || []).join(" › ");
      if (folder.links && folder.links.length) {
        folders.push({ folderName: folder.name || "", folderPath: pathStr, links: folder.links });
      }
      (folder.links || []).forEach(l => {
        items.push({
          link: l,
          folderName: folder.name || "",
          folderPath: pathStr,
          hay: ((l.t || "") + "\u0000" + (l.h || "") + "\u0000" +
                (folder.name || "") + "\u0000" + pathStr).toLowerCase()
        });
      });
      (folder.children || []).forEach(visit);
    };
    visit(tree);
    const idx = { items, folders };
    _searchIdx.set(tree, idx);
    return idx;
  }

  function textMatches(idx, q) {
    return idx.items.filter(it => it.hay.includes(q));
  }

  /* folder-name matches -> ALL links inside those folders (deduped) */
  function folderMatches(idx, q) {
    const found = new Map();
    idx.folders.forEach(f => {
      const hay = ((f.folderName || "") + "\u0000" + f.folderPath).toLowerCase();
      if (hay.includes(q)) {
        f.links.forEach(l => found.set(l.h + "\u0000" + l.t, { link: l, folderPath: f.folderPath }));
      }
    });
    return found;
  }

  /* debounce helper — typing shouldn't trigger a search on every keypress */
  function debounce(fn, ms) {
    let t = null;
    return (...args) => {
      clearTimeout(t);
      t = setTimeout(() => fn(...args), ms);
    };
  }

  function appendCells(grid, rows, tipFn, cap) {
    const frag = document.createDocumentFragment();
    const shown = cap ? rows.slice(0, cap) : rows;
    shown.forEach(r => {
      const cell = makeCell(r.link, "", true);
      cell.title = tipFn(r);
      frag.appendChild(cell);
    });
    grid.appendChild(frag);
    return shown.length;
  }

  /* Same as appendCells, but caps the FIRST paint (initialCap cells) and adds
     a "Show all N" button that appends the remaining cells in rAF chunks —
     the UI never freezes, even when a folder match contains 5,000 links. */
  function appendCellsLazy(grid, rows, tipFn, initialCap) {
    const cap = Math.min(initialCap || rows.length, rows.length);
    const frag = document.createDocumentFragment();
    for (let i = 0; i < cap; i++) {
      const cell = makeCell(rows[i].link, "", true);
      cell.title = tipFn(rows[i]);
      frag.appendChild(cell);
    }
    grid.appendChild(frag);
    if (cap >= rows.length) return cap;

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "show-more";
    btn.textContent = `Show all ${rows.length}`;
    let start = cap;
    const CHUNK = 300;
    btn.addEventListener("click", () => {
      btn.disabled = true;
      btn.textContent = `Loading ${rows.length - start} more …`;
      const step = () => {
        const end = Math.min(start + CHUNK, rows.length);
        const f = document.createDocumentFragment();
        for (let i = start; i < end; i++) {
          const cell = makeCell(rows[i].link, "", true);
          cell.title = tipFn(rows[i]);
          f.appendChild(cell);
        }
        grid.appendChild(f);
        start = end;
        if (start < rows.length) {
          btn.textContent = `Loading ${rows.length - start} more …`;
          // setTimeout(0) instead of rAF — rAF is paused in background/hidden
          // tabs, setTimeout keeps loading regardless of visibility
          setTimeout(step, 0);
        } else {
          btn.remove();
        }
      };
      setTimeout(step, 0);
    });
    grid.appendChild(btn);
    return cap;
  }

  /* results header + badge helpers */
  function resultsHeader(n, label) {
    return Object.assign(document.createElement("div"), {
      className: "results-head",
      textContent: n ? `${n} result${n === 1 ? "" : "s"} ${label}` : "No results found"
    });
  }

  function badgeNode(text, kind) {
    return Object.assign(document.createElement("span"), {
      className: `result-badge ${kind}`, textContent: text
    });
  }

  /* --------------------------------------------------------------------
     PAGE MODE (bookmarks / favorites / ungoogled / duckduckgo / …)
     -------------------------------------------------------------------- */
  async function initPage() {
    const pageId = document.body.dataset.page;
    const input = document.getElementById("search-input");
    const resultsEl = document.getElementById("search-results");
    const contentEl = document.getElementById("content");
    if (!pageId || !input || !resultsEl || !contentEl) return;

    let data;
    const inlineNode = document.getElementById("page-data");
    if (inlineNode) {
      try { data = JSON.parse(inlineNode.textContent); }
      catch (e) { console.warn("inline page data unreadable — falling back to fetch"); }
    }
    if (!data) {
      try {
        data = await fetchJSON(`data/${pageId}.json`);
      } catch (e) {
        contentEl.innerHTML = `<p class="empty-hint">Data missing for this page.<br>
          Copy the new bookmark export into the <code>Bk</code> folder, then run
          <code>update.bat</code> (Windows) or <code>update.sh</code> (Linux/macOS).</p>`;
        console.error(e);
        return;
      }
    }
    const tree = data.tree;

    function renderTree() {
      contentEl.innerHTML = "";
      if (tree.links && tree.links.length) {
        const top = {
          name: "Bookmarks bar",
          path: ["Top level"],
          links: tree.links,
          children: []
        };
        contentEl.appendChild(renderFolder(top));
      }
      tree.children.forEach(child => contentEl.appendChild(renderFolder(child)));
    }

    // the shared cross-page search: covers the index AND every bookmark page,
    // whichever page you search from. Folder matches deep-link to their page.
    const search = createCrossSearch(input, resultsEl, pageId, {
      onEmpty: () => renderTree(),
      onResults: () => { contentEl.innerHTML = ""; },   // hide the tree
    });
    input.addEventListener("input", search.run);

    /* deep link: page.html#f=<folder path> scrolls to that folder, landing
       below the sticky search bar (scroll-margin-top handles every size) */
    function applyDeepLink() {
      const m = location.hash.match(/^#f=(.+)$/);
      if (!m) return;
      let path;
      try { path = decodeURIComponent(m[1]); } catch (e) { return; }
      let el = contentEl.querySelector(`[data-path="${CSS.escape(path)}"]`);
      if (!el) {
        // a search replaced the tree with results — restore the tree first
        // (otherwise the folder element doesn't exist and nothing scrolls)
        resultsEl.innerHTML = "";
        resultsEl.classList.add("hidden");
        input.value = "";
        search.reset();                   // let the next search re-run
        renderTree();
        el = contentEl.querySelector(`[data-path="${CSS.escape(path)}"]`);
      }      if (!el) return;
      // instant jump: content-visibility keeps offscreen cards at estimated
      // heights, and "instant" (NOT "auto" — that follows the CSS
      // scroll-behavior:smooth) jumps straight to the real position
      el.scrollIntoView({ block: "start", behavior: "instant" });
      // as nearby cards render, their real heights replace the estimates and
      // the layout shifts — keep the target pinned for ~1.5s (any manual
      // scrolling by the user cancels the correction)
      const want = parseFloat(getComputedStyle(el).scrollMarginTop) || 80;
      let tries = 0, cancelled = false;
      const cancel = () => { cancelled = true; };
      window.addEventListener("wheel", cancel, { once: true, passive: true });
      window.addEventListener("touchstart", cancel, { once: true, passive: true });
      const pin = () => {
        if (cancelled || !el.isConnected) return;   // tree replaced → stop
        const top = el.getBoundingClientRect().top;
        if (Math.abs(top - want) > 2) {
          window.scrollBy({ top: top - want, behavior: "instant" });
        }
        if (++tries < 30) setTimeout(pin, 50);
      };
      setTimeout(pin, 80);
    }
    window.addEventListener("hashchange", applyDeepLink);
    // clicking a #f= link whose hash is ALREADY the location fires no
    // hashchange event — jump manually in that case
    document.addEventListener("click", (e) => {
      const a = e.target.closest && e.target.closest('a[href^="#f="]');
      if (!a) return;
      if (location.hash === a.getAttribute("href")) {
        e.preventDefault();
        applyDeepLink();
      }
    });

    renderTree();
    applyDeepLink();
  }

  /* --------------------------------------------------------------------
     INDEX MODE (index.html)
     -------------------------------------------------------------------- */
  async function buildPageIndex() {
    const input = document.getElementById("search-input");
    const resultsEl = document.getElementById("search-results");
    const buttons = document.getElementById("page-buttons");
    const homeContainer = document.getElementById("home-links");
    if (!input || !resultsEl) return;

    const pages = await loadPages();

    if (buttons) {
      buttons.innerHTML = "";
      pages.forEach(p => {
        const btn = document.createElement("a");
        btn.className = "action-btn";
        btn.href = `${p.id}.html`;
        btn.title = `${p.links} links`;
        btn.appendChild(badgeNode(p.links, "page"));
        btn.appendChild(document.createTextNode(p.title));
        buttons.appendChild(btn);
      });
    }

    const home = await loadHome();

    // every home link, like the original index page
    if (homeContainer && home.length) {
      const grid = document.createElement("div");
      grid.className = "link-grid";
      home.forEach(l => grid.appendChild(makeCell(l, "", true)));
      homeContainer.appendChild(grid);
    }

    // the shared cross-page search: index + every bookmark page
    const runIndexSearch = createCrossSearch(input, resultsEl, null, null);
    input.addEventListener("input", runIndexSearch.run);
  }

  /* ------------------------------------------------------------------ */
  /* "/" focuses the page search (reddit/GitHub style shortcut)          */
  document.addEventListener("keydown", (e) => {
    if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey) return;
    const t = e.target;
    if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" ||
              t.tagName === "SELECT" || t.isContentEditable)) return;
    const input = document.getElementById("search-input");
    if (input) {
      e.preventDefault();
      input.scrollIntoView({ block: "center", behavior: "smooth" });
      input.focus();
      input.select();
    }
  });

  document.addEventListener("DOMContentLoaded", () => {
    initTheme();
    if (document.getElementById("index-app")) buildPageIndex();
    else initPage();
  });
})();
