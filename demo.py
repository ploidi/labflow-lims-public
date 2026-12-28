"""Local-only dependency-free demo. Uses the same domain service as FastAPI."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from lab.store import Store, LabError
from lab.routes import dispatch
from lab.http_guard import check_host, check_mutation, SECURITY_HEADERS, UI_CSP

ROOT = Path(__file__).resolve().parent
MIME = {"/":("index.html","text/html; charset=utf-8"),"/style.css":("style.css","text/css"),"/app.js":("app.js","text/javascript")}

def serve(database, port, seed):
    store = Store(database)
    store.init()
    if seed and not store.list_samples() and not store.list_analyses():
        store.seed(ROOT/"examples"/"verified_airway_summary.json")
    class Handler(BaseHTTPRequestHandler):
        def send(self, status, data, mime="application/json; charset=utf-8"):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            for key, value in SECURITY_HEADERS.items(): self.send_header(key, value)
            if self.path == "/": self.send_header("Content-Security-Policy", UI_CSP)
            self.end_headers()
            self.wfile.write(data)
        def process(self):
            path = urlsplit(self.path).path
            try:
                check_host(self.headers.get("Host",""))
                if self.command == "GET" and path in MIME:
                    filename, mime = MIME[path]
                    return self.send(200,(ROOT/"web"/filename).read_bytes(),mime)
                body = None
                if self.command in ("POST","PATCH"):
                    length = check_mutation(self.headers)
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                result = dispatch(store,self.command,path,body)
                self.send(201 if self.command=="POST" else 200,json.dumps(result).encode())
            except LabError as e:
                self.send(e.status,json.dumps({"error":str(e)}).encode())
            except (ValueError, UnicodeError):
                self.send(400,b'{"error":"Invalid JSON request"}')
        do_GET=do_POST=do_PATCH=process
    server = ThreadingHTTPServer(("127.0.0.1",port),Handler)
    print(f"LabFlow demo: http://127.0.0.1:{port}",flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--database",default="labflow.sqlite3")
    p.add_argument("--port",type=int,default=8765)
    p.add_argument("--seed",action="store_true")
    a=p.parse_args()
    serve(a.database,a.port,a.seed)
