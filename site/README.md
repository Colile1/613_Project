# site - builds the public demo

`python site/build.py` packs the app into `dist/`, a folder of static files that any static host can serve.
`python site/build.py --serve` also serves it at http://127.0.0.1:8614 to try it locally.

| File | Purpose |
|---|---|
| `build.py` | Copies the pages, packs the engine, adds the security policy and the list of files to keep offline |
| `runtime.py` | Downloads the pinned Python runtime (Pyodide), checks each file against its SHA-256 and copies it to `dist/runtime`. The download is kept in `~/.cache/fraud-pipeline`, so later builds need no network |
| `service-worker.js` | Template for `dist/sw.js`, which keeps the site on the visitor's device. Its version is a hash of every file |
| `manifest.webmanifest` | Name and icons used when a visitor installs the site |

`dist/engine.zip` holds the Python packages, the card reference data and the documents shown on the Project files page. It is built from an explicit list of files, so `simulator/.env` and
the local database can never end up in it (`tests/test_site.py` checks this).
