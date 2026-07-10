import os
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent
PROJECT_ENV = ROOT_DIR / ".env"
USER_ENV = Path.home() / ".chatdie.env"


def load_env_file(env_path: Path, override: bool = True) -> None:
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()

        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")

        if key and (override or key not in os.environ):
            os.environ[key] = value


def load_chatdie_env() -> None:
    if USER_ENV.exists():
        load_env_file(USER_ENV, override=True)
    else:
        load_env_file(PROJECT_ENV, override=True)


load_chatdie_env()

BASE_URL = os.getenv(
    "OPENAI_BASE_URL",
    "https://llm-runai-die.cgu.gov.br/v1",
)

API_KEY = os.getenv("OPENAI_API_KEY", "dummy")

DEFAULT_MODEL = os.getenv(
    "OPENAI_MODEL",
    os.getenv("LIA_LLM_MODEL", "gpt-5.4"),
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
