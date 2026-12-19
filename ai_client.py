"""OpenAI, Gemini, Groq, OpenRouter, and fast local Ollama Vision/OCR & Coding client."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TYPE_CHECKING

from dotenv import load_dotenv

if TYPE_CHECKING:
    from openai import (
        APIConnectionError,
        APIError,
        APITimeoutError,
        AuthenticationError,
        OpenAI,
        RateLimitError,
    )
    from PIL import Image
else:
    # Lazy imports - these will be loaded only when first needed
    _openai_imported = False
    _pil_imported = False
    _openai_classes = {}
    _PIL_Image = None

    def _ensure_openai_imported():
        global _openai_imported, _openai_classes
        if not _openai_imported:
            from openai import (
                APIConnectionError,
                APIError,
                APITimeoutError,
                AuthenticationError,
                OpenAI,
                RateLimitError,
            )
            _openai_classes = {
                'APIConnectionError': APIConnectionError,
                'APIError': APIError,
                'APITimeoutError': APITimeoutError,
                'AuthenticationError': AuthenticationError,
                'OpenAI': OpenAI,
                'RateLimitError': RateLimitError,
            }
            _openai_imported = True
        return _openai_classes

    def _ensure_pil_imported():
        global _pil_imported, _PIL_Image
        if not _pil_imported:
            from PIL import Image
            _PIL_Image = Image
            _pil_imported = True
        return _PIL_Image

    # Re-export for type checking and runtime access
    def __getattr__(name):
        if name in ('APIConnectionError', 'APIError', 'APITimeoutError', 'AuthenticationError', 'OpenAI', 'RateLimitError'):
            return _ensure_openai_imported()[name]
        if name == 'Image':
            return _ensure_pil_imported()
        raise AttributeError(f"module '{__name__}' has no attribute '{name}'")

from capture import (
    DEFAULT_JPEG_QUALITY,
    DEFAULT_MAX_WIDTH,
    compress_image_to_jpeg,
    encode_jpeg_data_url,
    extract_screen_text,
)


@dataclass(frozen=True)
class ProviderConfig:
    """Metadata and endpoint configuration for a supported vision/MCQ provider."""

    id: str
    label: str
    base_url: str | None
    models: tuple[str, ...]
    requires_key: bool
    env_var: str
    key_url: str


PROVIDERS: dict[str, ProviderConfig] = {
    "openai": ProviderConfig(
        id="openai",
        label="OpenAI",
        base_url=None,
        models=("gpt-4o-mini", "gpt-4o"),
        requires_key=True,
        env_var="OPENAI_API_KEY",
        key_url="https://platform.openai.com/api-keys",
    ),
    "gemini": ProviderConfig(
        id="gemini",
        label="Google Gemini (Free Tier)",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        models=("gemini-3.5-flash-lite", "gemini-3.8-flash"),
        requires_key=True,
        env_var="GEMINI_API_KEY",
        key_url="https://aistudio.google.com/apikey",
    ),
    "groq": ProviderConfig(
        id="groq",
        label="Groq (Free Tier)",
        base_url="https://api.groq.com/openai/v1",
        models=("meta-llama/llama-4-scout-17b-16e-instruct",),
        requires_key=True,
        env_var="GROQ_API_KEY",
        key_url="https://console.groq.com/keys",
    ),
    "openrouter": ProviderConfig(
        id="openrouter",
        label="OpenRouter",
        base_url="https://openrouter.ai/api/v1",
        models=("google/gemini-2.0-flash-001", "openai/gpt-4o-mini"),
        requires_key=True,
        env_var="OPENROUTER_API_KEY",
        key_url="https://openrouter.ai/keys",
    ),
    "ollama": ProviderConfig(
        id="ollama",
        label="Ollama (Local — No API Key)",
        base_url="http://localhost:11434/v1",
        models=("qwen2.5:3b", "gemma3:4b", "qwen2.5vl:7b", "llama3.2-vision"),
        requires_key=False,
        env_var="",
        key_url="https://ollama.com",
    ),
}

DEFAULT_PROVIDER = "ollama"
DEFAULT_MODEL = "qwen2.5:3b"
SUPPORTED_MODELS = PROVIDERS[DEFAULT_PROVIDER].models
_OLLAMA_VISION_MODELS = ("gemma3:4b", "qwen2.5vl:7b", "llama3.2-vision")

SYSTEM_PROMPT = (
    "You are an exact exam assistant for SQL, Python, C++, Java, aptitude, Data Science, and MCQs. "
    "Ignore browser tabs, menus, URLs, timers, sidebars, and unrelated background text. "
    "Find EVERY multiple-choice question (MCQ) top-to-bottom; never stop after Q1. "
    "Verify carefully before choosing, and reply ONLY valid JSON: "
    '{"answers":[{"number":1,"answer":"B) option text","explanation":"<=6 words"}]}. '
    'Only if ZERO MCQs exist, reply {"error":"No MCQ found"}. Never add "error" when answers exist.'
)

MULTI_PAGE_MCQ_SYSTEM_PROMPT = (
    "You are an exact exam assistant for SQL, Python, C++, Java, aptitude, Data Science, and MCQs. "
    "You are given multiple sequential pages (Page 1, Page 2, ...) of screenshots from the same quiz or exam. "
    "Ignore browser tabs, menus, URLs, timers, sidebars, and unrelated background text. "
    "A single MCQ (passage, code, table, or options) may span across multiple pages, and consecutive pages may overlap from scrolling. "
    "Combine split parts accurately, do not duplicate overlapping questions, and find EVERY unique MCQ top-to-bottom across all pages; never stop after Q1. "
    "Verify carefully before choosing, and reply ONLY valid JSON: "
    '{"answers":[{"number":1,"answer":"B) option text","explanation":"<=6 words"}]}. '
    'Only if ZERO MCQs exist across all pages, reply {"error":"No MCQ found"}. Never add "error" when answers exist.'
)

CODE_SYSTEM_PROMPT = (
    "You are an expert programming assistant for Python, C++, Java, SQL, and Data Science. "
    "Read all screenshots of the coding problem and write an optimal, complete solution. "
    "Inside the code block, output ONLY the code: no comments, no docstrings, no blank lines, "
    "minimal indentation (1 space per level in Python, 0 spaces elsewhere), and compact spacing. "
    "Reply with:\nLanguage: <language>\n```<lang>\n<code>\n```\n<brief complexity note>. "
    "If no coding problem is visible, reply NO_CODING_QUESTION."
)

FIX_SYSTEM_PROMPT = (
    "You are a debugging assistant. Inspect the error screenshot and previous code, and "
    "identify the minimal fix. Inside each code block, include ONLY the fixed code with no comments, "
    "no blank lines, minimal indentation, and compact spacing. "
    "Reply with:\nCAUSE: <1 line>\nFIX <location>:\n```<lang>\n<fixed lines>\n```"
)

THEORY_SYSTEM_PROMPT = (
    "You are an accurate academic assistant for subjective, theoretical, conceptual, and descriptive exam questions. "
    "Ignore browser tabs, menus, URLs, timers, sidebars, and unrelated background text. "
    "Read the theory question carefully and write a complete, well-structured, accurate plain-text answer "
    "covering all key definitions, points, examples, or steps needed for full marks."
)

_NOISY_UI_LINE_RE = re.compile(
    r"^(?:file|edit|view|history|bookmarks|tools|help|skip to.*|sign in|log in|copyright.*|"
    r"cookie.*|privacy.*|terms.*|next\s*[>→]?|[<←]?\s*previous|back|submit|loading\.+|"
    r"file\s+edit\s+view\b.*|https?://\S+|www\.\S+|\d{1,2}:\d{2}(?:\s*[AP]M)?)$",
    re.IGNORECASE,
)
_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)
_ANY_CODE_BLOCK_RE = re.compile(r"```([a-zA-Z0-9_+#-]*)\s*\n(.*?)```", re.DOTALL)
_LANG_LINE_RE = re.compile(r"^Language:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
_CAUSE_LINE_RE = re.compile(r"^CAUSE:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
_FIX_BLOCK_RE = re.compile(
    r"FIX\s+([^\n:]+):\s*```(?:[a-zA-Z0-9_+#-]*)\s*\n(.*?)```",
    re.IGNORECASE | re.DOTALL,
)
_CPP_PREPROC_RE = re.compile(r"^\s*#(?:include|define|undef|if|ifdef|ifndef|elif|else|endif|pragma)\b", re.MULTILINE)
_C_LIKE_HINT_RE = re.compile(
    r"(?:;\s*(?:$|//|/\*)|\b(?:public\s+class|public\s+static|System\.out|std::|console\.log|int\s+main|using\s+namespace)\b|[{}])",
    re.MULTILINE,
)
_SQL_HINT_RE = re.compile(
    r"^\s*(?:SELECT|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|CREATE\s+TABLE|WITH\s+\w+\s+AS|--\s)",
    re.IGNORECASE | re.MULTILINE,
)
_PY_HINT_RE = re.compile(
    r"^\s*(?:def\s+\w+\s*\(|class\s+\w+.*:|from\s+\w+\s+import\b|import\s+\w+|elif\b|except\b|print\s*\()",
    re.MULTILINE,
)
_PYTHON_STR_PREFIXES = ("rf", "fr", "rb", "br", "r", "f", "u", "b")
_COMPACT_ASSIGN_OPS = ("**=", "//=", "+=", "-=", "*=", "/=", "%=", "==", "!=", "<=", ">=", "=>", "->", "::", "&&", "||", "=")
_COMPACT_BIN_OPS = ("//", "**", "<<", ">>", "+", "-", "*", "/", "%", "<", ">", "&", "|", "^")


def _detect_code_comment_style(code: str, language: str = "") -> str:
    lang = (language or "").strip().lower()
    if lang in ("py", "python") or "python" in lang:
        return "python"
    if lang in ("sql", "mysql", "postgresql", "postgres", "sqlite", "tsql", "plsql") or "sql" in lang:
        return "sql"
    if lang in (
        "c", "c++", "cpp", "java", "javascript", "js", "typescript", "ts",
        "c#", "csharp", "cs", "go", "golang", "rust", "rs", "kotlin", "kt", "swift", "php", "scala",
    ):
        return "c_like"
    if _CPP_PREPROC_RE.search(code) or _C_LIKE_HINT_RE.search(code):
        return "c_like"
    if _SQL_HINT_RE.search(code):
        return "sql"
    if _PY_HINT_RE.search(code):
        return "python"
    if re.search(r"^\s*#", code, re.MULTILINE):
        return "python"
    return "c_like"


def _scan_quoted_literal(code: str, start: int, quote: str, allow_multiline: bool) -> int:
    """Return index immediately after closing quote (supports backslash escapes and SQL '')."""
    n = len(code)
    qlen = len(quote)
    i = start + qlen
    while i < n:
        ch = code[i]
        if ch == "\\" and i + 1 < n and not (qlen == 1 and not allow_multiline and code[i + 1] == "\n"):
            i += 2
            continue
        if qlen == 1 and not allow_multiline and ch == "\n":
            return i
        if code.startswith(quote, i):
            if allow_multiline and qlen == 1 and i + 1 < n and code[i + 1] == quote:
                i += 2
                continue
            return i + qlen
        i += 1
    return n


def _strip_comments_and_docstrings(code: str, style: str) -> str:
    """Remove comments (and standalone Python docstrings) while preserving string literals."""
    out: list[str] = []
    n = len(code)
    i = 0
    bracket_depth = 0
    line_has_code = False

    while i < n:
        ch = code[i]

        if ch == "\n":
            out.append(ch)
            line_has_code = False
            i += 1
            continue

        if style == "python":
            prefix_len = 0
            low_pair = code[i : i + 2].lower()
            if low_pair in _PYTHON_STR_PREFIXES and i + 2 < n and code[i + 2] in ("'", '"'):
                prefix_len = 2
            elif ch.lower() in _PYTHON_STR_PREFIXES and i + 1 < n and code[i + 1] in ("'", '"'):
                if i == 0 or not (code[i - 1].isalnum() or code[i - 1] == "_"):
                    prefix_len = 1

            qpos = i + prefix_len
            if qpos < n and code[qpos] in ("'", '"') and (prefix_len > 0 or ch in ("'", '"')):
                qchar = code[qpos]
                delim = qchar * 3 if code.startswith(qchar * 3, qpos) else qchar
                end = _scan_quoted_literal(code, qpos, delim, allow_multiline=len(delim) == 3)
                out.append(code[i:end])
                line_has_code = True
                i = end
                continue
            if code.startswith("#", i):
                while i < n and code[i] != "\n":
                    i += 1
                continue

        else:  # c_like
            if ch in ('"', "`"):
                end = _scan_quoted_literal(code, i, ch, allow_multiline=(ch == "`"))
                out.append(code[i:end])
                line_has_code = True
                i = end
                continue
            if ch == "'":
                eol = code.find("\n", i + 1)
                limit = n if eol == -1 else eol
                end = _scan_quoted_literal(code, i, "'", allow_multiline=False)
                if end <= limit and end > i + 1 and code[end - 1] == "'":
                    out.append(code[i:end])
                    line_has_code = True
                    i = end
                    continue
            if code.startswith("//", i):
                while i < n and code[i] != "\n":
                    i += 1
                continue
            if code.startswith("/*", i):
                close = code.find("*/", i + 2)
                out.append(" ")
                i = n if close == -1 else close + 2
                continue

        if ch in "([{":
            bracket_depth += 1
        elif ch in ")]}":
            bracket_depth = max(0, bracket_depth - 1)
        if ch not in (" ", "\t", "\r"):
            line_has_code = True
        out.append(ch)
        i += 1

    return "".join(out)


def _compact_code_segment(seg: str, style: str = "c_like", is_preproc: bool = False) -> str:
    """Compact whitespace inside a non-string code segment without corrupting tokens."""
    collapsed = re.sub(r"[ \t]+", " ", seg)
    collapsed = re.sub(r" ([,\;\)\]\}:])", r"\1", collapsed)
    collapsed = re.sub(r"([\(\[\{,;: ]) ", lambda m: m.group(1), collapsed)

    if style == "c_like" and not is_preproc:
        collapsed = re.sub(r"\b(if|for|while|switch|catch) \(", r"\1(", collapsed)
        collapsed = re.sub(r" \{", "{", collapsed)

    for op in _COMPACT_ASSIGN_OPS:
        esc = re.escape(op)
        collapsed = re.sub(rf"(?<![=!<>/+\-*%&|^~]) {esc}(?!=)", op, collapsed)
        collapsed = re.sub(rf"(?<![=!<>/+\-*%&|^~]){esc} (?![=<>])", op, collapsed)

    for op in _COMPACT_BIN_OPS:
        esc = re.escape(op)
        collapsed = re.sub(
            rf"(?<=[A-Za-z0-9_)\]\}}\"']) {esc} (?=[A-Za-z0-9_(\[\{{\"'!])",
            op,
            collapsed,
        )
    return collapsed


def _compact_line_preserving_strings(line: str, style: str) -> str:
    """Compact a single line's whitespace while preserving string literals."""
    if style == "python":
        out = []
        i = 0
        n = len(line)
        while i < n:
            ch = line[i]
            if ch in ("'", '"'):
                prefix_len = 0
                low_pair = line[i : i + 2].lower()
                if low_pair in _PYTHON_STR_PREFIXES and i + 2 < n and line[i + 2] in ("'", '"'):
                    prefix_len = 2
                elif ch.lower() in _PYTHON_STR_PREFIXES and i + 1 < n and line[i + 1] in ("'", '"'):
                    if i == 0 or not (line[i - 1].isalnum() or line[i - 1] == "_"):
                        prefix_len = 1
                qpos = i + prefix_len
                if qpos < n and line[qpos] in ("'", '"') and (prefix_len > 0 or ch in ("'", '"')):
                    qchar = line[qpos]
                    delim = qchar * 3 if line.startswith(qchar * 3, qpos) else qchar
                    end = _scan_quoted_literal(line, qpos, delim, allow_multiline=len(delim) == 3)
                    out.append(line[i:end])
                    i = end
                    continue
            if ch in (" ", "\t"):
                if out and out[-1] not in (" ", "\t"):
                    out.append(" ")
                i += 1
                continue
            out.append(ch)
            i += 1
        return "".join(out)
    else:
        out = []
        i = 0
        n = len(line)
        while i < n:
            ch = line[i]
            if ch in ('"', "`"):
                end = _scan_quoted_literal(line, i, ch, allow_multiline=(ch == "`"))
                out.append(line[i:end])
                i = end
                continue
            if ch == "'":
                eol = line.find("\n", i + 1)
                limit = n if eol == -1 else eol
                end = _scan_quoted_literal(line, i, "'", allow_multiline=False)
                if end <= limit and end > i + 1 and line[end - 1] == "'":
                    out.append(line[i:end])
                    i = end
                    continue
            if ch in (" ", "\t"):
                if out and out[-1] not in (" ", "\t"):
                    out.append(" ")
                i += 1
                continue
            out.append(ch)
            i += 1
        return "".join(out)


