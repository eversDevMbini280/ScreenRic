"""Faux site de versions sur 127.0.0.1:8000, pour essayer une mise à jour avec le fichier qu'on vient de fabriquer.
/bon sert le fichier tel quel, /abime en change un octet : sa signature ne vaut plus rien."""
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

good = Path(sys.argv[1]).read_bytes()
middle = len(good) // 2
bad = good[:middle] + bytes([good[middle] ^ 255]) + good[middle + 1:]


class Page(BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.send_response(302)
        self.send_header("Location", "http://127.0.0.1:8000/tag/v99.0.0")
        self.end_headers()

    def do_GET(self):
        body = bad if self.path.startswith("/abime/") else good
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


HTTPServer(("127.0.0.1", 8000), Page).serve_forever()
