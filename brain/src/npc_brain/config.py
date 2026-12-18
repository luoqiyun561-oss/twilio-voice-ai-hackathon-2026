from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


BRAIN_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = BRAIN_ROOT / "data" / "brain.sqlite3"
DEFAULT_PERSONA_PATH = BRAIN_ROOT / "persona" / "placeholder.md"


def _load_dotenv_if_present(path: Path) -> None:
    """Load simple KEY=VALUE lines without overriding the real environment."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _path_from_env(name: str, default: Path) -> Path:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    path = Path(raw).expanduser()
    return path.resolve() if path.is_absolute() else (BRAIN_ROOT / path).resolve()


@dataclass(frozen=True)
class Settings:
    db_path: Path = DEFAULT_DB_PATH
    llm_provider: str = "placeholder"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    internal_token: str | None = None
    persona_path: Path = DEFAULT_PERSONA_PATH

    @classmethod
    def from_env(cls) -> "Settings":
        _load_dotenv_if_present(BRAIN_ROOT / ".env")
        return cls(
            db_path=_path_from_env("BRAIN_DB_PATH", DEFAULT_DB_PATH),
            llm_provider=os.getenv("BRAIN_LLM_PROVIDER", "placeholder").strip().lower(),
            gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
            internal_token=os.getenv("BRAIN_INTERNAL_TOKEN") or None,
            persona_path=_path_from_env("BRAIN_PERSONA_PATH", DEFAULT_PERSONA_PATH),
        )


def server_address() -> tuple[str, int]:
    host = os.getenv("BRAIN_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.getenv("BRAIN_PORT", "8780"))
    return host, port
