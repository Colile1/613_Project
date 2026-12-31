# site - builds the public demo

`python site/build.py` packs the app into `dist/`, a folder of static files that any static host can serve.
`python site/build.py --serve` also serves it at http://127.0.0.1:8614 to try it locally.

`dist/engine.zip` holds the Python packages, the card reference data and the documents shown on the Project files page. It is built from an explicit list of files, so `simulator/.env` and
the local database can never end up in it (`tests/test_site.py` checks this).
