"""Validated application settings. No network calls at import time."""
import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

class TutorError(Exception):
    """An actionable error safe to display to the user."""

@dataclass(frozen=True)
class Settings:
    root: Path = Path(__file__).resolve().parents[1]
    mode: str = "gemini"
    model: str = "gemini-2.5-flash"
    history_chars: int = 12000
    max_upload_bytes: int = 10 * 1024 * 1024
    top_k: int = 3
    questions_per_day: int = 100
    global_questions_per_day: int = 500
    uploads_per_day: int = 10
    guest_questions_per_day: int = 50

    @classmethod
    def from_env(cls):
        mode = os.getenv("TUTOR_MODE", "gemini")
        if mode not in {"offline", "gemini"}:
            raise TutorError("TUTOR_MODE must be offline or gemini.")
        try:
            limits = {field: int(os.getenv(variable, default)) for field,variable,default in [
                ("questions_per_day","CODEFORGE_QUESTIONS_PER_DAY","100"),
                ("global_questions_per_day","CODEFORGE_GLOBAL_QUESTIONS_PER_DAY","500"),
                ("uploads_per_day","CODEFORGE_UPLOADS_PER_DAY","10"),
                ("guest_questions_per_day","CODEFORGE_GUEST_DAILY_LIMIT","50")]}
            if any(value < 1 for value in limits.values()):
                raise ValueError()
        except ValueError:
            raise TutorError("Usage limits must be positive integers.") from None
        return cls(**limits, root=Path(os.getenv("TUTOR_DATA_DIR", str(Path(__file__).resolve().parents[1] / "runtime"))),
                   mode=mode, model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"))

    def require_key(self):
        if self.mode == "gemini" and not os.getenv("GOOGLE_API_KEY"):
            raise TutorError("Set GOOGLE_API_KEY in .env to use Gemini, or select offline mode.")