def compact_code_for_paste(code: str, language: str = "") -> str:
    """Strip comments/docstrings and collapse whitespace while preserving tokens and string literals."""
    style = _detect_code_comment_style(code, language)
    code = _strip_comments_and_docstrings(code, style)
    lines = code.splitlines(keepends=True)
    result_lines: list[str] = []
    for line in lines:
        stripped = line.rstrip("\n\r")
        if stripped.strip() == "":
            continue
        compacted = _compact_line_preserving_strings(stripped, style)
        result_lines.append(compacted)
    return "\n".join(result_lines)


def get_provider_config(provider: str) -> ProviderConfig:
    try:
        return PROVIDERS[provider]
    except KeyError:
        raise ValueError(f"Unknown provider: {provider}")


def get_api_key_from_env(provider: str) -> str | None:
    cfg = get_provider_config(provider)
    if not cfg.requires_key:
        return None
    return os.environ.get(cfg.env_var)


def _build_client(
    provider: str,
    api_key: str | None,
    timeout_seconds: float,
) -> tuple[ProviderConfig, Any]:
    """Validate credentials and construct an OpenAI-compatible client."""
    cfg = get_provider_config(provider)
    resolved_key = (
        api_key if api_key is not None else get_api_key_from_env(provider=cfg.id)
    ).strip()

    if cfg.requires_key and not resolved_key:
        raise AIClientError(
            f"Missing API key for {cfg.label}. Open Settings to enter your key."
        )
    if not cfg.requires_key and not resolved_key:
        resolved_key = "ollama"

    effective_timeout = max(timeout_seconds, 120.0) if cfg.id == "ollama" else timeout_seconds
    client_kwargs: dict[str, Any] = {
        "api_key": resolved_key,
        "timeout": effective_timeout,
        "max_retries": 0 if cfg.id == "ollama" else 1,
    }
    if cfg.base_url:
        client_kwargs["base_url"] = cfg.base_url

    OpenAI = _ensure_openai_imported()['OpenAI']
    return cfg, OpenAI(**client_kwargs)


