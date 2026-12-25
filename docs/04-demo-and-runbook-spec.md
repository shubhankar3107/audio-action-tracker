# 04 — Demo Choreography, Packaging & Operational Runbook
**Build #2:** Meeting & Video Audio → Action Tracker (`@shubh_stacks`)  
**Status:** Phase 1 Draft — Pending Review

---

## 1. 60-Second Genuine Screen-Record Demo Plan
*(Applying our lessons from Build #1: real Terminal recording + real Obsidian/Markdown view + real Notion DB screenshot/clip — zero mocked UI cards!)*

### Window Layout (`16:9` Master `1920×1080` + `9:16` Vertical Cut `1080×1920`)
1. **Terminal:** Real CLI run `python3 cli.py process samples/demo_meeting.m4a --provider auto`
2. **Markdown Output:** Clean preview of `output/demo_meeting.md` (frontmatter, `TL;DR`, `Key Decisions`, `- [ ]` action items)
3. **Notion:** Real `Meetings Log` page + linked `Action Items` rows created live

### Beat Sheet (~55–60 Seconds)
| Time | Visual | Spoken Narrative |
| :--- | :--- | :--- |
| **0:00–0:06** | Title / pipeline overview (`Audio → Whisper → Ollama/Gemini → Notion`) | *"Stop re-listening to hour-long calls just to copy action items into Notion. Here's my local-first Python pipeline."* |
| **0:06–0:18** | Real Terminal running `cli.py process samples/demo_meeting.m4a` | *"One command normalizes the audio via FFmpeg, transcribes offline with Whisper for zero API cost, and extracts strict JSON."* |
| **0:18–0:29** | Real generated `output/demo_meeting.md` | *"You instantly get an Obsidian-ready Markdown note—TL;DR, key decisions, owners, and due dates—zero hallucinated tasks."* |
| **0:29–0:42** | Real **Notion `Meetings Log` + linked `Action Items`** | *"And the same run syncs straight into two linked Notion databases—with SHA-256 hashing so re-running never creates duplicates."* |
| **0:42–0:51** | Quick split showing `--provider auto` (`ollama` ↔ `gemini-3.5-flash-lite`) + `--dry-run` | *"Runs privately on local Ollama, fails over to Gemini if Ollama's offline, and includes dry-run safety before syncing."* |
| **0:51–0:58** | End Card (`@shubh_stacks · Build 02 · Live Verified`) | *"Want this wired into your team's call workflow? Link at Shubh Stacks."* |

---

## 2. GitHub / Portfolio Packaging Checklist (Phase 5)
- [ ] Clean folder: `src/`, `cli.py`, `tests/`, `docs/`, `README.md`, `requirements.txt`, `.env.example`, `.gitignore`.
- [ ] Zero real audio recordings, `.env`, `.state/`, or Notion tokens committed.
- [ ] Secret scan returns `0` matches across all non-ignored files.
- [ ] `README.md` includes verified `T1`–`T8` timings, real lessons learned, and copy-paste setup commands.
- [ ] Update **Build 02** in `web/src/data/builds.ts` with verified metrics and run `npm run check && npm run build`.

---

## 3. CLI Operational Runbook (Planned Commands)

```bash
# Single file (auto: local Ollama first, Gemini failover)
python3 cli.py process path/to/recording.mp3

# Safe preview without writing to Notion
python3 cli.py process path/to/recording.mp4 --dry-run

# Local Markdown only (no Notion needed)
python3 cli.py process path/to/recording.m4a --no-notion

# Force cloud API mode (fastest for large batches)
python3 cli.py process path/to/folder/ --provider api

# Re-process an already hashed file
python3 cli.py process path/to/recording.mp3 --force
```
