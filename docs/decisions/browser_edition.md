# Decision record: run the public demo in the visitor's browser

| | |
|---|---|
| **Status** | Accepted, 2026-12-31 |
| **Decision** | Publish a static site on GitHub Pages that runs the existing Python engine in the browser with Pyodide |
| **Affects** | `ui/browser/`, `ui/static/js/hosted/`, `ui/server/routes.py`, `site/build.py`, `.github/workflows/ci.yml` |

## Context

The control centre was written for one person on one computer. It keeps one shared session, runs a background thread, and has endpoints that start processes, write project files and delete Azure resources. The public demo must cost nothing, open without a login, work months from now without maintenance, and be safe to leave online.

## Options

| Option | Monthly cost | First load | Visitors isolated | Main problem |
|---|---|---|---|---|
| Real Azure pipeline | About $0.32 for every hour it runs (`docs/cost_tracking.md`) | Fast | No | Cannot stay on for free |
| Python server on a free host | Free | Slow after idle, because free hosts sleep | Needs new session handling | A public server with process-starting endpoints to lock down and maintain |
| Rewrite the engine in JavaScript | Free | Fast | Yes | Two engines to keep identical |
| **Python in the browser (chosen)** | **Free** | **About 6 MB, once** | **Yes, by design** | Slower than desktop Python |

## Why this one

- The engine uses only the Python standard library, so it runs in WebAssembly unchanged, SQLite included.
- Every API call already went through one small file, `api.js`. The browser edition replaces HTTP with messages to a Web Worker. Pages and engine code are shared.
- There is no server to attack, pay for or wake up. Each visitor has a private copy of the data.

## Consequences

- **No threads.** The worker calls `tick()` twice a second instead of using a background thread.
- **WebAssembly is slower than desktop Python.** Sessions were first capped at 20 000 events. Half of the time went on one slow way of reading dates; with that replaced (1 January 2027) the limit is 40 000, as in the local app, and a full refresh takes about two seconds.
- **Routes are split into two groups.** `SHARED_*` run in both editions. `LOCAL_*` run only on your own computer; the browser engine refuses them, and a test checks every one.
- **SQLite uses an in-memory journal** in the browser, because write-ahead logging needs shared memory. The database file is copied to IndexedDB every 10 seconds and when the tab is hidden, so a crash can lose up to 10 seconds.
- **The site serves everything itself.** The Python runtime first came from the jsDelivr CDN and the fonts from Google. Since 1 January 2027 both are part of the site, so no other server is asked for anything and the page's security policy allows none. `site/runtime.py` downloads a pinned Pyodide version while building and refuses a file whose checksum is wrong. The published site grew to 14 MB; a first visit still downloads about 6 MB, because GitHub Pages compresses the files.
- **It works offline after one visit.** A service worker keeps a copy of every file. A new version waits until the visitor presses Reload, so one visit never mixes two versions.
- **It is not the Azure pipeline.** The demo runs a local mirror of `asa/query.sql`. The site and the README say so.
