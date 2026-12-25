#!/usr/bin/env python3
"""
CLI Entry Point — Build #2: Meeting & Video Audio -> Action Tracker (@shubh_stacks).

Commands:
  python3 cli.py setup-notion
  python3 cli.py process <file|dir> [--provider auto|ollama|api] [--dry-run] [--no-notion] [--force] [--model <name>]
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from src.config import BASE_DIR, get_settings
from src.extract import extract_action_brief
from src.markdown_writer import write_artifacts
from src.media import SUPPORTED_EXTENSIONS, MediaError, normalize_to_wav, validate_media
from src.notion_sync import (
    NotionSyncError,
    build_action_payload,
    build_meeting_payload,
    create_linked_databases,
    sync_brief,
)
from src.state import load_state, save_state
from src.transcribe import TranscriptionError, transcribe_wav


def _update_env_value(env_path: Path, key: str, value: str) -> None:
    if not env_path.exists():
        env_path.write_text(f"{key}={value}\n", encoding="utf-8")
        return
    lines = env_path.read_text(encoding="utf-8").splitlines()
    updated = False
    new_lines = []
    for line in lines:
        if line.startswith(f"{key}="):
            new_lines.append(f"{key}={value}")
            updated = True
        else:
            new_lines.append(line)
    if not updated:
        new_lines.append(f"{key}={value}")
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def cmd_setup_notion() -> int:
    settings = get_settings()
    if not settings.notion_token or not settings.notion_parent_page_id:
        print("Error: Set NOTION_TOKEN and NOTION_PARENT_PAGE_ID inside .env first.", file=sys.stderr)
        return 2
    ids = create_linked_databases(settings.notion_token, settings.notion_parent_page_id)
    env_path = BASE_DIR / ".env"
    _update_env_value(env_path, "NOTION_MEETINGS_DB_ID", ids["meetings_db_id"])
    _update_env_value(env_path, "NOTION_ACTIONS_DB_ID", ids["actions_db_id"])
    print("Created linked Notion databases:")
    print(f"  Meetings Log ID : {ids['meetings_db_id']}")
    print(f"  Action Items ID : {ids['actions_db_id']}")
    print("Saved both IDs into .env.")
    return 0


def _process_one(path: Path, args: argparse.Namespace) -> tuple[bool, str]:
    settings = get_settings()
    try:
        job = validate_media(path)
    except MediaError as exc:
        return False, f"ERROR {path.name}: {exc}"

    state = load_state(settings.state_file)
    if not args.force and job.file_sha256 in state:
        prev = state[job.file_sha256]
        return True, f"SKIP  {job.file_name}: already processed (sha256={job.file_sha256[:10]}..., md={prev.get('markdown')})"

    try:
        with tempfile.TemporaryDirectory(prefix="action_tracker_") as td:
            td_path = Path(td)
            wav_path = normalize_to_wav(job.file_path, td_path / "audio_16k.wav")
            transcript = transcribe_wav(
                wav_path=wav_path,
                whisper_cli=settings.whisper_cli,
                model_path=settings.whisper_model_path,
                file_sha256=job.file_sha256,
                duration_sec=job.duration_sec,
                work_dir=td_path,
            )
    except (MediaError, TranscriptionError) as exc:
        return False, f"ERROR {job.file_name}: {exc}"

    brief = extract_action_brief(
        settings=settings,
        transcript_text=transcript["full_text"],
        file_name=job.file_name,
        file_sha256=job.file_sha256,
        duration_sec=job.duration_sec,
        provider=args.provider,
        ollama_model_override=args.model,
    )

    stem = f"{job.file_path.stem}_{job.file_sha256[:8]}"
    notion_page_id = ""
    notion_synced = False

    if args.dry_run:
        m_db = settings.notion_meetings_db_id or "PREVIEW_MEETINGS_DB"
        a_db = settings.notion_actions_db_id or "PREVIEW_ACTIONS_DB"
        preview = {
            "meeting_page": build_meeting_payload(brief, m_db),
            "action_items": [build_action_payload(it, a_db, "PREVIEW_MEETING_ID") for it in brief["action_items"]],
        }
        print("\n--- DRY-RUN NOTION PAYLOAD PREVIEW ---")
        print(json.dumps(preview, indent=2, ensure_ascii=False)[:2400])
        print("--- END PREVIEW ---\n")
    elif not args.no_notion and settings.notion_token and settings.notion_meetings_db_id and settings.notion_actions_db_id:
        try:
            res = sync_brief(
                settings.notion_token,
                settings.notion_meetings_db_id,
                settings.notion_actions_db_id,
                brief,
            )
            notion_page_id = res["meeting_page_id"]
            notion_synced = True
            if res["skipped_duplicate"]:
                print(f"  Notion: skipped duplicate (page_id={notion_page_id})")
            else:
                print(f"  Notion: created meeting {notion_page_id} + {len(res['action_page_ids'])} action item(s)")
        except NotionSyncError as exc:
            print(f"  WARN  Notion sync failed (local Markdown still saved): {exc}", file=sys.stderr)

    artifacts = write_artifacts(settings.output_dir, stem, transcript, brief, notion_page_id=notion_page_id)

    if not args.dry_run:
        state[job.file_sha256] = {
            "file_name": job.file_name,
            "markdown": str(artifacts["markdown"]),
            "brief": str(artifacts["brief"]),
            "llm_provider_used": brief["llm_provider_used"],
            "notion_synced": notion_synced,
            "notion_page_id": notion_page_id,
            "processed_at": brief["processed_at"],
        }
        save_state(settings.state_file, state)

    return (
        True,
        f"OK    {job.file_name} | {job.duration_sec}s | {transcript['word_count']} words | "
        f"provider={brief['llm_provider_used']} | actions={len(brief['action_items'])} | md={artifacts['markdown'].name}",
    )


def cmd_process(args: argparse.Namespace) -> int:
    target = Path(args.target).expanduser().resolve()
    if not target.exists():
        print(f"Error: target not found: {target}", file=sys.stderr)
        return 2

    if target.is_dir():
        files = sorted(p for p in target.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS)
        if not files:
            print(f"No supported media files found in {target}", file=sys.stderr)
            return 2
    else:
        files = [target]

    failures = 0
    for fp in files:
        ok, msg = _process_one(fp, args)
        print(msg)
        if not ok:
            failures += 1
    return 1 if failures and len(files) == 1 else 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Meeting & Video Audio -> Action Tracker (@shubh_stacks)")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("setup-notion", help="Create linked Meetings Log + Action Items DBs under NOTION_PARENT_PAGE_ID")

    proc = sub.add_parser("process", help="Process a single audio/video file or directory")
    proc.add_argument("target", help="Path to media file or folder")
    proc.add_argument("--provider", choices=["auto", "ollama", "api"], default=None)
    proc.add_argument("--model", default=None, help="Override Ollama model (e.g., qwen2.5:3b)")
    proc.add_argument("--dry-run", action="store_true", help="Print Notion payloads without writing or caching state")
    proc.add_argument("--no-notion", action="store_true", help="Skip Notion sync (write local Markdown/JSON only)")
    proc.add_argument("--force", action="store_true", help="Re-process even if SHA-256 hash already exists")
    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "setup-notion":
        return cmd_setup_notion()
    if args.command == "process":
        return cmd_process(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
