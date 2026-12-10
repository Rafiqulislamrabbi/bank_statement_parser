from pathlib import Path

from app.core.exceptions import PromptNotFoundError


class PromptService:
    def __init__(self, prompt_file: Path):
        self._prompt_file = prompt_file

    def get_prompt(self) -> str:
        if not self._prompt_file.exists():
            raise PromptNotFoundError("Analysis prompt file not found.")
        return self._prompt_file.read_text(encoding="utf-8")
