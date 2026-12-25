# 01 — Architecture Specification
**Build #2:** Meeting & Video Audio → Action Tracker (`@shubh_stacks`)  
**Status:** Phase 1 Draft — Pending Review

---

## 1. Objective & Scope

### Goal
Build a reliable, local-first Python CLI pipeline that converts raw meeting recordings, voice memos, or video files (`.mp3`, `.wav`, `.m4a`, `.mp4`, `.mov`, `.webm`) into:
1. Clean, timestamped local transcripts (offline via **Whisper** — ₹0 API cost, private by default).
2. Strictly structured briefs (`TL;DR`, `Key Decisions`, `Action Items`, `Open Questions`) via a **switchable LLM layer** (**local Ollama `qwen2.5:3b`** with automatic failover to **Gemini `gemini-3.5-flash-lite`**).
3. Local **Obsidian-ready Markdown** files **+** optional live sync to **Notion Databases** (`Meetings Log` + linked `Action Items` tasks) via the Notion REST API.

### Explicit Non-Goals (Out of Scope for v1)
- No live real-time meeting bot joining Zoom/Google Meet calls.
- No multi-speaker diarization server (v1 relies on clean transcript + explicit mentions of owners).
- No hosted web dashboard or background daemon (runs cleanly as a deterministic CLI supporting single files and batch directories).

---

## 2. End-to-End Pipeline Architecture

```mermaid
flowchart LR
  subgraph Input["1. Media Intake & Prep"]
    IN["Single File / Folder Batch"] --> VAL["Validate Ext, Size & SHA-256 Hash"]
    VAL --> IDEM{"Already Processed?"}
    IDEM -->|"Yes (unless --force)"| SKIP["Skip (0 Compute / 0 Duplicates)"]
    IDEM -->|"No"| FF["FFmpeg Normalize (16kHz Mono WAV)"]
  end

  subgraph Transcribe["2. Local Transcription"]
    FF --> WH["Whisper Local (faster-whisper / whisper CLI)"]
    WH --> TXT["Raw Transcript + Segments (.txt / .json)"]
  end

  subgraph Extract["3. Chunked Cognitive Layer"]
    TXT --> CHK["Deterministic Chunker (<= 3,000 words, overlap 150)"]
    CHK --> SW{"--provider?"}
    SW -->|"ollama"| OLL["Local Ollama (qwen2.5:3b, JSON)"]
    SW -->|"api"| GEM["Gemini API (gemini-3.5-flash-lite, JSON)"]
    OLL -.->|"Timeout / Unavailable"| GEM
    OLL --> PARSE["Strict JSON Validator & Merger"]
    GEM --> PARSE
  end

  subgraph Output["4. Persistence & Sync"]
    PARSE --> MD["Write Obsidian-Ready Markdown + JSON Brief"]
    MD --> DRY{"--dry-run?"}
    DRY -->|"Yes"| DONE["Log Payload Preview Only"]
    DRY -->|"No"| NSYNC["Notion REST API: Create Meeting Page + Action Item Rows"]
    NSYNC --> STATE["Record SHA-256 + Notion IDs in .state/processed.json"]
  end
```

---

## 3. Modular Code Layout (Planned for Phase 3)

