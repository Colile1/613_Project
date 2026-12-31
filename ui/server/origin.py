# origin.py : rejects requests that did not come from the control centre's own page
# The local API can start processes and delete Azure resources, and any website
# open in the same browser can send requests to 127.0.0.1. Checking Host stops
# DNS rebinding; checking Origin and requiring JSON stops cross-site POSTs.

from urllib.parse import urlparse

LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]"}


# Pure function: host name of a Host header, without the port.
def host_name(host):
    host = (host or "").strip().lower()
    return host.rsplit(":", 1)[0] if host and not host.endswith("]") else host


# Pure function: the reason to refuse a request, or None when it is allowed.
def refusal(method, host, origin=None, content_type=None):
    if host_name(host) not in LOCAL_HOSTS:
        return "This server only answers requests addressed to this computer."
    if origin and (urlparse(origin).scheme != "http" or urlparse(origin).netloc.lower() != host.strip().lower()):
        return "Cross-site requests are not allowed."
    if method == "POST" and (content_type or "").split(";")[0].strip().lower() != "application/json":
        return "POST requests must be application/json."
    return None
