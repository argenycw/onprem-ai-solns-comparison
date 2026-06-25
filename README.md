# Practical On-Prem AI Solutions Comparison Demo

This project is a browser-based lab for comparing how an on-premises language model behaves when you change the surrounding agent setup.

The project is intentionally local-first. The frontend runs in the browser, model requests are sent to the model host you configure, and chat history, uploaded documents, and vector data stay in browser storage. It is designed as an educational platform for testing practical local AI patterns: direct context, prompt engineering, skills, retrieval-augmented generation, and a separately installed fine-tuned model.

## What you can compare

The application has four experiment tabs. Use the same question in each tab to observe which part of the stack changes the answer.

| Setup | Name | Main question it helps answer |
| --- | --- | --- |
| 1 | Direct documents | What happens when the base model receives the full uploaded document text? |
| 2 | Prompt + skills | How much can behavior improve with stronger instructions and a reusable workflow? |
| 3 | Prompt + skills + RAG | What changes when the model receives retrieved evidence instead of relying on memory? |
| 4 | Fine-tuned model | How does a separately tuned cybersecurity model behave without documents, skills, or RAG? |

## Architecture at a glance

```text
Browser UI (Vite + React)
  |
  |-- Ollama or OpenAI-compatible chat endpoint
  |-- Ollama or OpenAI-compatible embedding endpoint
  |-- optional local SQLite cybersecurity retrieval service
  |
Browser storage
  |-- localStorage: chat history and harness settings
  |-- IndexedDB: uploaded documents, chunks, and vectors
```

There is no application backend for normal chat. The optional SQLite retrieval service is only needed for the larger cybersecurity knowledge index used by Setup 3.

## Prerequisites

- Windows, macOS, or Linux with a recent Node.js runtime.
- Ollama installed and running, or another OpenAI-compatible local inference server (not tested comprehensively).
- Enough disk space for local models and, optionally, the cybersecurity vector database.
- Python 3.10+ if you want to build or serve the optional SQLite RAG index.

### Suggested hardware

The default chat model is a 27B model, so hardware matters.

| Use case | Suggested minimum |
| --- | --- |
| UI only or small models | 16 GB system RAM |
| 7B-14B local models | 16-32 GB RAM or 8-12 GB VRAM |
| 27B local model | 32-64 GB RAM, or a GPU with roughly 20+ GB VRAM depending on quantization |
| 27B model plus embeddings and large RAG index | 64 GB RAM or a dedicated GPU workstation is recommended |

You can run smaller models by changing the model names in the UI. The comparison method still works; only the default presets assume the models below.

## Install the default Ollama models

Start Ollama, then pull the base chat model and embedding model:

```powershell
ollama pull qwen3.6:27b
ollama pull qwen3-embedding:8b
```

Setup 4 expects a separately installed cybersecurity-tuned model named `qwen3.6-27b-cybersecurity`. This repository includes a Modelfile that creates that Ollama model from the base model plus a LoRA-derived GGUF adapter.

