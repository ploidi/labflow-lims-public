"""Framework-independent API dispatch used by the demo server and tests."""
from .store import LabError

def dispatch(store, method, path, body=None):
    body = {} if body is None else body
    if not isinstance(body, dict):
        raise LabError("Request body must be a JSON object.")
    if method == "GET":
        if path == "/api/dashboard": return store.dashboard()
        if path == "/api/samples": return store.list_samples()
        if path == "/api/assays": return store.list_assays()
        if path == "/api/analyses": return store.list_analyses()
    if method == "POST":
        if path == "/api/samples": return store.create_sample(body)
        if path == "/api/assays": return store.create_assay(body)
        if path == "/api/analyses": return store.import_analysis(body)
    parts = path.strip("/").split("/")
    if method == "PATCH" and len(parts) == 4 and parts[0] == "api" and parts[3] == "status":
        if parts[1] == "samples": return store.sample_status(parts[2], body.get("status"))
        if parts[1] == "assays": return store.assay_status(parts[2], body.get("status"))
    raise LabError("Endpoint not found.", 404)

