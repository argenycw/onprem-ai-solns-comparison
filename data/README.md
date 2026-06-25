# Local data directory

This directory is intentionally kept out of Git except for this README.

Download or generate these files locally when needed:

| File | Purpose | How to create |
| --- | --- | --- |
| `220426-CyberSec-Dataset_escaped.jsonl` | Raw cybersecurity instruction dataset used to build the optional RAG index. | Download the JSONL dataset from `AlicanKiraz0/Cybersecurity-Dataset-Fenrir-v2.1` on Hugging Face. |
| `cybersecurity-knowledge.sqlite` | Local SQLite vector index for Setup 3. | Run `skills/security-audit/scripts/build_security_index.py`. |
| `cybersecurity-knowledge.sqlite-wal` / `cybersecurity-knowledge.sqlite-shm` | SQLite runtime sidecar files. | Created automatically by SQLite when the index is used. |
| `cybersecurity-first-32.md` or similar Markdown exports | Small documents for Setup 1 direct-context demos. | Run `skills/security-audit/scripts/export_direct_context.py`. |

These artifacts can be large, generated, or redistributed from their original source, so they should not be committed to the public repository.
