from __future__ import annotations

from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .config import FRONTEND_DIR, GRAPH_PATH, HOST, PORT, STATIC_DIR
from .graph_engine import GraphEngine
from .pipeline_catalog import pipeline_payload


ENGINE = GraphEngine(GRAPH_PATH)


class RouteResilienceHandler(SimpleHTTPRequestHandler):
    server_version = "RouteResilience/1.0"

    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        super().end_headers()

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/health":
                self._send_json({"status": "ok", "graph": str(GRAPH_PATH)})
            elif parsed.path == "/api/graph":
                self._send_json(ENGINE.graph_payload())
            elif parsed.path == "/api/summary":
                self._send_json(ENGINE.summary())
            elif parsed.path == "/api/pipeline":
                self._send_json(pipeline_payload())
            elif parsed.path == "/api/stress-test":
                params = parse_qs(parsed.query)
                steps = int(params.get("steps", ["12"])[0])
                self._send_json(ENGINE.stress_test(steps))
            else:
                self._serve_file(parsed.path)
        except Exception as exc:  # pragma: no cover - response guard
            self._send_json({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/simulate":
                body = self._read_json()
                self._send_json(
                    ENGINE.simulate(
                        disabled_nodes=body.get("disabledNodes", []),
                        source=body.get("source"),
                        target=body.get("target"),
                        speed_kmph=float(body.get("speedKmph", 30)),
                    )
                )
            else:
                self._send_json({"error": "Endpoint not found"}, HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:  # pragma: no cover - response guard
            self._send_json({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def _send_json(self, payload: dict, status: HTTPStatus = HTTPStatus.OK) -> None:
        encoded = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _serve_file(self, request_path: str) -> None:
        if request_path.startswith("/static/"):
            root = STATIC_DIR
            relative = request_path.removeprefix("/static/")
        else:
            root = FRONTEND_DIR
            relative = "index.html" if request_path in {"", "/"} else request_path.lstrip("/")

        candidate = (root / relative).resolve()
        if not self._is_safe_path(root, candidate) or not candidate.exists() or candidate.is_dir():
            candidate = FRONTEND_DIR / "index.html"

        self._send_file(candidate)

    def _send_file(self, path: Path) -> None:
        content = path.read_bytes()
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if path.suffix == ".js":
            content_type = "text/javascript"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "public, max-age=300")
        self.end_headers()
        self.wfile.write(content)

    def _is_safe_path(self, root: Path, candidate: Path) -> bool:
        try:
            candidate.relative_to(root.resolve())
            return True
        except ValueError:
            return False


def run(host: str = HOST, port: int = PORT) -> None:
    mimetypes.add_type("text/css", ".css")
    mimetypes.add_type("text/javascript", ".js")
    server = ThreadingHTTPServer((host, port), RouteResilienceHandler)
    print(f"Route Resilience running at http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    run()

