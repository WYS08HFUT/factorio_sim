"""Local, read-only replay library. Run with python3 replay/serve.py."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, unquote
from renderer import HERE, REPLAYS, engine


def recordings():
    return {
        p.stem: p
        for p in sorted(REPLAYS.glob("*.json"))
        if p.is_file() and not p.is_symlink() and not p.name.startswith(".")
    }


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        files = recordings()
        if path == "/":
            body = (HERE / "template.html").read_bytes()
            mime = "text/html"
        elif path in ("/engine.js", "/player.js"):
            body = (
                engine().encode()
                if path == "/engine.js"
                else (HERE / "player.js").read_bytes()
            )
            mime = "text/javascript"
        elif path == "/api/recordings":
            body = json.dumps(list(files)).encode()
            mime = "application/json"
        elif (
            path.startswith("/api/recordings/")
            and path.removeprefix("/api/recordings/") in files
        ):
            try:
                body = files[path.removeprefix("/api/recordings/")].read_bytes()
            except FileNotFoundError:
                return self.send_error(404)
            mime = "application/json"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
        )
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--port", type=int, default=8090)
    with ThreadingHTTPServer(("127.0.0.1", cli.parse_args().port), Handler) as server:
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()
