from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

from cuetbot.config import get_settings


def source_type_from_content_type(content_type: str) -> str:
    if content_type in ("text/html", "application/xhtml+xml"):
        return "html"
    if content_type == "application/pdf":
        return "pdf"
    return "other"


def raw_path_for_url(canonical_url: str, content_hash: str) -> Path:
    """
    Deterministic path so we can keep multiple versions.
    data/raw/<host>/<hash_prefix>/<hash>.bin
    """
    s = get_settings()
    host = urlparse(canonical_url).netloc.replace(":", "_")
    prefix = content_hash[:2]
    path = s.cuetbot_data_dir / "raw" / host / prefix / f"{content_hash}.bin"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path

