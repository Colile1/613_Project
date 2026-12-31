# http_server.py : threaded local server with room for a full page load
# The page requests about 45 modules at once; the standard backlog of 5 makes
# Windows refuse some of them, which leaves a blank page.

from http.server import ThreadingHTTPServer


class LocalServer(ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True