| File | Responsibility |
| :--- | :--- |
| `src/config.py` | Loads `.env` safely (zero hardcoded keys), sets defaults (`ollama_model`, `gemini_model`, chunk limits, output paths). |
| `src/media.py` | Validates file extension/existence/size, computes `SHA-256` hash, runs `ffmpeg` to extract/normalize audio to temporary `16kHz` mono `.wav`, cleans up temp files reliably. |
| `src/transcribe.py` | Transcribes normalized WAV using local Whisper backend (`faster-whisper` preferred for Apple Silicon speed, `whisper` CLI fallback) and returns timestamped segments + plain text. |
| `src/chunker.py` | Splits long transcripts deterministically by word/character budget (`MAX_CHUNK_WORDS = 3000`, `OVERLAP_WORDS = 150`) so small local models never lose middle context. |
| `src/extract.py` | Calls `ollama` (`/api/chat` with `format: "json"`, `temperature: 0`) or `gemini` (`responseMimeType: "application/json"`) with auto-fallback; strips markdown fences, enforces strict schema & deduplicates merged action items. |
| `src/markdown_writer.py` | Renders structured `.md` brief (YAML frontmatter + checkboxes `- [ ]` for Obsidian) and companion `.json` brief into `output/`. |
| `src/notion_sync.py` | Pure stdlib HTTP (`urllib.request`) client for Notion REST API (zero heavy SDK dependency); creates 1 `Meetings Log` page + linked `Action Items` rows with `429`/`5xx` retry backoff. |
| `src/state.py` | Manages `.state/processed.json` (keyed by `file_sha256`) for idempotency across repeated runs & batch folder processing. |
| `cli.py` | Entry point supporting `process <file|dir>`, `--provider ollama|api|auto`, `--dry-run`, `--no-notion`, `--force`, `--model`, and clean exit codes. |

---

## 4. Architectural Decision Records (ADRs)

### ADR-01: Local-First Audio Prep & Transcription
- **Decision:** Normalize every input via `ffmpeg` (`-vn -ac 1 -ar 16000`) and run Whisper locally before any LLM call.
- **Why:** Handles video containers (`.mp4`, `.mov`, `.webm`) and inconsistent phone recordings uniformly, keeps raw meeting audio private on-disk, and costs ₹0 per minute.

### ADR-02: Deterministic Chunking Before Summarization
- **Decision:** For transcripts longer than `3,000` words (~20–25 min meeting), split into overlapping chunks (`150` words overlap), extract structured partial JSON per chunk, then deterministically merge & deduplicate tasks/decisions (plus a compact final `TL;DR` pass if multiple chunks).
- **Why:** Prevents `qwen2.5:3b` context truncation and avoids losing decisions buried mid-meeting.

### ADR-03: Switchable Provider With Auto-Failover (`ollama` ↔ `gemini`)
- **Decision:** Mirror Build #1's pattern: default to `ollama` (`qwen2.5:3b`), automatically fall back to `gemini-3.5-flash-lite` if Ollama is stopped/times out (when `GEMINI_API_KEY` is configured), and always record `llm_provider_used` in frontmatter, JSON, and Notion.
- **Why:** Offline privacy when Ollama is running; reliable fallback when traveling or processing large batches fast.

### ADR-04: SHA-256 Idempotency Store
- **Decision:** Hash the input file bytes (`SHA-256`) rather than relying only on filename. Store processed hashes, timestamps, output paths, and Notion page IDs in `.state/processed.json`.
- **Why:** Re-running batch mode on the same folder (or after renaming a file) will never double-transcribe or create duplicate Notion tasks unless `--force` is explicitly passed.

### ADR-05: Zero-SDK Notion Sync (`urllib.request`) + `--dry-run`
- **Decision:** Use Python stdlib `urllib.request` for Notion REST API calls (`Notion-Version` header pinned cleanly) and provide `--dry-run` / `--no-notion` modes.
- **Why:** Minimal dependencies, transparent request/response debugging, and full pipeline verification even before adding Notion tokens.

---

## 5. Open Decisions to Confirm Before Phase 2
1. **Whisper backend:** Check in Phase 2 whether `faster-whisper` or `openai-whisper` installs cleanly on Python 3.13 / Apple Silicon (or `whisper.cpp` via Homebrew for fastest native M-series speed).
2. **Notion structure:** Two linked databases (`Meetings Log` + `Action Items` relation) **vs.** one single `Meetings Log` database with action items rendered inside the page body (simpler 1-DB setup for quick demos; 2-DB relation is stronger for ops teams!).
3. **Default `--provider`:** `auto` (try local Ollama first, fall back to Gemini if unavailable).
