"""Media validation, SHA-256 hashing, and FFmpeg 16kHz mono WAV normalization."""

from __future__ import annotations

import hashlib
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

SUPPORTED_EXTENSIONS = {".mp3", ".wav", ".m4a", ".mp4", ".mov", ".webm", ".ogg", ".flac"}


class MediaError(Exception):
    """Raised when input media is missing, unsupported, empty, or corrupt."""


@dataclass(frozen=True)
class MediaJob:
    file_path: Path
    file_name: str
    file_sha256: str
    file_size_bytes: int
    duration_sec: float
    extension: str
    ingested_at: str


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def probe_duration_sec(path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not res.stdout.strip():
        raise MediaError(f"Could not probe media duration (corrupt file?): {path.name}")
    try:
        return round(float(res.stdout.strip()), 2)
    except ValueError as exc:
        raise MediaError(f"Invalid duration output for {path.name}: {res.stdout!r}") from exc


def validate_media(file_path: Path) -> MediaJob:
    resolved = file_path.expanduser().resolve()
    if not resolved.exists() or not resolved.is_file():
        raise MediaError(f"File not found: {resolved}")
    ext = resolved.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise MediaError(f"Unsupported extension '{ext}'. Allowed: {sorted(SUPPORTED_EXTENSIONS)}")
    size = resolved.stat().st_size
    if size <= 0:
        raise MediaError(f"File is empty (0 bytes): {resolved.name}")
    duration = probe_duration_sec(resolved)
    return MediaJob(
        file_path=resolved,
        file_name=resolved.name,
        file_sha256=compute_sha256(resolved),
        file_size_bytes=size,
        duration_sec=duration,
        extension=ext,
        ingested_at=datetime.now(timezone.utc).isoformat(),
    )


def normalize_to_wav(src_path: Path, dst_wav: Path) -> Path:
    """Convert any audio/video container to 16kHz mono PCM WAV for Whisper."""
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(src_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(dst_wav),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not dst_wav.exists() or dst_wav.stat().st_size <= 44:
        err = (res.stderr or "").strip()[:300]
        raise MediaError(f"FFmpeg audio extraction failed for {src_path.name}: {err or 'no audio stream'}")
    return dst_wav
