import os
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent
PROJECT_ENV = ROOT_DIR / ".env"
USER_ENV = Path.home() / ".chat_cgene.env"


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


def load_chat_cgene_env() -> None:
    if USER_ENV.exists():
        load_env_file(USER_ENV, override=True)
    else:
        load_env_file(PROJECT_ENV, override=True)


def update_env_file(env_path: Path, updates: dict[str, str]) -> None:
    if not updates:
        return

    lines = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()

    remaining = dict(updates)
    rewritten_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            rewritten_lines.append(line)
            continue

        key, _ = line.split("=", 1)
        normalized_key = key.strip()
        if normalized_key in remaining:
            rewritten_lines.append(f"{normalized_key}={remaining.pop(normalized_key)}")
        else:
            rewritten_lines.append(line)

    if rewritten_lines and rewritten_lines[-1].strip():
        rewritten_lines.append("")

    for key, value in remaining.items():
        rewritten_lines.append(f"{key}={value}")

    env_path.write_text("\n".join(rewritten_lines).rstrip() + "\n", encoding="utf-8")


def save_project_api_keys(*, lia_api_key: str = "", lia_gpt_api_key: str = "") -> list[str]:
    updates: dict[str, str] = {}

    if lia_api_key.strip():
        updates["LIA_API_KEY"] = lia_api_key.strip()
    if lia_gpt_api_key.strip():
        updates["LIA_GPT_API_KEY"] = lia_gpt_api_key.strip()

    if not updates:
        raise ValueError("Informe ao menos uma chave para salvar.")

    update_env_file(PROJECT_ENV, updates)
    for key, value in updates.items():
        os.environ[key] = value

    return list(updates.keys())


def get_api_key_status() -> dict[str, bool | str]:
    load_chat_cgene_env()
    return {
        "lia_configured": bool((os.getenv("LIA_API_KEY") or "").strip()),
        "lia_gpt_configured": bool((os.getenv("LIA_GPT_API_KEY") or "").strip()),
        "project_env_file": str(PROJECT_ENV),
    }


def env_flag(name: str, default: bool = False) -> bool:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    return str(raw_value).strip().lower() in {"1", "true", "yes", "y", "on"}


load_chat_cgene_env()

BASE_URL = (
    os.getenv("OPENAI_BASE_URL")
    or os.getenv("LIA_ENDPOINT")
    or "https://llm-runai-die.cgu.gov.br/v1"
)

API_KEY = os.getenv("OPENAI_API_KEY") or os.getenv("LIA_API_KEY") or "dummy"

DEFAULT_MODEL = os.getenv(
    "OPENAI_MODEL",
    os.getenv("LIA_LLM_MODEL", "deepseek-ai/DeepSeek-V4-Flash"),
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


# OCR do Mistral para PDFs e imagens.
MISTRAL_OCR_ENABLED = env_flag("MISTRAL_OCR_ENABLED", True)
MISTRAL_OCR_URL = os.getenv(
    "MISTRAL_OCR_URL",
    "https://lia-api.cgu.gov.br/api/resources/mistral/ocr/DiretoGpt?allow_only_entraid=false",
)
MISTRAL_OCR_MODEL = os.getenv("MISTRAL_OCR_MODEL", "mistral-document-ai-2505")
MISTRAL_OCR_INSECURE = env_flag("MISTRAL_OCR_INSECURE", False)
MISTRAL_OCR_TIMEOUT_SECONDS = int(os.getenv("MISTRAL_OCR_TIMEOUT_SECONDS", "300"))
MISTRAL_OCR_MAX_FILE_MB = int(os.getenv("MISTRAL_OCR_MAX_FILE_MB", "28"))
MISTRAL_OCR_MAX_PAGES_PER_PART = int(os.getenv("MISTRAL_OCR_MAX_PAGES_PER_PART", "30"))
