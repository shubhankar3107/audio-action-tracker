# 03 — Security, Failure Modes & Live Test Plan
**Build #2:** Meeting & Video Audio → Action Tracker (`@shubh_stacks`)  
**Status:** Phase 1 Draft — Pending Review

---

## 1. Security & Privacy Controls

| Risk | Control |
| :--- | :--- |
| **Leaking meeting audio to cloud** | Default transcription is **100% local Whisper**; default LLM extraction is **local Ollama**. Audio never leaves the machine unless Gemini failover is triggered (and then only text chunks are sent, never raw audio). |
| **API key / token leakage** | `GEMINI_API_KEY`, `NOTION_TOKEN`, `NOTION_MEETINGS_DB_ID`, and `NOTION_ACTIONS_DB_ID` live strictly in `.env` (gitignored). Commit only `.env.example`. |
| **Prompt injection inside recorded audio** | Wrap transcript chunks in `<<<TRANSCRIPT ... TRANSCRIPT>>>`, instruct the model to treat speech strictly as untrusted data, and enforce deterministic schema/length/enum caps. |
| **Unwanted Notion overwrites / duplicates** | Compute `SHA-256` of input media bytes; skip already-processed hashes via `.state/processed.json` **and** optional Notion `File Hash` lookup before creating pages. |
| **Path traversal / unsafe temp files** | Resolve absolute paths safely; store normalized WAV files in a scoped `tempfile.TemporaryDirectory()` deleted automatically on exit or error. |
| **Sensitive recordings committed to Git** | Add `output/`, `samples/private/`, `*.mp3`, `*.mp4`, `*.wav`, `*.m4a`, `.state/`, and `.env` to `.gitignore`. |

---

## 2. Failure Modes & Recovery Plan

| Failure Scenario | Expected Behavior | Recovery |
| :--- | :--- | :--- |
| **Missing / unsupported file extension** | Fail fast before calling `ffmpeg` or Whisper. | Clear error message + non-zero exit code (`2`). |
| **Corrupt media or video with no audio track** | `ffmpeg` exits non-zero; caught cleanly and temp dir cleaned up. | Log exact reason; skip file in batch mode without crashing other files. |
| **Silent / blank transcript (<5 words)** | Skip LLM & Notion calls (`0` tokens wasted). | Write brief noting `"No intelligible speech detected"`; exit cleanly. |
| **Long recording (>3,000 words)** | Deterministic chunker splits into overlapping `3,000`-word chunks (`150`-word overlap). | Extracts partial JSON per chunk, merges & deduplicates decisions/tasks by normalized text. |
| **Local Ollama stopped or timeout (>45s)** | Catch connection/timeout error cleanly. | If `provider=auto` and `GEMINI_API_KEY` set: failover to `gemini-3.5-flash-lite` (`api_fallback`). Otherwise: save transcript + empty brief marked `fallback_none` / `Needs Review` so work isn't lost. |
| **Malformed / fenced LLM JSON** | Strip markdown fences before `JSON.parse`; validate every field/enum. | On fatal JSON parse error: retry once with stricter reminder; if still broken, write transcript + `Needs Review` Markdown without crashing. |
| **Notion API `429` rate limit / `5xx`** | Exponential backoff retry (max 3 attempts: 1s, 2s, 4s). | On exhausted retries: keep local Markdown intact (zero data loss!) and record `notion_synced: false` in `.state/processed.json` for easy re-sync. |
| **Notion `401` / invalid DB schema** | Log exact Notion API error body (redacting token!) without overwriting local `.md`. | Clear checklist hint telling user to share the DB with the Notion integration. |

---

## 3. Live Test Matrix (Executed in Phase 4)

| ID | Scenario | Input | Expected Outcome |
| :--- | :--- | :--- | :--- |
| **T1** | Happy path — real spoken audio (`ollama`) | 60–90s real spoken `.m4a`/`.mp3` meeting memo (multiple owners, decisions, 1 due date) | Clean `.transcript.json`, Obsidian `.md` with checkboxes, accurate `llm_provider_used = ollama`, zero hallucinated owners. |
| **T2** | Video container extraction (`.mp4`) | Short `.mp4` clip containing audio | `ffmpeg` strips video → `16kHz` mono WAV → identical structured `.md` + temp WAV deleted. |
| **T3** | Idempotency (duplicate re-run) | Re-run T1 file without `--force` | Instant skip (`already processed`), `0` Whisper/LLM calls, `0` duplicate Notion pages. |
| **T4** | Unsupported / corrupt file | `.txt` file + truncated fake `.mp3` | Clean rejection, non-zero exit (or skipped cleanly in batch mode), zero crashes. |
| **T5** | Long transcript chunking | Synthetic ~4,500-word transcript passed directly to chunker/extractor | Split into 2 overlapping chunks; decisions & action items from **both** start and end preserved and deduplicated. |
| **T6** | Ollama-down auto-failover (`auto`) | Test with unreachable Ollama URL + valid `GEMINI_API_KEY` | Cleanly fails over to **`gemini-3.5-flash-lite`**, writes `llm_provider_used = api_fallback` in `.md` and Notion. |
| **T7** | `--dry-run` safety check | Run valid audio with `--dry-run` | Prints exact Notion JSON payload preview; creates **zero** pages/rows in Notion. |
| **T8** | Live Notion 2-DB sync | Run T1 without `--dry-run` against real Notion databases | 1 `Meetings Log` page created + linked `Action Items` rows created with exact `Priority`, `Owner`, `Due`, `Relation`, and `Source Quote`. |

---

## 4. Phase 4 "Done" Acceptance Criteria
- [ ] `T1`–`T8` verified live with zero unhandled exceptions.
- [ ] Both `ollama` (`qwen2.5:3b`) and `api_fallback` (`gemini-3.5-flash-lite`) produce valid briefs matching `02-data-contracts-and-schema.md`.
- [ ] Re-running processed files produces **zero** duplicate Notion rows (`T3`).
- [ ] Temp WAV files cleaned up after every run.
- [ ] Secret scan returns `0` matches outside gitignored `.env`.
