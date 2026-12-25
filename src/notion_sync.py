"""Zero-SDK Notion REST API client (pure stdlib urllib.request) with retry backoff."""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from typing import Any

NOTION_API_BASE = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class NotionSyncError(Exception):
    """Raised on Notion API failures (token/schema redacted safely)."""


def _rich_text(content: str) -> list[dict[str, Any]]:
    text = (content or "")[:1900]
    if not text:
        return []
    return [{"type": "text", "text": {"content": text}}]


def _request(
    token: str,
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
    max_retries: int = 3,
) -> dict[str, Any]:
    if not token:
        raise NotionSyncError("NOTION_TOKEN is missing")
    url = f"{NOTION_API_BASE}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }
    for attempt in range(max_retries):
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            raw = err.read().decode("utf-8", errors="replace")[:400]
            if err.code in (429, 500, 502, 503, 504) and attempt < max_retries - 1:
                time.sleep(2 ** attempt)
                continue
            raise NotionSyncError(f"Notion HTTP {err.code} on {method} {path}: {raw}") from err
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            if attempt < max_retries - 1:
                time.sleep(2 ** attempt)
                continue
            raise NotionSyncError(f"Notion network error on {method} {path}: {err}") from err
    raise NotionSyncError("Notion request exhausted retries")


def create_linked_databases(token: str, parent_page_id: str) -> dict[str, str]:
    """Create Meetings Log + linked Action Items databases under parent_page_id."""
    meetings_db = _request(
        token,
        "POST",
        "/databases",
        {
            "parent": {"type": "page_id", "page_id": parent_page_id},
            "title": _rich_text("Meetings Log"),
            "properties": {
                "Title": {"title": {}},
                "Processed Date": {"date": {}},
                "Source File": {"rich_text": {}},
                "File Hash": {"rich_text": {}},
                "Duration (sec)": {"number": {"format": "number"}},
                "LLM Provider": {
                    "select": {
                        "options": [
                            {"name": "ollama", "color": "green"},
                            {"name": "api", "color": "blue"},
                            {"name": "api_fallback", "color": "yellow"},
                            {"name": "fallback_none", "color": "red"},
                            {"name": "skipped_empty", "color": "gray"},
                        ]
                    }
                },
                "TL;DR": {"rich_text": {}},
                "Status": {
                    "select": {
                        "options": [
                            {"name": "Synced", "color": "green"},
                            {"name": "Needs Review", "color": "yellow"},
                        ]
                    }
                },
            },
        },
    )
    meetings_id = meetings_db["id"]

    actions_db = _request(
        token,
        "POST",
        "/databases",
        {
            "parent": {"type": "page_id", "page_id": parent_page_id},
            "title": _rich_text("Action Items"),
            "properties": {
                "Task": {"title": {}},
                "Owner": {"rich_text": {}},
                "Priority": {
                    "select": {
                        "options": [
                            {"name": "P1", "color": "red"},
                            {"name": "P2", "color": "yellow"},
                            {"name": "P3", "color": "gray"},
                        ]
                    }
                },
                "Due": {"date": {}},
                "Status": {
                    "select": {
                        "options": [
                            {"name": "To Do", "color": "gray"},
                            {"name": "In Progress", "color": "blue"},
                            {"name": "Done", "color": "green"},
                        ]
                    }
                },
                "Meeting": {
                    "relation": {
                        "database_id": meetings_id,
                        "type": "dual_property",
                        "dual_property": {},
                    }
                },
                "Source Quote": {"rich_text": {}},
            },
        },
    )
    return {
        "meetings_db_id": meetings_id,
        "actions_db_id": actions_db["id"],
    }


def find_meeting_by_hash(token: str, meetings_db_id: str, file_sha256: str) -> str | None:
    res = _request(
        token,
        "POST",
        f"/databases/{meetings_db_id}/query",
        {"filter": {"property": "File Hash", "rich_text": {"equals": file_sha256}}, "page_size": 1},
    )
    results = res.get("results") or []
    return results[0]["id"] if results else None


def build_meeting_payload(brief: dict[str, Any], meetings_db_id: str) -> dict[str, Any]:
    status = "Needs Review" if brief.get("needs_review") else "Synced"
    children: list[dict[str, Any]] = [
        {"object": "block", "type": "heading_2", "heading_2": {"rich_text": _rich_text("Key Decisions")}}
    ]
    for d in brief.get("key_decisions") or ["None noted."]:
        children.append(
            {"object": "block", "type": "bulleted_list_item", "bulleted_list_item": {"rich_text": _rich_text(d)}}
        )
    children.append(
        {"object": "block", "type": "heading_2", "heading_2": {"rich_text": _rich_text("Open Questions")}}
    )
    for q in brief.get("open_questions") or ["None noted."]:
        children.append(
            {"object": "block", "type": "bulleted_list_item", "bulleted_list_item": {"rich_text": _rich_text(q)}}
        )

    return {
        "parent": {"database_id": meetings_db_id},
        "properties": {
            "Title": {"title": _rich_text(brief["title"])},
            "Processed Date": {"date": {"start": brief["processed_at"]}},
            "Source File": {"rich_text": _rich_text(brief["file_name"])},
            "File Hash": {"rich_text": _rich_text(brief["file_sha256"])},
            "Duration (sec)": {"number": brief["duration_sec"]},
            "LLM Provider": {"select": {"name": brief["llm_provider_used"]}},
            "TL;DR": {"rich_text": _rich_text(brief["tldr"])},
            "Status": {"select": {"name": status}},
        },
        "children": children,
    }


def build_action_payload(item: dict[str, Any], actions_db_id: str, meeting_page_id: str) -> dict[str, Any]:
    props: dict[str, Any] = {
        "Task": {"title": _rich_text(item["task"])},
        "Owner": {"rich_text": _rich_text(item["owner"])},
        "Priority": {"select": {"name": item["priority"]}},
        "Status": {"select": {"name": "To Do"}},
        "Meeting": {"relation": [{"id": meeting_page_id}]},
        "Source Quote": {"rich_text": _rich_text(item.get("source_quote", ""))},
    }
    due = item.get("due")
    if due and ISO_DATE_RE.match(str(due)):
        props["Due"] = {"date": {"start": str(due)}}
    return {"parent": {"database_id": actions_db_id}, "properties": props}


def sync_brief(
    token: str,
    meetings_db_id: str,
    actions_db_id: str,
    brief: dict[str, Any],
) -> dict[str, Any]:
    existing = find_meeting_by_hash(token, meetings_db_id, brief["file_sha256"])
    if existing:
        return {"skipped_duplicate": True, "meeting_page_id": existing, "action_page_ids": []}

    meeting_page = _request(token, "POST", "/pages", build_meeting_payload(brief, meetings_db_id))
    meeting_id = meeting_page["id"]
    action_ids: list[str] = []
    for item in brief.get("action_items") or []:
        page = _request(token, "POST", "/pages", build_action_payload(item, actions_db_id, meeting_id))
        action_ids.append(page["id"])
    return {"skipped_duplicate": False, "meeting_page_id": meeting_id, "action_page_ids": action_ids}
