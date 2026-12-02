"""Servidor local de solo el último artefacto correcto. Nunca sirve fuentes ni SQLite."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import mimetypes
from pathlib import Path
from urllib.parse import unquote,urlsplit

from .config import Settings
from .db import Database


def latest(database):
    with database.transaction() as db:
        row=db.execute("SELECT artifact FROM builds WHERE status='SUCCEEDED' ORDER BY id DESC LIMIT 1").fetchone()
        return Path(row[0]).resolve() if row else None


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--port",type=int,default=8765);args=parser.parse_args()
    settings=Settings.from_environment();database=Database(settings.database,settings.admin_username,settings.admin_password,settings.database_url)
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            root=latest(database)
            if not root:self.send_error(503,"No hay una compilacion correcta");return
            path=unquote(urlsplit(self.path).path)
            if path.startswith("/blog-personal/"):path=path[len("/blog-personal"):]
            target=(root/path.lstrip("/")).resolve()
            if not target.is_relative_to(root):self.send_error(403);return
            if target.is_dir():target=target/"index.html"
            if not target.is_file():self.send_error(404);return
            content=target.read_bytes();self.send_response(200)
            self.send_header("Content-Type",mimetypes.guess_type(target)[0] or "application/octet-stream")
            self.send_header("Content-Length",str(len(content)));self.send_header("X-Robots-Tag","noindex, nofollow");self.send_header("X-Content-Type-Options","nosniff");self.end_headers();self.wfile.write(content)
        def log_message(self,*args):pass
    print(f"Salida local: http://127.0.0.1:{args.port}/ (sin despliegue)",flush=True)
    ThreadingHTTPServer(("127.0.0.1",args.port),Handler).serve_forever()


if __name__=="__main__":main()