class AIClientError(Exception):
    """User-facing error from AI client operations."""


def _translate_api_error(cfg: ProviderConfig, exc: Exception) -> AIClientError:
    """Convert SDK exceptions into clear, user-facing AIClientError messages."""
    classes = _ensure_openai_imported()
    APIConnectionError = classes['APIConnectionError']
    APIError = classes['APIError']
    APITimeoutError = classes['APITimeoutError']
    AuthenticationError = classes['AuthenticationError']
    RateLimitError = classes['RateLimitError']
    
    if isinstance(exc, AuthenticationError):
        return AIClientError(f"Invalid API key for {cfg.label}. Please check Settings.")
    if isinstance(exc, RateLimitError):
        msg_lower = str(exc).lower()
        if "insufficient_quota" in msg_lower or "quota" in msg_lower or "billing" in msg_lower:
            return AIClientError(
                f"{cfg.label} has no API quota/credits left. Add billing or switch to Ollama / Gemini in Settings."
            )
        return AIClientError(f"{cfg.label} rate limit exceeded. Wait a few seconds and try again.")
    if isinstance(exc, APITimeoutError):
        return AIClientError(f"{cfg.label} request timed out. Try again or check connection.")
    if isinstance(exc, APIConnectionError):
        if cfg.id == "ollama":
            return AIClientError(
                "Ollama is not running on this PC.\n"
                "Install Ollama (https://ollama.com) and run: ollama pull qwen2.5:3b"
            )
        return AIClientError(f"Could not reach {cfg.label}. Check your internet connection.")
    if isinstance(exc, APIError):
        detail = f"{exc} {getattr(exc, 'body', '')}".lower()
        if cfg.id == "ollama" and ("not found" in detail or "404" in detail):
            return AIClientError(
                "Ollama model not downloaded yet.\nRun in terminal: ollama pull qwen2.5:3b"
            )
        if "api_key_invalid" in detail or "api key not valid" in detail:
            return AIClientError(f"Invalid API key for {cfg.label}. Please check Settings.")
        return AIClientError(f"{cfg.label} API error: {exc.message}")
    return AIClientError(f"Unexpected error calling {cfg.label}: {exc}")


