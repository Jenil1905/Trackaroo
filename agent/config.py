import os
from dataclasses import dataclass
from pathlib import Path

from .llm import ProviderConfig


@dataclass(frozen=True)
class Settings:
    mock_tools_url: str
    llm: ProviderConfig

    advisor_db: Path = Path("var/advisor.sqlite3")
    history_root: Path | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            mock_tools_url=os.getenv("MOCK_TOOLS_URL", "http://localhost:8081"),
            advisor_db=Path(os.getenv("ADVISOR_DB_PATH", "var/advisor.sqlite3")),
            history_root=Path(__file__).resolve().parents[1] if os.getenv("ADVISOR_IMPORT_HISTORY", "1") == "1" else None,
            llm=ProviderConfig(
                provider=os.getenv("LLM_PROVIDER", ""),
                model=os.getenv("LLM_MODEL", ""),
                api_key=os.getenv("LLM_API_KEY", ""),
            ),
        )
