from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, FileResponse
from .routes import dispatch
from .http_guard import check_host, check_mutation, SECURITY_HEADERS, UI_CSP
from .store import LabError, Store

store = Store()
WEB = Path(__file__).resolve().parent.parent / "web"

@asynccontextmanager
async def lifespan(app):
    store.init()
    yield

app = FastAPI(title="LabFlow Research LIMS", version="0.2.0", lifespan=lifespan)

@app.middleware("http")
async def local_http_policy(request: Request, call_next):
    try:
        check_host(request.headers.get("host",""))
        if request.method in ("POST","PATCH","PUT","DELETE"):
            check_mutation(request.headers)
        response = await call_next(request)
    except LabError as error:
        response = JSONResponse({"error":str(error)}, status_code=error.status)
    for key, value in SECURITY_HEADERS.items():
        response.headers[key] = value
    if request.url.path == "/":
        response.headers["Content-Security-Policy"] = UI_CSP
    return response

@app.get("/")
def index():
    return FileResponse(WEB / "index.html")

@app.get("/style.css")
def style():
    return FileResponse(WEB / "style.css", media_type="text/css")

@app.get("/app.js")
def script():
    return FileResponse(WEB / "app.js", media_type="text/javascript")

def handle(method, path, body=None):
    try:
        return dispatch(store, method, path, body)
    except LabError as error:
        return JSONResponse({"error":str(error)}, status_code=error.status)

@app.get("/api/dashboard")
def dashboard(): return handle("GET", "/api/dashboard")
@app.get("/api/samples")
def samples(): return handle("GET", "/api/samples")
@app.get("/api/assays")
def assays(): return handle("GET", "/api/assays")
@app.get("/api/analyses")
def analyses(): return handle("GET", "/api/analyses")

@app.post("/api/samples", status_code=201)
def create_sample(body: dict): return handle("POST", "/api/samples", body)
@app.post("/api/assays", status_code=201)
def create_assay(body: dict): return handle("POST", "/api/assays", body)
@app.post("/api/analyses", status_code=201)
def create_analysis(body: dict): return handle("POST", "/api/analyses", body)

@app.patch("/api/samples/{ident}/status")
def sample_status(ident: str, body: dict): return handle("PATCH", f"/api/samples/{ident}/status", body)
@app.patch("/api/assays/{ident}/status")
def assay_status(ident: str, body: dict): return handle("PATCH", f"/api/assays/{ident}/status", body)