def ensure_ollama_running() -> None:
    """Best-effort ensure Ollama is running (Windows)."""
    if sys.platform.startswith("win"):
        try:
            subprocess.run(
                ["ollama", "serve"],
                capture_output=True,
                timeout=2,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except Exception:
            pass


def list_ollama_models() -> list[str]:
    """Query local Ollama for available models."""
    try:
        result = subprocess.run(
            ["ollama", "list"],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform.startswith("win") else 0,
        )
        lines = result.stdout.strip().splitlines()
        models = []
        for line in lines[1:]:
            parts = line.split()
            if parts:
                models.append(parts[0])
        return models
    except Exception:
        return []


def list_provider_models(
    provider: str = DEFAULT_PROVIDER,
    api_key: str | None = None,
    timeout_seconds: float = 10.0,
) -> list[str]:
    """Query the configured provider for its live list of models."""
    cfg = get_provider_config(provider)
    if cfg.id == "ollama":
        ensure_ollama_running()
        return list_ollama_models()

    cfg, client = _build_client(provider, api_key, timeout_seconds)
    try:
        listing = client.models.list()
    except Exception as exc:
        raise _translate_api_error(cfg, exc) from exc

    data = getattr(listing, "data", None) or []
    return [str(m.id) for m in data if getattr(m, "id", None)]


def warmup_ollama_model(model: str = DEFAULT_MODEL) -> None:
    """Send a tiny dummy request to warm up the Ollama model."""
    try:
        cfg, client = _build_client("ollama", None, 10.0)
        client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "ping"}],
            max_tokens=1,
            temperature=0,
        )
    except Exception:
        pass


