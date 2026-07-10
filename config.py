import os
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent

BASE_URL = os.getenv(
    "OPENAI_BASE_URL",
    "https://llm-runai-die.cgu.gov.br/v1",
)

API_KEY = os.getenv("OPENAI_API_KEY", "dummy")

DEFAULT_MODEL = os.getenv(
    "OPENAI_MODEL",
    "deepseek-ai/DeepSeek-V4-Flash",
)

MAX_CONTEXT_TOKENS = 500_000


# Pastas do projeto
UPLOADS_DIR = ROOT_DIR / "uploads"
CACHE_DIR = ROOT_DIR / "cache"
CONVERSATIONS_DIR = ROOT_DIR / "conversations"

for directory in [
    UPLOADS_DIR,
    CACHE_DIR,
    CONVERSATIONS_DIR,
]:
    directory.mkdir(exist_ok=True)


# Tesseract portátil
TESSERACT_DIR = ROOT_DIR / "tesseract"

TESSERACT_CANDIDATES = [
    TESSERACT_DIR / "tesseract.exe",
    TESSERACT_DIR / "bin" / "tesseract.exe",
]

TESSERACT_CMD = next(
    (
        candidate
        for candidate in TESSERACT_CANDIDATES
        if candidate.exists()
    ),
    TESSERACT_CANDIDATES[0],
)

TESSDATA_CANDIDATES = [
    TESSERACT_DIR / "tessdata",
    TESSERACT_DIR / "share" / "tessdata",
]

TESSDATA_DIR = next(
    (
        candidate
        for candidate in TESSDATA_CANDIDATES
        if candidate.exists()
    ),
    TESSDATA_CANDIDATES[0],
)