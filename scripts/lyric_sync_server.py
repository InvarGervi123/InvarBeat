"""Loopback-only player for Album Manager's private synchronization session."""

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
from secrets import token_urlsafe
from threading import Thread
from urllib.parse import urlsplit


UI = Path(__file__).with_name("lyric_sync_ui")


def serve_sync(session):
    """Start a per-workspace localhost server and return its URL and close callback."""
    prefix = "/" + token_urlsafe(24) + "/"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def _route(self):
            if self.headers.get("Host") == host and self.path.startswith(prefix):
                return urlsplit(self.path).path[len(prefix):]
            return None

        def _headers(self, status, content_type, length, **extra):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            for name, value in extra.items():
                self.send_header(name.replace("_", "-"), str(value))
            self.end_headers()

        def _json(self, value, status=HTTPStatus.OK):
            body = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf8")
            self._headers(status, "application/json; charset=utf-8", len(body))
            self.wfile.write(body)

        def do_GET(self):
            route = self._route()
            if route == "state":
                self._json(session.state())
            elif route == "audio":
                self._audio()
            elif route in ("", "sync.js", "sync.css"):
                file = UI / (route or "index.html")
                body = file.read_bytes()
                content_type = "text/javascript" if route == "sync.js" else mimetypes.guess_type(file)[0]
                self._headers(HTTPStatus.OK, content_type + "; charset=utf-8", len(body))
                self.wfile.write(body)
            else:
                self.send_error(HTTPStatus.NOT_FOUND)

        def do_HEAD(self):
            if self._route() == "audio":
                self._audio()
            else:
                self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self):
            if self._route() != "state" or self.headers.get("Origin") != http_origin:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 2048 or self.headers.get_content_type() != "application/json":
                    raise ValueError("action")
                message = json.loads(self.rfile.read(length))
                if not isinstance(message, dict):
                    raise ValueError("action")
                data = session.action(message)
            except (ValueError, UnicodeError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            except OSError:
                self._json({"error": "save"}, HTTPStatus.INTERNAL_SERVER_ERROR)
            else:
                self._json(data)

        def _audio(self):
            size = session.audio.stat().st_size
            start, stop, status = 0, size - 1, HTTPStatus.OK
            headers = {"Accept_Ranges": "bytes"}
            if ranges := self.headers.get("Range"):
                match = re.fullmatch(r"bytes=(\d{0,20})-(\d{0,20})", ranges)
                if match and (match[1] or match[2]):
                    if match[1]:
                        start = int(match[1])
                        stop = min(stop, int(match[2])) if match[2] else stop
                    else:
                        start = max(0, size - int(match[2]))
                else:
                    start = size
                if not start <= stop:
                    self._headers(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE, "text/plain", 0,
                                  Content_Range=f"bytes */{size}")
                    return
                status = HTTPStatus.PARTIAL_CONTENT
                headers["Content_Range"] = f"bytes {start}-{stop}/{size}"
            content_type = mimetypes.guess_type(session.audio)[0] or "application/octet-stream"
            if session.audio.suffix.lower() == ".wav":
                content_type = "audio/wav"
            length = stop - start + 1
            self._headers(status, content_type, length, **headers)
            if self.command != "HEAD":
                try:
                    with session.audio.open("rb") as file:
                        file.seek(start)
                        remaining = length
                        while remaining and (chunk := file.read(min(65536, remaining))):
                            self.wfile.write(chunk)
                            remaining -= len(chunk)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    host = f"127.0.0.1:{server.server_port}"
    http_origin = "http://" + host
    Thread(target=server.serve_forever, kwargs={"poll_interval": .1}, daemon=True).start()

    def close():
        session.close()
        server.shutdown()
        server.server_close()

    return http_origin + prefix, close
