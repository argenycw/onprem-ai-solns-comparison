#!/usr/bin/env python3
"""Export a JSONL slice as Markdown suitable for direct-context demonstrations."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="data/220426-CyberSec-Dataset_escaped.jsonl")
    parser.add_argument("--output", required=True)
    parser.add_argument("--source-rows", type=int, default=1000, help="Number of source lines to inspect")
    parser.add_argument("--entries", type=int, default=32, help="Evenly sampled entries to export")
    parser.add_argument("--max-answer-chars", type=int, default=3500, help="Maximum answer excerpt length")
    parser.add_argument("--full", action="store_true", help="Export every valid row without truncation")
    return parser.parse_args()


def load_records(path: Path, source_rows: int) -> list[tuple[int, str, str]]:
    records: list[tuple[int, str, str]] = []
    with path.open("r", encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            if line_number > source_rows:
                break
            value = json.loads(line)
            question = value.get("user")
            answer = value.get("assistant")
            if isinstance(question, str) and isinstance(answer, str):
                records.append((line_number, question.strip(), answer.strip()))
    return records


def sample_evenly(records: list[tuple[int, str, str]], count: int) -> list[tuple[int, str, str]]:
    if count >= len(records):
        return records
    if count <= 1:
        return records[:1]
    indices = [round(index * (len(records) - 1) / (count - 1)) for index in range(count)]
    return [records[index] for index in indices]


def excerpt(text: str, limit: int) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    candidate = text[:limit]
    boundary = max(candidate.rfind("\n\n"), candidate.rfind(". "))
    if boundary >= int(limit * 0.65):
        candidate = candidate[: boundary + 1]
    return candidate.rstrip() + "\n\n_[Excerpt shortened for the direct-context demo.]_", True


def render(records: list[tuple[int, str, str]], source_rows: int, full: bool, max_answer_chars: int) -> str:
    mode = "complete" if full else "compact, evenly sampled"
    lines = [
        "# Cybersecurity Operations Reference — Demonstration Edition",
        "",
        "> **Demo material only.** This is a synthetic reference compiled from a cybersecurity Q&A dataset. ",
        "> It is not an authoritative standard, policy, legal requirement, or production runbook.",
        "",
        "## How this document was prepared",
        "",
        f"This {mode} export was derived from the first **{source_rows:,} source rows**. It contains ",
        f"**{len(records):,} reference entries** and preserves the source questions and answers for comparison testing.",
        "",
        "Use it in Setup 1 to observe how the base local model answers when the complete uploaded document is injected into its prompt.",
        "",
        "---",
        "",
    ]
    shortened = 0
    for position, (line_number, question, answer) in enumerate(records, 1):
        rendered_answer, was_shortened = (answer, False) if full else excerpt(answer, max_answer_chars)
        shortened += int(was_shortened)
        lines.extend(
            [
                f"## Reference {position}: Source line {line_number}",
                "",
                "### Scenario or question",
                "",
                question,
                "",
                "### Reference guidance",
                "",
                rendered_answer,
                "",
                "---",
                "",
            ]
        )
    if shortened:
        lines.extend([f"_Note: {shortened} long answers were shortened in this compact edition._", ""])
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    input_path = Path(args.input).resolve()
    output_path = Path(args.output).resolve()
    records = load_records(input_path, args.source_rows)
    selected = records if args.full else sample_evenly(records, args.entries)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render(selected, args.source_rows, args.full, args.max_answer_chars), encoding="utf-8")
    print(f"Wrote {len(selected):,} entries to {output_path} ({output_path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
