"""Local offline transcription using whisper.cpp (whisper-cli)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any


class TranscriptionError(Exception):
    """Raised when whisper-cli or model is missing or transcription fails."""


def _ms_to_sec(ms: float) -> float:
    return round(float(ms) / 1000.0, 2)


def transcribe_wav(
    wav_path: Path,
    whisper_cli: str,
    model_path: str,
    file_sha256: str,
    duration_sec: float,
    work_dir: Path,
) -> dict[str, Any]:
    cli_bin = shutil.which(whisper_cli)
    if not cli_bin:
        raise TranscriptionError(f"Whisper CLI '{whisper_cli}' not found. Run: brew install whisper-cpp")
    m_path = Path(model_path).expanduser()
    if not m_path.exists():
        raise TranscriptionError(f"Whisper model not found at {m_path}")

    out_prefix = work_dir / "whisper_out"
    cmd = [
        cli_bin,
        "-m",
        str(m_path),
        "-f",
        str(wav_path),
        "-oj",
        "-of",
        str(out_prefix),
        "--no-prints",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    json_file = Path(f"{out_prefix}.json")
    if res.returncode != 0 or not json_file.exists():
        err = (res.stderr or res.stdout or "").strip()[:400]
        raise TranscriptionError(f"whisper-cli failed: {err}")

    raw = json.loads(json_file.read_text(encoding="utf-8"))
    segments = []
    texts = []
    for seg in raw.get("transcription", []):
        txt = str(seg.get("text", "")).strip()
        if not txt:
            continue
        offsets = seg.get("offsets") or {}
        segments.append(
            {
                "start": _ms_to_sec(offsets.get("from", 0)),
                "end": _ms_to_sec(offsets.get("to", 0)),
                "text": txt,
            }
        )
        texts.append(txt)

    full_text = " ".join(texts).strip()
    return {
        "file_sha256": file_sha256,
        "language": str(raw.get("result", {}).get("language", "en")),
        "duration_sec": duration_sec,
        "whisper_backend": "whisper-cpp",
        "word_count": len(full_text.split()) if full_text else 0,
        "segments": segments,
        "full_text": full_text,
    }
