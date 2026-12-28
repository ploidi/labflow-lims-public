"""Shared local-demo HTTP policy; not a substitute for authentication."""
from urllib.parse import urlsplit
from .store import LabError

MAX_BODY = 100_000
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "testserver", "::1"}
SECURITY_HEADERS = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                    "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"}
UI_CSP = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"

def check_host(host):
    try:
        parsed = urlsplit("//" + host)
        if parsed.hostname not in ALLOWED_HOSTS or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
            raise ValueError()
        _ = parsed.port
    except (ValueError, TypeError):
        raise LabError("Untrusted host.", 400)

def check_mutation(headers):
    host = headers.get("host", "")
    origin = headers.get("origin")
    if origin and origin not in ("http://" + host, "https://" + host):
        raise LabError("Cross-origin write rejected.", 403)
    if headers.get("content-type", "").split(";",1)[0].strip().lower() != "application/json":
        raise LabError("Content-Type must be application/json.", 415)
    try:
        length = int(headers.get("content-length", ""))
    except ValueError:
        raise LabError("A valid Content-Length is required.", 411)
    if not 0 <= length <= MAX_BODY:
        raise LabError("Request too large.", 413)
    return length
