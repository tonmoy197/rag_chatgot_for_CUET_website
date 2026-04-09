from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    openai_api_key: str = ""
    openai_embed_model: str = "text-embedding-3-small"
    openai_chat_model: str = "gpt-4.1-mini"

    cuetbot_data_dir: Path = Path("./data")
    cuetbot_sqlite_path: Path = Path("./data/cuetbot.sqlite3")
    cuetbot_faiss_index_path: Path = Path("./data/faiss.index")

    cuetbot_allowed_hosts: str = "cuet.ac.bd,www.cuet.ac.bd"
    cuetbot_user_agent: str = "CUETBot/0.1 (+local dev)"

    def allowed_hosts_set(self) -> set[str]:
        return {h.strip().lower() for h in self.cuetbot_allowed_hosts.split(",") if h.strip()}


def get_settings() -> Settings:
    s = Settings()  # type: ignore[call-arg]
    s.cuetbot_data_dir.mkdir(parents=True, exist_ok=True)
    s.cuetbot_sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    s.cuetbot_faiss_index_path.parent.mkdir(parents=True, exist_ok=True)
    return s