def _prepare_image_data_urls(
    image_data_urls: list[str],
    max_width: int,
    quality: int,
) -> list[str]:
    """Resize and re-encode images if they exceed size limits."""
    from capture import compress_image_to_jpeg, encode_jpeg_data_url
    
    processed = []
    for url in image_data_urls:
        if url.startswith("data:image"):
            processed.append(url)
        else:
            # Assume it's a file path or raw data
            pass
    return processed


def analyze_mcq_data_url(
    image_data_url: str,
    api_key: str | None = None,
    model: str = DEFAULT_MODEL,
    provider: str = DEFAULT_PROVIDER,
    ocr_text: str | None = None,
    timeout_seconds: float = 45.0,
) -> dict[str, str]:
    """Analyze a single screenshot for MCQs."""
    cfg, client = _build_client(provider, api_key, timeout_seconds)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "Find all MCQs in this image."},
                {"type": "image_url", "image_url": {"url": image_data_url}},
            ],
        },
    ]
    if ocr_text:
        messages[1]["content"].insert(0, {"type": "text", "text": f"OCR text:\n{ocr_text}\n\n"})

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0,
            max_tokens=2048,
            response_format={"type": "json_object"},
        )
    except Exception as exc:
        raise _translate_api_error(cfg, exc) from exc

    content = response.choices[0].message.content
    if not content:
        raise AIClientError("Empty response from AI.")
    import json
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        match = _CODE_FENCE_RE.search(content)
        if match:
            data = json.loads(match.group(1))
        else:
            raise AIClientError(f"Failed to parse JSON response: {content[:200]}")
    if "error" in data:
        raise AIClientError(data["error"])
    if "answers" not in data:
        raise AIClientError("Unexpected response format: missing 'answers' key.")
    return {"answers": data["answers"]}


