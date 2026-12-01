from __future__ import annotations
import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent
load_dotenv(ROOT_DIR / ".env")

@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    gemini_model: str
    aws_access_key_id: str
    aws_secret_access_key: str
    aws_region: str
    voice_name: str

settings = Settings(
    gemini_api_key=os.getenv("GEMINI_API_KEY").strip(),
    gemini_model=os.getenv("GEMINI_MODEL").strip(),
    aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID").strip(),
    aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY").strip(),
    aws_region=os.getenv("AWS_DEFAULT_REGION").strip(),
    voice_name=os.getenv("VOICE_NAME").strip(),
)
