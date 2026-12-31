# ui/browser - the in-browser edition

Runs the same engine and API functions as the local app, but inside the visitor's browser tab with
[Pyodide](https://pyodide.org) (Python compiled to WebAssembly). There is no server: GitHub Pages only hands out files.

| File | Purpose |
|---|---|
| `engine.py` | Opens the database, seeds the demo session, answers API calls, advances the clock |
| `../static/js/hosted/worker.js` | Web Worker that loads Pyodide and calls `engine.py`, so the page never freezes |
| `../static/js/hosted/client.js` | Page side: start-up screen and the message channel to the worker |
| `../static/js/hosted/offline.js` | Keeps the site for offline use, offers a new version, shows the install button |
| `../../site/build.py` | Packs everything into `dist/` |

Differences from the local app:

- Only `SHARED_GET` / `SHARED_POST` in `ui/server/routes.py` can be called. Endpoints that start processes, write project
  files or reach Azure are refused, and the Azure and Tools pages are hidden.
- WebAssembly has no threads here, so the worker calls `engine.tick()` on a timer instead of a background thread.
- The SQLite file lives in the browser's own storage (IndexedDB) and never leaves the visitor's device.
