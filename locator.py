"""Run python locator.py beside index.html for a local LocatorJS preview."""
import html
import json
import mimetypes
import webbrowser
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = 5178


class Locations(HTMLParser):
    def __init__(self, source, path):
        super().__init__()
        self.lines = source.split("\n")
        self.file = path.as_posix()
        self.expressions = []
        self.edits = []
        self.inside = False
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag == "body":
            self.inside = True
        if not self.inside or tag in ("script", "style"):
            return
        line, offset = self.getpos()
        column = len(self.lines[line - 1][:offset].encode("utf-16-le")) // 2
        pos = dict(line=line, column=column)
        key = html.escape(self.file)
        i = len(self.expressions)
        self.expressions.append(dict(name=tag, loc=dict(start=pos, end=pos),
                                     wrappingComponentId=None))
        marker = (f' data-locatorjs="{key}:{line}:{column}"'
                  f' data-locatorjs-id="{key}::{i}"')
        self.edits.append((line - 1, offset + len(tag) + 1, marker))

    def handle_endtag(self, tag):
        if tag == "body":
            self.inside = False

    def render(self):
        for row, index, text in reversed(self.edits):
            s = self.lines[row]
            self.lines[row] = s[:index] + text + s[index:]
        data = {self.file: dict(projectPath=ROOT.as_posix(), filePath="/index.html",
                                expressions=self.expressions, components=[])}
        payload = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
        script = f"<script>window.__LOCATOR_DATA__={payload};</script>"
        return "\n".join(self.lines).replace("</head>", script + "</head>", 1)


class Preview(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Host") != f"{HOST}:{PORT}":
            return self.send_error(403)
        name = unquote(urlsplit(self.path).path).lstrip("/") or "index.html"
        if "\\" in name or ":" in name or any(p.startswith(".") for p in name.split("/")):
            return self.send_error(404)
        path = (ROOT / name).resolve()
        allowed = name in ("index.html", "resume27.pdf") or name.startswith(
            ("img/", "lib/", "css/", "js/", "fonts/"))
        if not allowed or ROOT not in path.parents or not path.is_file():
            return self.send_error(404)
        if name == "index.html":
            body = Locations(path.read_text(encoding="utf-8"), path).render().encode()
            mime = "text/html; charset=utf-8"
        else:
            body = path.read_bytes()
            mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    with ThreadingHTTPServer((HOST, PORT), Preview) as server:
        url = f"http://{HOST}:{PORT}/"
        print(f"LocatorJS preview at {url} (Ctrl+C to stop)")
        webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
