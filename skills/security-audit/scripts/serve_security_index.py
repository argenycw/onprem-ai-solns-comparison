#!/usr/bin/env python3
"""Serve a local read-only search endpoint backed by a sqlite-vec index."""

from __future__ import annotations

import argparse
import json
import sqlite3
import struct
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Sequence


def serialize_f32(values: Sequence[float]) -> bytes:
    return struct.pack(f"<{len(values)}f", *values)


def load_vec(db: sqlite3.Connection) -> None:
    try:
        import sqlite_vec  # type: ignore
    except ImportError as exc:
        raise SystemExit("sqlite-vec is required: python -m pip install sqlite-vec") from exc
    db.enable_load_extension(True)
    sqlite_vec.load(db)
    db.enable_load_extension(False)


def embed(url: str, model: str, text: str) -> list[float]:
    request = urllib.request.Request(
        url.rstrip("/") + "/api/embed",
        data=json.dumps({"model": model, "input": [text], "truncate": True}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=600) as response:
        payload = json.load(response)
    return payload["embeddings"][0]


def create_handler(database: Path, ollama_url: str, model: str, default_limit: int):
    class SearchHandler(BaseHTTPRequestHandler):
        def send_json(self, status: int, payload: object) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_json(204, {})

        def do_GET(self) -> None:  # noqa: N802
            if self.path != "/health":
                self.send_json(404, {"error": "Not found"})
                return
            self.send_json(200, {"ok": True, "database": database.name, "model": model})

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/search":
                self.send_json(404, {"error": "Not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(length))
                query = str(payload.get("query", "")).strip()
                limit = max(1, min(int(payload.get("limit", default_limit)), 20))
                if not query:
                    raise ValueError("query is required")
                vector = embed(ollama_url, model, query)
                db = sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True)
                load_vec(db)
                rows = db.execute(
                    """
                    SELECT r.id, r.source_line, r.question, r.answer, v.distance
                    FROM record_vectors AS v
                    JOIN records AS r ON r.id = v.rowid
                    WHERE v.embedding MATCH ? AND k = ?
                    ORDER BY v.distance
                    """,
                    (serialize_f32(vector), limit),
                ).fetchall()
                db.close()
                results = [
                    {"id": row[0], "source_line": row[1], "question": row[2], "answer": row[3], "distance": row[4]}
                    for row in rows
                ]
                self.send_json(200, {"results": results})
            except Exception as exc:  # local diagnostic endpoint
                self.send_json(500, {"error": str(exc)})

        def log_message(self, format: str, *args: object) -> None:
            print(f"{self.address_string()} - {format % args}")

    return SearchHandler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default="data/cybersecurity-knowledge.sqlite")
    parser.add_argument("--model", default="qwen3-embedding:8b")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--limit", type=int, default=4)
    args = parser.parse_args()
    database = Path(args.database).resolve()
    if not database.is_file():
        raise SystemExit(f"Database not found: {database}")
    server = ThreadingHTTPServer((args.host, args.port), create_handler(database, args.ollama_url, args.model, args.limit))
    print(f"Security index ready at http://{args.host}:{args.port}/search")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
