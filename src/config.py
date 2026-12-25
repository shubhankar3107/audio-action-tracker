"""Configuration loader using Python stdlib only (no python-dotenv required)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def load_dotenv(env_path: Path | None = None) -> None:
    target = env_path or (BASE_DIR / ".env")
    if not target.exists():
        return
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


@dataclass(frozen=True)
class Settings:
    default_provider: str
    ollama_base_url: str
    ollama_model: str
    gemini_api_key: str
    gemini_model: str
    whisper_cli: str
    whisper_model_path: str
    notion_token: str
    notion_parent_page_id: str
    notion_meetings_db_id: str
    notion_actions_db_id: str
    output_dir: Path
    state_file: Path
    max_chunk_words: int = 3000
    chunk_overlap_words: int = 150


def get_settings() -> Settings:
    load_dotenv()
    home = Path.home()
    default_model = str(home / "Library" / "Caches" / "whisper-cpp" / "ggml-base.en.bin")
    return Settings(
        default_provider=os.getenv("DEFAULT_PROVIDER", "auto").strip().lower(),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/"),
        ollama_model=os.getenv("OLLAMA_MODEL", "qwen2.5:3b").strip(),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
        whisper_cli=os.getenv("WHISPER_CLI", "whisper-cli").strip(),
        whisper_model_path=os.getenv("WHISPER_MODEL_PATH", default_model).strip(),
        notion_token=os.getenv("NOTION_TOKEN", "").strip(),
        notion_parent_page_id=os.getenv("NOTION_PARENT_PAGE_ID", "").strip(),
        notion_meetings_db_id=os.getenv("NOTION_MEETINGS_DB_ID", "").strip(),
        notion_actions_db_id=os.getenv("NOTION_ACTIONS_DB_ID", "").strip(),
        output_dir=BASE_DIR / "output",
        state_file=BASE_DIR / ".state" / "processed.json",
    )