def analyze_mcq_data_urls(
    image_data_urls: list[str],
    api_key: str | None = None,
    model: str = DEFAULT_MODEL,
    provider: str = DEFAULT_PROVIDER,
    ocr_texts: list[str] | None = None,
    timeout_seconds: float = 60.0,
) -> dict[str, str]:
    """Analyze multiple screenshots for MCQs (multi-page quiz)."""
    cfg, client = _build_client(provider, api_key, timeout_seconds)
    content = []
    for i, url in enumerate(image_data_urls):
        content.append({"type": "text", "text": f"Page {i + 1}:"})
        content.append({"type": "image_url", "image_url": {"url": url}})
        if ocr_texts and i < len(ocr_texts) and ocr_texts[i]:
            content.append({"type": "text", "text": f"OCR text (Page {i + 1}):\n{ocr_texts[i]}\n"})
    content.insert(0, {"type": "text", "text": "Find all MCQs across all pages."})
    messages = [
        {"role": "system", "content": MULTI_PAGE_MCQ_SYSTEM_PROMPT},
        {"role": "user", "content": content},
    ]

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0,
            max_tokens=4096,
            response_format={"type": "json_object"},
        )
    except Exception as exc:
        raise _translate_api_error(cfg, exc) from exc

    content_str = response.choices[0].message.content
    if not content_str:
        raise AIClientError("Empty response from AI.")
    import json
    try:
        data = json.loads(content_str)
    except json.JSONDecodeError:
        match = _CODE_FENCE_RE.search(content_str)
        if match:
            data = json.loads(match.group(1))
        else:
            raise AIClientError(f"Failed to parse JSON response: {content_str[:200]}")
    if "error" in data:
        raise AIClientError(data["error"])
    if "answers" not in data:
        raise AIClientError("Unexpected response format: missing 'answers' key.")
    return {"answers": data["answers"]}