Download the GGUF adapter from [`hotdogs/qwen3.6-27b-cybersecurity-lora`](https://huggingface.co/hotdogs/qwen3.6-27b-cybersecurity-lora), then place it here:

```text
models/qwen36-cybersec-lora.gguf
```

The Hugging Face model card lists the adapter as Apache-2.0 licensed and based on `Qwen/Qwen3.6-27B`. The GGUF file is intentionally not committed to this repository; downloaded model artifacts are ignored by `.gitignore`.

After the file is in place, create the local Ollama model:

```powershell
ollama create qwen3.6-27b-cybersecurity -f models/Modelfile
```

The app does inference only. It does not train, merge, or download adapters.

## Run the workbench

Install frontend dependencies:

```powershell
npm install
```

Start the local development server:

```powershell
npm run dev
```

Open:

```text
http://127.0.0.1:5173
```

In the left connection panel, use **Test & discover models** before chatting.

Default endpoints:

| Provider | Default URL |
| --- | --- |
| Ollama | `http://127.0.0.1:11434` |
| OpenAI-compatible | `http://127.0.0.1:8000/v1` |

Because the browser calls the model host directly, that host must allow requests from `http://127.0.0.1:5173`.

## Setup 1: Direct documents

This setup sends the base model your uploaded documents as direct context.

Use it when you want to test whether the model can answer from a known source without adding a skill, retrieval database, or tuned weights.

How to try it:

1. Select **Setup 1: Direct documents**.
2. Confirm the chat model is `qwen3.6:27b`, or choose another local model.
3. Upload a PDF, DOCX, Markdown, text, CSV, JSON, or JSONL file.
4. Ask a question that should be answerable from the document.

What to observe:

- The whole extracted document text is sent into the request.
- This works best for small or medium documents that fit inside the model context window.
- Very large files can exceed the context budget, which is why Setup 3 exists.

## Setup 2: Prompt + skills

This setup uses the same base model but adds stronger system instructions and the `Security Audit Analyst` skill from `skills/security-audit/SKILL.md`.

Use it when you want to isolate the value of prompt engineering and reusable operating procedures.

How to try it:

1. Select **Setup 2: Prompt + skills**.
2. Keep `Security Audit Analyst` enabled.
3. Ask a cybersecurity audit, detection, incident response, or control validation question.
4. Compare the answer with Setup 1 using the same user prompt.

What to observe:

- No uploaded documents or retrieval database are supplied in this setup.
- The skill encourages evidence discipline, scoped assumptions, risk language, and defensive security boundaries.
- Any improvement comes from instructions and workflow, not new external knowledge.

## Setup 3: Prompt + skills + RAG

This setup combines the Setup 2 skill with retrieval-augmented generation.

There are two retrieval sources:

- Uploaded documents indexed in browser storage.
- An optional local SQLite cybersecurity index served by a small Python service.

How to try browser document RAG:

1. Select **Setup 3: Prompt + skills + RAG**.
2. Confirm the embedding model is `qwen3-embedding:8b`.
3. Upload documents in the Documents panel.
4. Index the documents if prompted.
5. Ask a focused question and inspect which chunks were retrieved.

How to try the SQLite cybersecurity index:

1. Build the index from the JSONL corpus.
2. Start the read-only search service.
3. Enable **SQLite cybersecurity index** in Setup 3.
4. Click **Check index service** in the UI.

Download the source dataset from [`AlicanKiraz0/Cybersecurity-Dataset-Fenrir-v2.1`](https://huggingface.co/datasets/AlicanKiraz0/Cybersecurity-Dataset-Fenrir-v2.1). The dataset card lists it as an Apache-2.0 JSONL dataset with 99,870 defensive cybersecurity instruction records. Place the JSONL file at:

```text
data/220426-CyberSec-Dataset_escaped.jsonl
```

If you use a different filename, pass it with `--input` when building the index.

Build the SQLite index:

```powershell
python -m pip install sqlite-vec
python skills/security-audit/scripts/build_security_index.py `
  --input data/220426-CyberSec-Dataset_escaped.jsonl `
  --database data/cybersecurity-knowledge.sqlite `
  --model qwen3-embedding:8b
```

Start the local retrieval service:

```powershell
python skills/security-audit/scripts/serve_security_index.py `
  --database data/cybersecurity-knowledge.sqlite `
  --model qwen3-embedding:8b
```

The default search endpoint is:

```text
http://127.0.0.1:8765/search
```

The service binds to localhost and is intended for local experimentation, not public hosting.

You can also generate smaller Markdown documents from the same dataset for Setup 1 direct-context demonstrations:

```powershell
python skills/security-audit/scripts/export_direct_context.py `
  --input data/220426-CyberSec-Dataset_escaped.jsonl `
  --output data/cybersecurity-first-32.md `
  --source-rows 1000 `
  --entries 32
```

What to observe:

- RAG can keep prompts smaller than full-document injection.
- Retrieved evidence should be cited or labeled by source in the answer.
- Retrieval quality depends on chunking, embedding model, corpus quality, and the specificity of the question.
- Setup 3 is the best place to compare deterministic retrieval with model-controlled retrieval.

## Setup 4: Fine-tuned model

This setup calls the separately installed model `qwen3.6-27b-cybersecurity`.

Use it when you want to compare behavior learned through tuning against behavior added at request time.

How to try it:

1. Create the Ollama model with `ollama create qwen3.6-27b-cybersecurity -f models/Modelfile`.
2. Select **Setup 4: Fine-tuned model**.
3. Ask the same question you used in the other setups.

What to observe:

- This setup does not use uploaded documents.
- This setup does not use RAG.
- This setup does not append the `Security Audit Analyst` skill.
- Differences should come primarily from the tuned model weights and the setup prompt.

## Recommended comparison workflow

1. Pick one task, such as a security architecture review, incident response plan, or control-gap assessment.
2. Ask the same prompt in all four setups.
3. Use **Inspect response** to review the effective prompt, model, parameters, and request payload.
4. Compare factual grounding, structure, uncertainty handling, and actionability.
5. Change only one variable at a time: model, prompt, retrieval source, or generation parameters.

## Data and privacy notes

- API keys are kept in memory only and are not written to browser storage.
- Chat history and harness settings are stored in `localStorage`.
- Uploaded documents, parsed text, chunks, and vectors are stored in IndexedDB.
- Model requests are sent to the configured model host from your browser.
- The optional SQLite retrieval service is local-only by default.

The repository intentionally ignores local data artifacts:

| Path pattern | Why it is ignored |
| --- | --- |
| `data/*.jsonl` | Raw datasets can be hundreds of MB and should be downloaded from the source by each user. |
| `data/*.sqlite`, `data/*.sqlite-wal`, `data/*.sqlite-shm` | Vector indexes are generated artifacts and can be several GB. |
| `data/*.md` | Demo direct-context exports are reproducible from the source dataset. |
| `models/*.gguf` | Model adapters are external binary artifacts. |

Keep `data/README.md` as the public placeholder and instructions file. If any ignored data or model artifact was already committed, remove it from Git tracking with `git rm --cached <path>` while keeping the local file on disk.

## Build for production

```powershell
npm run build
```

Preview the production build locally:

```powershell
npm run preview
```
