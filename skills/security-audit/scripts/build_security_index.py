#!/usr/bin/env python3
"""Stream a cybersecurity JSONL corpus into SQLite with Ollama embeddings."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import struct
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Iterable, Sequence


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="data/220426-CyberSec-Dataset_escaped.jsonl")
    parser.add_argument("--database", default="data/cybersecurity-knowledge.sqlite")
    parser.add_argument("--model", default="qwen3-embedding:8b")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--limit", type=int, default=0, help="Index at most this many rows; 0 means all")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--embed", choices=("question", "question-answer"), default="question")
    parser.add_argument("--rebuild", action="store_true", help="Delete the existing database first")
    return parser.parse_args()


def load_vec(db: sqlite3.Connection) -> None:
    try:
        import sqlite_vec  # type: ignore
    except ImportError as exc:
        raise SystemExit("sqlite-vec is required: python -m pip install sqlite-vec") from exc
    db.enable_load_extension(True)
    sqlite_vec.load(db)
    db.enable_load_extension(False)


def serialize_f32(values: Sequence[float]) -> bytes:
    return struct.pack(f"<{len(values)}f", *values)


def request_embeddings(url: str, model: str, texts: Sequence[str], timeout: int) -> list[list[float]]:
    endpoint = url.rstrip("/") + "/api/embed"
    body = json.dumps({"model": model, "input": list(texts), "truncate": True}).encode("utf-8")
    request = urllib.request.Request(endpoint, data=body, headers={"Content-Type": "application/json"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.load(response)
            embeddings = payload.get("embeddings") or []
            if len(embeddings) != len(texts):
                raise RuntimeError(f"Ollama returned {len(embeddings)} vectors for {len(texts)} inputs")
            return embeddings
        except (urllib.error.URLError, TimeoutError, RuntimeError) as exc:
            if attempt == 3:
                raise RuntimeError(f"Embedding request failed after four attempts: {exc}") from exc
            time.sleep(2**attempt)
    raise AssertionError("unreachable")


def initialize_database(db: sqlite3.Connection) -> None:
    db.executescript(
        """
        PRAGMA journal_mode=WAL;
        PRAGMA synchronous=NORMAL;
        PRAGMA temp_store=MEMORY;
        CREATE TABLE IF NOT EXISTS metadata (
          key TEXT PRIMARY KEY,
          value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS system_prompts (
          id INTEGER PRIMARY KEY,
          sha256 TEXT NOT NULL UNIQUE,
          content TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS records (
          id INTEGER PRIMARY KEY,
          source_line INTEGER NOT NULL UNIQUE,
          system_prompt_id INTEGER REFERENCES system_prompts(id),
          question TEXT NOT NULL,
          answer TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS rejected_records (
          source_line INTEGER PRIMARY KEY,
          reason TEXT NOT NULL,
          raw_preview TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS records_fts USING fts5(
          question,
          answer,
          content='records',
          content_rowid='id'
        );
        CREATE TRIGGER IF NOT EXISTS records_ai AFTER INSERT ON records BEGIN
          INSERT INTO records_fts(rowid, question, answer) VALUES (new.id, new.question, new.answer);
        END;
        """
    )


def get_metadata(db: sqlite3.Connection, key: str) -> str | None:
    row = db.execute("SELECT value FROM metadata WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def set_metadata(db: sqlite3.Connection, key: str, value: object) -> None:
    db.execute(
        "INSERT INTO metadata(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)),
    )


def ensure_vector_table(db: sqlite3.Connection, dimension: int) -> None:
    existing = get_metadata(db, "embedding_dimension")
    if existing and int(existing) != dimension:
        raise RuntimeError(f"Existing database uses {existing} dimensions; model returned {dimension}")
    if not existing:
        db.execute(f"CREATE VIRTUAL TABLE record_vectors USING vec0(embedding float[{dimension}])")
        set_metadata(db, "embedding_dimension", dimension)


def chunks(items: Iterable[tuple[int, dict]], size: int) -> Iterable[list[tuple[int, dict]]]:
    batch: list[tuple[int, dict]] = []
    for item in items:
        batch.append(item)
        if len(batch) == size:
            yield batch
            batch = []
    if batch:
        yield batch


def iter_records(
    path: Path,
    start_line: int,
    limit: int,
    reject,
) -> Iterable[tuple[int, dict]]:
    emitted = 0
    with path.open("r", encoding="utf-8") as source:
        for line_number, line in enumerate(source, start=1):
            if line_number <= start_line:
                continue
            if limit and emitted >= limit:
                break
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                reject(line_number, f"Invalid JSON: {exc}", line[:500])
                continue
            invalid_fields = [key for key in ("system", "user", "assistant") if not isinstance(record.get(key), str)]
            if invalid_fields:
                reject(
                    line_number,
                    f"Missing or non-string fields: {', '.join(invalid_fields)}",
                    line[:500],
                )
                continue
            emitted += 1
            yield line_number, record


def main() -> int:
    args = parse_args()
    input_path = Path(args.input)
    database_path = Path(args.database)
    if not input_path.is_file():
        raise SystemExit(f"Input file not found: {input_path}")
    if args.rebuild and database_path.exists():
        database_path.unlink()
    database_path.parent.mkdir(parents=True, exist_ok=True)

    db = sqlite3.connect(database_path)
    load_vec(db)
    initialize_database(db)
    previous_model = get_metadata(db, "embedding_model")
    previous_mode = get_metadata(db, "embedding_text")
    if previous_model and previous_model != args.model:
        raise SystemExit(f"Database uses embedding model {previous_model}; use --rebuild to change it")
    if previous_mode and previous_mode != args.embed:
        raise SystemExit(f"Database embeds {previous_mode}; use --rebuild to change it")
    set_metadata(db, "embedding_model", args.model)
    set_metadata(db, "embedding_text", args.embed)
    set_metadata(db, "source_file", input_path.name)
    db.commit()

    last_line = db.execute(
        """
        SELECT MAX(source_line) FROM (
          SELECT source_line FROM records
          UNION ALL
          SELECT source_line FROM rejected_records
        )
        """
    ).fetchone()[0] or 0
    indexed = db.execute("SELECT COUNT(*) FROM records").fetchone()[0]
    rejected = db.execute("SELECT COUNT(*) FROM rejected_records").fetchone()[0]
    started = time.monotonic()
    print(f"Resuming after source line {last_line}; {indexed} records indexed; {rejected} rejected", flush=True)

    def reject(line_number: int, reason: str, preview: str) -> None:
        nonlocal rejected
        with db:
            db.execute(
                "INSERT OR REPLACE INTO rejected_records(source_line, reason, raw_preview) VALUES (?, ?, ?)",
                (line_number, reason, preview),
            )
        rejected += 1
        print(f"Skipped source line {line_number:,}: {reason}", file=sys.stderr, flush=True)

    for batch in chunks(iter_records(input_path, last_line, args.limit, reject), args.batch_size):
        texts = []
        for _, record in batch:
            texts.append(record["user"] if args.embed == "question" else f"Question: {record['user']}\n\nAnswer: {record['assistant']}")
        vectors = request_embeddings(args.ollama_url, args.model, texts, args.timeout)
        if not vectors or not vectors[0]:
            raise RuntimeError("Embedding model returned an empty vector")
        ensure_vector_table(db, len(vectors[0]))

        with db:
            for (line_number, record), vector in zip(batch, vectors):
                digest = hashlib.sha256(record["system"].encode("utf-8")).hexdigest()
                db.execute("INSERT OR IGNORE INTO system_prompts(sha256, content) VALUES (?, ?)", (digest, record["system"]))
                system_id = db.execute("SELECT id FROM system_prompts WHERE sha256 = ?", (digest,)).fetchone()[0]
                cursor = db.execute(
                    "INSERT INTO records(source_line, system_prompt_id, question, answer) VALUES (?, ?, ?, ?)",
                    (line_number, system_id, record["user"], record["assistant"]),
                )
                db.execute("INSERT INTO record_vectors(rowid, embedding) VALUES (?, ?)", (cursor.lastrowid, serialize_f32(vector)))
        indexed += len(batch)
        elapsed = max(time.monotonic() - started, 0.001)
        print(f"Indexed {indexed:,} records ({indexed / elapsed:.2f} records/s); source line {batch[-1][0]:,}", flush=True)

    set_metadata(db, "record_count", indexed)
    set_metadata(db, "rejected_count", rejected)
    db.commit()
    db.close()
    print(f"Complete: {database_path} contains {indexed:,} records; {rejected} source rows rejected")
    return 0


if __name__ == "__main__":
    sys.exit(main())