def solve_theory_data_url(
    image_data_url: str,
    api_key: str | None = None,
    model: str = DEFAULT_MODEL,
    provider: str = DEFAULT_PROVIDER,
    ocr_text: str | None = None,
    timeout_seconds: float = 60.0,
) -> str:
    """Analyze a screenshot for a theory/descriptive question."""
    cfg, client = _build_client(provider, api_key, timeout_seconds)
    content = [
        {"type": "text", "text": "Answer the theory question in this image."},
        {"type": "image_url", "image_url": {"url": image_data_url}},
    ]
    if ocr_text:
        content.insert(0, {"type": "text", "text": f"OCR text:\n{ocr_text}\n\n"})
    messages = [
        {"role": "system", "content": THEORY_SYSTEM_PROMPT},
        {"role": "user", "content": content},
    ]

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.1,
            max_tokens=4096,
        )
    except Exception as exc:
        raise _translate_api_error(cfg, exc) from exc

    return response.choices[0].message.content or ""


def solve_coding_data_urls(
    image_data_urls: list[str],
    api_key: str | None = None,
    model: str = DEFAULT_MODEL,
    provider: str = DEFAULT_PROVIDER,
    ocr_texts: list[str] | None = None,
    timeout_seconds: float = 90.0,
) -> dict[str, str]:
    """Solve a coding problem from one or more screenshots."""
    cfg, client = _build_client(provider, api_key, timeout_seconds)
    content = []
    for i, url in enumerate(image_data_urls):
        content.append({"type": "text", "text": f"Screenshot {i + 1}:"})
        content.append({"type": "image_url", "image_url": {"url": url}})
        if ocr_texts and i < len(ocr_texts) and ocr_texts[i]:
            content.append({"type": "text", "text": f"OCR text ({i + 1}):\n{ocr_texts[i]}\n"})
    content.insert(0, {"type": "text", "text": "Solve this coding problem."})
    messages = [
        {"role": "system", "content": CODE_SYSTEM_PROMPT},
        {"role": "user", "content": content},
    ]

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.1,
            max_tokens=4096,
        )
    except Exception as exc:
        raise _translate_api_error(cfg, exc) from exc

    content_str = response.choices[0].message.content or ""
    
    # Parse the response: Language: <language>\n```<lang>\n<code>\n```\n<explanation>
    language = ""
    code = ""
    explanation = ""
    
    # Extract language
    lang_match = _LANG_LINE_RE.search(content_str)
    if lang_match:
        language = lang_match.group(1).strip()
    
    # Extract code from code block
    code_match = _ANY_CODE_BLOCK_RE.search(content_str)
    if code_match:
        code = code_match.group(2).strip()
        if not language:
            language = code_match.group(1).strip()
    
    # Extract explanation (text after the code block)
    if code_match:
        explanation = content_str[code_match.end():].strip()
    else:
        explanation = content_str.strip()
    
    if not code:
        # If no code block found, check for NO_CODING_QUESTION
        if "NO_CODING_QUESTION" in content_str:
            return {"error": "No coding question found in the screenshots."}
        return {"error": "AI did not return code in expected format."}
    
    return {"code": code, "language": language, "explanation": explanation}


