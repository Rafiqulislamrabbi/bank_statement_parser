import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    app_title: str = "Multi-Bank Statement Analysis API"
    app_version: str = "1.0.0"
    prompt_file: Path = BASE_DIR / "bank_analysis_prompt.txt"
    gcp_project: str = os.getenv("GCP_PROJECT", "jobkhuzi")
    gcp_location: str = os.getenv("GCP_LOCATION", "global")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    min_files: int = 3
    max_files: int = 4
    temperature: float = 0.1
    max_output_tokens: int = 32768


settings = Settings()
