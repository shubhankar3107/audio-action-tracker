"""Obsidian-ready Markdown and companion JSON artifact writer."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _yaml_escape(value: str) -> str:
    return value.replace('"', '\\"')


def render_markdown(brief: dict[str, Any], notion_page_id: str = "") -> str:
    lines = [
        "---",
        f'title: "{_yaml_escape(brief["title"])}"',
        f'source_file: "{_yaml_escape(brief["file_name"])}"',
        f'file_sha256: "{brief["file_sha256"]}"',
        f'duration_sec: {brief["duration_sec"]}',
        f'word_count: {brief["word_count"]}',
        f'chunk_count: {brief["chunk_count"]}',
        f'llm_provider_used: "{brief["llm_provider_used"]}"',
        f'processed_at: "{brief["processed_at"]}"',
        f'notion_page_id: "{notion_page_id}"',
        "---",
        "",
        f'# {brief["title"]}',
        "",
        "## TL;DR",
        brief["tldr"],
        "",
        "## Key Decisions",
    ]
    if brief["key_decisions"]:
        lines.extend(f"- {d}" for d in brief["key_decisions"])
    else:
        lines.append("- None noted.")

    lines.extend(["", "## Action Items"])
    if brief["action_items"]:
        for item in brief["action_items"]:
            due_part = f' *(due: {item["due"]})*' if item.get("due") else ""
            lines.append(f'- [ ] **{item["priority"]}** | **{item["owner"]}** | {item["task"]}{due_part}')
            if item.get("source_quote"):
                lines.append(f'  > "{item["source_quote"]}"')
    else:
        lines.append("- None noted.")

    lines.extend(["", "## Open Questions"])
    if brief["open_questions"]:
        lines.extend(f"- {q}" for q in brief["open_questions"])
    else:
        lines.append("- None noted.")

    lines.append("")
    return "\n".join(lines)


def write_artifacts(
    output_dir: Path,
    stem: str,
    transcript: dict[str, Any],
    brief: dict[str, Any],
    notion_page_id: str = "",
) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    transcript_path = output_dir / f"{stem}.transcript.json"
    brief_path = output_dir / f"{stem}.brief.json"
    md_path = output_dir / f"{stem}.md"

    transcript_path.write_text(json.dumps(transcript, indent=2, ensure_ascii=False), encoding="utf-8")
    brief_path.write_text(json.dumps(brief, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path.write_text(render_markdown(brief, notion_page_id=notion_page_id), encoding="utf-8")
    return {"transcript": transcript_path, "brief": brief_path, "markdown": md_path}
