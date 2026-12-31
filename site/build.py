# build.py : packs the in-browser edition into dist/
# Copies ui/static, switches the page to the browser edition, adds a content
# security policy and zips the Python engine with the files it reads.
# Run from the project root:  python site/build.py   (add --serve to try it)

import argparse
import hashlib
import json
import shutil
import sys
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

sys.path.insert(0, str(Path(__file__).resolve().parent))

import runtime  # noqa: E402
from ui.integrations.project_files import FILES  # noqa: E402
from ui.server.http_server import LocalServer  # noqa: E402

DIST = ROOT / "dist"
SITE_URL = "https://colile1.github.io/613_Project/"
PACKAGES = ["ui", "ui/etl", "ui/server", "ui/integrations", "ui/storage", "ui/sqlwh", "ui/browser", "ui/screening"]
DATA = ["simulator/schema.py", "reference_data/card_metadata.json"]
POLICY = ("default-src 'self'; script-src 'self'; worker-src 'self'; style-src 'self' 'unsafe-inline'; "
          "font-src 'self'; manifest-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'none'")
FIXED_DATE = (2026, 1, 1, 0, 0, 0)      # same input, same zip


# Pure function: every file the engine needs, as sorted project-relative paths.
def engine_files():
    code = [p.relative_to(ROOT).as_posix() for package in PACKAGES for p in (ROOT / package).glob("*.py")]
    docs = [path for path, _, _ in FILES.values() if (ROOT / path).exists()]
    return sorted({*code, *DATA, *docs})


# Pure function: index.html for the public site.
def hosted_page(html):
    extra = (f'<meta http-equiv="Content-Security-Policy" content="{POLICY}">\n'
             f'  <meta property="og:title" content="Can you get a stolen card past this pipeline?">\n'
             f'  <meta property="og:description" content="A live card-fraud detection pipeline that runs in your browser.">\n'
             f'  <link rel="manifest" href="manifest.webmanifest">\n  <meta name="theme-color" content="#1f5fae">\n'
             f'  <meta property="og:type" content="website">\n  <meta property="og:url" content="{SITE_URL}">\n'
             f'  <meta property="og:image" content="{SITE_URL}preview.png">\n')
    marker = '<meta name="edition" content="local">'
    if html.count(marker) != 1:
        raise ValueError("index.html must contain the edition marker exactly once")
    return html.replace(marker, '<meta name="edition" content="browser">\n  ' + extra.rstrip())


# Output logic: writes engine.zip.
def write_engine(path):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in engine_files():
            info = zipfile.ZipInfo(name, FIXED_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, (ROOT / name).read_bytes())


# Output logic: writes sw.js with every file of the site and a version that changes when any of them does.
def write_service_worker(dist):
    names = sorted(p.relative_to(dist).as_posix() for p in dist.rglob("*") if p.is_file() and p.name not in (".nojekyll", "preview.png"))
    digest = hashlib.sha256()
    for name in names:
        digest.update(name.encode() + (dist / name).read_bytes())
    script = (ROOT / "site" / "service-worker.js").read_text(encoding="utf-8")
    files = json.dumps(["./"] + names)
    (dist / "sw.js").write_text(script.replace("__VERSION__", digest.hexdigest()[:16]).replace("__FILES__", files), encoding="utf-8")


# Output logic: writes the whole site and returns its folder. Tests skip the runtime, which needs a download.
def build(dist=DIST, with_runtime=True):
    if dist.exists():
        shutil.rmtree(dist)
    shutil.copytree(ROOT / "ui" / "static", dist)
    (dist / "index.html").write_text(hosted_page((dist / "index.html").read_text(encoding="utf-8")), encoding="utf-8")
    (dist / "diagram").mkdir()
    shutil.copy(ROOT / "docs" / "diagrams" / "architecture.svg", dist / "diagram")
    preview = ROOT / "docs" / "images" / "fraud-lab.png"
    if preview.exists():
        shutil.copy(preview, dist / "preview.png")
    (dist / ".nojekyll").touch()
    write_engine(dist / "engine.zip")
    shutil.copy(ROOT / "site" / "manifest.webmanifest", dist)
    if with_runtime:
        runtime.install(dist / "runtime")
    write_service_worker(dist)
    return dist


# Output logic: serves the built site on this computer.
def serve(dist, port):
    SimpleHTTPRequestHandler.log_message = lambda *args: None
    SimpleHTTPRequestHandler.extensions_map.update({".mjs": "text/javascript", ".js": "text/javascript", ".wasm": "application/wasm"})
    print(f"Serving http://127.0.0.1:{port}/  (Ctrl+C to stop)", flush=True)
    LocalServer(("127.0.0.1", port), partial(SimpleHTTPRequestHandler, directory=str(dist))).serve_forever()


def main():
    parser = argparse.ArgumentParser(description="Build the in-browser edition")
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--port", type=int, default=8614)
    options = parser.parse_args()
    dist = build()
    size = sum(p.stat().st_size for p in dist.rglob("*") if p.is_file())
    print(f"{size / 1e6:.1f} MB in {dist}")
    if options.serve:
        serve(dist, options.port)


if __name__ == "__main__":
    main()