def fix_code_error_data_urls(
    image_data_urls: list[str],
    previous_code: str,
    error_context: str | None = None,
    api_key: str | None = None,
    model: str = DEFAULT_MODEL,
    provider: str = DEFAULT_PROVIDER,
    ocr_texts: list[str] | None = None,
    timeout_seconds: float = 90.0,
) -> dict[str, str]:
    """Debug and fix code based on error screenshot."""
    cfg, client = _build_client(provider, api_key, timeout_seconds)
    content = [
        {"type": "text", "text": f"Previous code:\n{previous_code}\n"},
    ]
    if error_context:
        content.append({"type": "text", "text": f"Error context:\n{error_context}\n"})
    for i, url in enumerate(image_data_urls):
        content.append({"type": "text", "text": f"Error screenshot {i + 1}:"})
        content.append({"type": "image_url", "image_url": {"url": url}})
        if ocr_texts and i < len(ocr_texts) and ocr_texts[i]:
            content.append({"type": "text", "text": f"OCR text ({i + 1}):\n{ocr_texts[i]}\n"})
    content.insert(0, {"type": "text", "text": "Identify the bug and provide the minimal fix."})
    messages = [
        {"role": "system", "content": FIX_SYSTEM_PROMPT},
        {"role": "user", "content": content},
    ]

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0,
            max_tokens=4096,
        )
    except Exception as exc:
        raise _translate_api_error(cfg, exc) from exc

    content_str = response.choices[0].message.content or ""
    cause_match = _CAUSE_LINE_RE.search(content_str)
    cause = cause_match.group(1).strip() if cause_match else "Unknown cause"
    fixes = []
    for fix_match in _FIX_BLOCK_RE.finditer(content_str):
        fixes.append({"label": fix_match.group(1).strip(), "code": fix_match.group(2).strip()})
    if not fixes:
        raise AIClientError("AI did not return a code fix.")
    return {"cause": cause, "fixes": fixes}


def ask_text_prompt(
    prompt: str,
    api_key: str | None = None,
    model: str = DEFAULT_MODEL,
    provider: str = DEFAULT_PROVIDER,
    timeout_seconds: float = 60.0,
) -> str:
    """Ask a plain-text question to the AI."""
    cfg, client = _build_client(provider, api_key, timeout_seconds)
    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": prompt},
    ]
    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.3,
            max_tokens=2048,
        )
    except Exception as exc:
        raise _translate_api_error(cfg, exc) from exc
    return response.choices[0].message.content or ""