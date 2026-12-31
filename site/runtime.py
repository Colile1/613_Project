# runtime.py : fetches the Python runtime that the public demo serves itself
# Pyodide is about 13 MB, so it is downloaded once per computer (or CI run) and not
# kept in the repository. Every file must match its checksum, or the build stops.

import hashlib
import shutil
import urllib.request
from pathlib import Path

VERSION = "314.0.8"
SOURCE = f"https://cdn.jsdelivr.net/pyodide/v{VERSION}/full/"
CACHE = Path.home() / ".cache" / "fraud-pipeline" / f"pyodide-{VERSION}"
FILES = {
    "pyodide.mjs": "1bb8cc14f9405aaa7cd4e00c12edd0a8539de9cc026618d6ee5a9663f367dc70",
    "pyodide.asm.mjs": "22514b8be6980e28a02c8b1d6387ce8dfe666fc4edf8d547cff5dce29ff4d972",
    "pyodide.asm.wasm": "e14d49ceca9b4a0e274ea918f3a898de2d3880b6e5573a6cfe1a2267ecc70329",
    "python_stdlib.zip": "2bd3394a145bfbbe5bbc9d9d6ab9136abbb986c6fef6c142b3a2962227aa5c28",
    "pyodide-lock.json": "5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010",
}
NOTICE = f"""These files are Pyodide {VERSION}, unchanged, from {SOURCE}
Pyodide is licensed under the Mozilla Public License 2.0 (https://www.mozilla.org/MPL/2.0/).
Its source code is at https://github.com/pyodide/pyodide
python_stdlib.zip is part of Python, under the Python Software Foundation License (https://docs.python.org/3/license.html).
"""


# Pure function: does this file exist with the expected content?
def is_valid(path, checksum):
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == checksum


# Input wrapper: downloads one file unless a valid copy is there. Tries three times.
def fetch(address, target, checksum):
    target.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(3):
        if is_valid(target, checksum):
            return target
        try:
            with urllib.request.urlopen(address, timeout=120) as response:
                target.write_bytes(response.read())
        except OSError as exc:
            print(f"Retrying {target.name}: {exc}")
    if not is_valid(target, checksum):
        raise SystemExit(f"{target.name} could not be downloaded, or it differs from the pinned version. Check the connection and try again.")
    return target


# Output logic: copies the runtime into the site.
def install(folder):
    folder.mkdir()
    for name, checksum in FILES.items():
        shutil.copy(fetch(SOURCE + name, CACHE / name, checksum), folder / name)
    (folder / "NOTICE.txt").write_text(NOTICE, encoding="utf-8")
