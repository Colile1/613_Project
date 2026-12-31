# ui/static/fonts

| File | Font | Licence |
|---|---|---|
| `roboto.woff2` | Roboto, Latin letters, weights 400 to 700 | SIL Open Font License 1.1 |
| `roboto-mono.woff2` | Roboto Mono, Latin letters | SIL Open Font License 1.1 |
| `icons.woff2` | Material Symbols Rounded, only the icons in `icons.txt` | Apache License 2.0 |

All three come unchanged from Google Fonts. A new icon must be added to `icons.txt` and to the font: ask Google Fonts for
`Material Symbols Rounded:opsz,wght,FILL,GRAD@24,400,0..1,0` with `icon_names=` set to the list, and save the file it names.
`tests/test_site.py` fails when the app uses an icon that is not in the list.
