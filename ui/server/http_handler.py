# http_handler.py : HTTP plumbing for the local UI server
# Serves files from ui/static and dispatches /api/* to the functions in routes.py.
# Every request is checked by origin.py first.

import json
import mimetypes
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qsl

from ui.server import origin
from ui.server.routes import GET_ROUTES, POST_ROUTES

STATIC = Path(__file__).resolve().parents[1] / "static"
DIAGRAMS = {"/diagram/architecture.svg": Path(__file__).resolve().parents[2] / "docs" / "diagrams" / "architecture.svg"}


# Pure function: resolves a URL path to a file inside ui/static (None if outside).
def static_path(url_path):
    rel = "index.html" if url_path in ("", "/") else url_path.lstrip("/")
    target = (STATIC / rel).resolve()
    return target if STATIC in target.parents and target.is_file() else None


# Builds a handler class bound to the shared context (session + runner).
def make_handler(ctx):
    class Handler(BaseHTTPRequestHandler):
        # Output logic: writes a JSON response.
        def send_json(self, payload, code=200):
            data = json.dumps(payload, default=str).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        # Output logic: writes a generated file as a download.
        def send_download(self, spec):
            data = spec["body"].encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", spec["type"] + "; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="%s"' % spec["name"])
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        # Output logic: writes a static file.
        def send_file(self, path):
            data = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        # Dispatches one request to a route function, reporting errors as JSON.
        def dispatch(self, routes, args):
            url = urlparse(self.path)
            route = routes.get(url.path)
            if route is None:
                return self.send_json({"error": "not found"}, 404)
            try:
                payload = route(ctx, args(url))
                if isinstance(payload, dict) and "__file__" in payload:
                    return self.send_download(payload["__file__"])
                self.send_json(payload)
            except Exception as exc:  # keep the server alive; show the error in the UI
                self.send_json({"error": "%s: %s" % (type(exc).__name__, exc)}, 500)

        # Refuses requests from other sites; returns True when one was refused.
        def refused(self, method):
            reason = origin.refusal(method, self.headers.get("Host"), self.headers.get("Origin"), self.headers.get("Content-Type"))
            if reason:
                self.close_connection = True
                self.send_json({"error": reason}, 403)
            return bool(reason)

        def do_GET(self):
            if self.refused("GET"):
                return None
            if self.path.startswith("/api/"):
                return self.dispatch(GET_ROUTES, lambda url: dict(parse_qsl(url.query)))
            url_path = urlparse(self.path).path
            if url_path in DIAGRAMS and DIAGRAMS[url_path].exists():
                return self.send_file(DIAGRAMS[url_path])
            path = static_path(url_path)
            return self.send_file(path) if path else self.send_json({"error": "not found"}, 404)

        def do_POST(self):
            if self.refused("POST"):
                return None
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            return self.dispatch(POST_ROUTES, lambda url: json.loads(raw or b"{}"))

        def log_message(self, fmt, *args):
            pass  # keep the console quiet; API calls poll every second

    return Handler
