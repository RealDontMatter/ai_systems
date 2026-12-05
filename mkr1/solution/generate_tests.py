#!/usr/bin/env python3
"""Генератор модульних тестів Google Test для C++ проєктів за допомогою AI.

Рівень AI-рішення: Рівень 1 (Prompt / AI API).
Скрипт знаходить C++ модулі у директорії `src/` вказаного проєкту,
надсилає вихідний код до OpenAI-сумісного API (або локального Ollama)
та зберігає згенеровані Google Test файли у директорію `tests/`.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SOURCE_EXTENSIONS = (".cpp", ".cc", ".cxx")
HEADER_EXTENSIONS = (".h", ".hpp", ".hh", ".hxx")
IGNORED_DIR_NAMES = {
    ".git",
    ".hg",
    ".svn",
    ".vscode",
    ".idea",
    "build",
    "out",
    "dist",
    "third_party",
    "vendor",
    "external",
    "node_modules",
    "__pycache__",
}

DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_CLOUD_MODEL = "gpt-4o-mini"
DEFAULT_MAX_CHARS = 40_000
DEFAULT_TIMEOUT_SEC = 300
DEFAULT_OLLAMA_NUM_GPU = 0  # 0 = лише оперативна пам'ять (CPU-only), без використання GPU
DEFAULT_OLLAMA_NUM_CTX = 8192

SYSTEM_PROMPT = """\
You are an expert C++17 software engineer specializing in unit testing with Google Test (GTest).
Your task is to generate a clean, thorough, compilable C++17 unit test file for the provided C++ module.

Strict requirements:
1. Output ONLY a single ```cpp ... ``` code block containing the complete C++ test file, with no prose before or after it.
2. Include `<gtest/gtest.h>`, the appropriate header(s) for the module under test, and any standard library headers used in tests (`<stdexcept>`, `<string>`, `<vector>`, `<cmath>`, `<limits>`, etc.).
3. Do NOT define `int main(...)` — tests are linked against `GTest::gtest_main`.
4. Test ONLY public classes, structs, functions, methods, templates, and constants that actually exist in the provided code. Never invent non-existent APIs and never access `private` or `protected` members.
5. Cover:
   - normal / typical inputs (happy path);
   - boundary and edge cases (zero, negative numbers, empty strings/containers, single-element inputs, boundary thresholds);
   - error handling and exceptions (`EXPECT_THROW`, `EXPECT_NO_THROW`) when the code throws exceptions or validates arguments.
6. Carefully trace the exact C++ implementation line-by-line (e.g., character checks like `std::isalnum`, loop bounds, rounding, edge conditions) so every expected value in `EXPECT_*` matches the real behavior of the provided code.
7. Use `EXPECT_DOUBLE_EQ`, `EXPECT_FLOAT_EQ`, or `EXPECT_NEAR` for floating-point comparisons instead of `EXPECT_EQ`.
8. Give every `TEST(SuiteName, TestName)` a unique `(SuiteName, TestName)` pair with no underscores (`_`) in `SuiteName` or `TestName`. Never repeat a test name and never write incomplete or commented-out `TEST(...)` macros.
9. Verify every statement has balanced parentheses, valid C++17 syntax, and exact identifier spelling matching the source code.
"""


@dataclasses.dataclass(frozen=True)
class CppModule:
    """Представлення одного логічного C++ модуля (реалізація та/або заголовок)."""

    name: str
    rel_dir: Path
    source_file: Path | None
    header_file: Path | None
    include_hint: str | None

    @property
    def output_rel_path(self) -> Path:
        return self.rel_dir / f"test_{self.name}.cpp"

    @property
    def files(self) -> list[Path]:
        result: list[Path] = []
        if self.header_file is not None:
            result.append(self.header_file)
        if self.source_file is not None:
            result.append(self.source_file)
        return result


@dataclasses.dataclass
class GenerationResult:
    """Результат генерації тестів для одного модуля."""

    module_rel: str
    output_file: str
    status: str  # "generated" | "skipped" | "error"
    duration_sec: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    syntax_ok: bool | None = None
    message: str = ""


def load_dotenv_file(dotenv_path: Path) -> None:
    """Завантажує змінні з .env файлу без перезапису вже встановлених змінних середовища."""
    if not dotenv_path.is_file():
        return
    try:
        content = dotenv_path.read_text(encoding="utf-8")
    except OSError:
        return

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


def load_environment() -> None:
    """Підвантажує локальні .env файли (якщо існують) у поточній папці або папці скрипта."""
    script_dir = Path(__file__).resolve().parent
    for candidate in (Path.cwd() / ".env", script_dir / ".env"):
        load_dotenv_file(candidate)


def resolve_project_paths(
    input_dir: Path,
    explicit_output_dir: Path | None,
) -> tuple[Path, Path, Path | None, Path]:
    """Визначає корінь проєкту, директорію `src`, опційну `include` та директорію `tests`."""
    resolved = input_dir.resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"Вказана директорія не існує: {resolved}")
    if not resolved.is_dir():
        raise NotADirectoryError(f"Вказаний шлях не є директорією: {resolved}")

    candidate_src = resolved / "src"
    if candidate_src.is_dir():
        project_root = resolved
        src_dir = candidate_src
        default_tests_dir = project_root / "tests"
    elif resolved.name == "src":
        project_root = resolved.parent
        src_dir = resolved
        default_tests_dir = project_root / "tests"
    else:
        project_root = resolved
        src_dir = resolved
        default_tests_dir = project_root / "tests"

    include_dir = project_root / "include"
    if not include_dir.is_dir():
        include_dir = None

    output_dir = explicit_output_dir.resolve() if explicit_output_dir else default_tests_dir
    return project_root, src_dir, include_dir, output_dir


def is_ignored_path(path: Path, root: Path, output_dir: Path) -> bool:
    """Перевіряє, чи шлях належить до службових/вихідних папок або вже є тестовим файлом."""
    try:
        path.resolve().relative_to(output_dir.resolve())
        return True
    except ValueError:
        pass

    rel_parts = path.relative_to(root).parts[:-1]
    for part in rel_parts:
        if part in IGNORED_DIR_NAMES or part.startswith("cmake-build-") or part == "tests":
            return True

    stem_lower = path.stem.lower()
    if stem_lower.startswith("test_") or stem_lower.endswith(("_test", "_tests")):
        return True

    return False


def find_matching_header(
    stem: str,
    rel_dir: Path,
    src_dir: Path,
    include_dir: Path | None,
    all_headers: list[Path],
) -> tuple[Path | None, str | None]:
    """Шукає заголовковий файл, що відповідає файлу реалізації C++."""
    # 1. У тій самій підпапці всередині src/
    for ext in HEADER_EXTENSIONS:
        candidate = src_dir / rel_dir / f"{stem}{ext}"
        if candidate.is_file():
            include_rel = (rel_dir / f"{stem}{ext}").as_posix()
            return candidate, include_rel

    # 2. У відповідній підпапці всередині include/ (включно з include/<project>/<stem>.h)
    if include_dir is not None:
        for ext in HEADER_EXTENSIONS:
            direct = include_dir / rel_dir / f"{stem}{ext}"
            if direct.is_file():
                include_rel = (rel_dir / f"{stem}{ext}").as_posix()
                return direct, include_rel

        matches = [h for h in all_headers if h.stem == stem and include_dir in h.parents]
        if len(matches) == 1:
            header = matches[0]
            return header, header.relative_to(include_dir).as_posix()

    # 3. Єдиний збіг за назвою у межах src/
    src_matches = [h for h in all_headers if h.stem == stem and src_dir in h.parents]
    if len(src_matches) == 1:
        header = src_matches[0]
        return header, header.relative_to(src_dir).as_posix()

    return None, None


def discover_cpp_modules(
    src_dir: Path,
    include_dir: Path | None,
    output_dir: Path,
    include_main: bool = False,
) -> tuple[list[CppModule], list[Path]]:
    """Знаходить C++ модулі у `src/` та групує `.cpp` файли з відповідними заголовками."""
    source_files: list[Path] = []
    src_headers: list[Path] = []
    skipped_entrypoints: list[Path] = []

    for file_path in sorted(src_dir.rglob("*")):
        if not file_path.is_file():
            continue
        if is_ignored_path(file_path, src_dir, output_dir):
            continue
        suffix = file_path.suffix.lower()
        if suffix in SOURCE_EXTENSIONS:
            if not include_main and file_path.stem.lower() == "main":
                skipped_entrypoints.append(file_path)
                continue
            source_files.append(file_path)
        elif suffix in HEADER_EXTENSIONS:
            src_headers.append(file_path)

    include_headers: list[Path] = []
    if include_dir is not None:
        for file_path in sorted(include_dir.rglob("*")):
            if not file_path.is_file():
                continue
            if is_ignored_path(file_path, include_dir, output_dir):
                continue
            if file_path.suffix.lower() in HEADER_EXTENSIONS:
                include_headers.append(file_path)

    all_headers = src_headers + include_headers
    paired_headers: set[Path] = set()
    modules: list[CppModule] = []

    for src_file in source_files:
        rel_dir = src_file.relative_to(src_dir).parent
        stem = src_file.stem
        header_file, include_hint = find_matching_header(
            stem=stem,
            rel_dir=rel_dir,
            src_dir=src_dir,
            include_dir=include_dir,
            all_headers=all_headers,
        )
        if header_file is not None:
            paired_headers.add(header_file.resolve())
        modules.append(
            CppModule(
                name=stem,
                rel_dir=rel_dir,
                source_file=src_file,
                header_file=header_file,
                include_hint=include_hint,
            )
        )

    # Додаємо header-only модулі з src/ та include/, які не мають парного .cpp
    for header_file in src_headers:
        if header_file.resolve() in paired_headers:
            continue
        rel_dir = header_file.relative_to(src_dir).parent
        include_hint = header_file.relative_to(src_dir).as_posix()
        modules.append(
            CppModule(
                name=header_file.stem,
                rel_dir=rel_dir,
                source_file=None,
                header_file=header_file,
                include_hint=include_hint,
            )
        )

    if include_dir is not None:
        for header_file in include_headers:
            if header_file.resolve() in paired_headers:
                continue
            rel_dir = header_file.relative_to(include_dir).parent
            include_hint = header_file.relative_to(include_dir).as_posix()
            modules.append(
                CppModule(
                    name=header_file.stem,
                    rel_dir=rel_dir,
                    source_file=None,
                    header_file=header_file,
                    include_hint=include_hint,
                )
            )

    return modules, skipped_entrypoints


def build_user_prompt(module: CppModule, project_root: Path) -> str:
    """Формує користувацький промпт із вихідним кодом модуля C++."""
    parts: list[str] = [
        f"Generate Google Test unit tests for the C++ module `{module.name}`.",
        f"Target test file path: `tests/{module.output_rel_path.as_posix()}`.",
    ]
    if module.include_hint:
        parts.append(f'Use `#include "{module.include_hint}"` to include the module declaration.')
    else:
        parts.append(
            "Note: This implementation file has no separate header file. "
            "Declare matching function prototypes / forward declarations in the test file as needed."
        )

    parts.append("\nSource files of the module:")
    for file_path in module.files:
        try:
            rel_label = file_path.relative_to(project_root).as_posix()
        except ValueError:
            rel_label = file_path.name
        code = file_path.read_text(encoding="utf-8", errors="replace")
        parts.append(f"\n--- FILE: {rel_label} ---\n```cpp\n{code}\n```")

    return "\n".join(parts)


def postprocess_gtest_code(code: str) -> str:
    """Додає базові заголовки `<gtest/gtest.h>` та `<stdexcept>`, якщо мала локальна модель пропустила їх."""
    stripped = code.strip()
    if not stripped:
        return ""

    missing_includes: list[str] = []
    has_gtest_macros = any(token in stripped for token in ("TEST(", "TEST_F(", "TEST_P(", "EXPECT_", "ASSERT_"))
    if has_gtest_macros and "gtest/gtest.h" not in stripped:
        missing_includes.append("#include <gtest/gtest.h>")

    std_exceptions = (
        "invalid_argument",
        "domain_error",
        "out_of_range",
        "overflow_error",
        "underflow_error",
        "runtime_error",
        "logic_error",
    )
    if any(exc_name in stripped for exc_name in std_exceptions) and "<stdexcept>" not in stripped:
        missing_includes.append("#include <stdexcept>")

    if missing_includes:
        return "\n".join(missing_includes) + "\n" + stripped + "\n"
    return stripped + "\n"


def extract_cpp_code(raw_response: str) -> str:
    """Очищує відповідь LLM від блоків міркувань `<think>` та Markdown-обгорток."""
    cleaned = re.sub(r"<think>.*?</think>", "", raw_response, flags=re.DOTALL)
    if "<think>" in cleaned:
        cleaned = cleaned.split("<think>", 1)[0]
    cleaned = cleaned.strip()

    fence_pattern = re.compile(r"```(?:cpp|c\+\+|cxx|cc|c)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
    blocks = [match.strip() for match in fence_pattern.findall(cleaned) if match.strip()]
    if blocks:
        gtest_blocks = [b for b in blocks if "gtest" in b or "TEST" in b]
        selected = max(gtest_blocks or blocks, key=len)
        return postprocess_gtest_code(selected)

    # На випадок якщо модель обгорнула код без назви мови або повернула чистий код
    cleaned = re.sub(r"^```[a-zA-Z0-9_+]*\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return postprocess_gtest_code(cleaned)


def is_local_ollama_url(base_url: str) -> bool:
    """Визначає, чи вказує URL на локальний сервер Ollama."""
    lowered = base_url.lower()
    return "localhost:11434" in lowered or "127.0.0.1:11434" in lowered or "0.0.0.0:11434" in lowered


def normalize_ollama_root_url(base_url: str) -> str:
    """Повертає кореневий URL сервера Ollama (без суфікса `/v1` або `/api`)."""
    cleaned = base_url.rstrip("/")
    for suffix in ("/v1", "/api"):
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)]
    return cleaned.rstrip("/")


def detect_ollama_model(base_url: str, timeout_sec: int = 10) -> str | None:
    """Отримує доступну локальну модель з Ollama, якщо модель не задано явно."""
    ollama_root = normalize_ollama_root_url(base_url)
    tags_url = f"{ollama_root}/api/tags"
    req = urllib.request.Request(tags_url, method="GET")
    model_ids: list[str] = []

    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        models_raw = payload.get("models")
        if isinstance(models_raw, list):
            model_ids = [
                str(item.get("name", "")).strip()
                for item in models_raw
                if isinstance(item, dict) and item.get("name")
            ]
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        model_ids = []

    if not model_ids:
        models_url = f"{ollama_root}/v1/models"
        req_v1 = urllib.request.Request(models_url, method="GET")
        try:
            with urllib.request.urlopen(req_v1, timeout=timeout_sec) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            data = payload.get("data")
            if isinstance(data, list):
                model_ids = [
                    str(item.get("id", "")).strip()
                    for item in data
                    if isinstance(item, dict) and item.get("id")
                ]
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
            return None

    if not model_ids:
        return None

    # Надаємо перевагу instruct/coder моделям (вони швидші на CPU в RAM без довгого режиму міркувань)
    for keyword in ("coder", "instruct"):
        for model_id in model_ids:
            if keyword in model_id.lower():
                return model_id
    return model_ids[0]


def resolve_int_setting(cli_value: int | None, env_name: str, default: int) -> int:
    """Визначає цілочисельне налаштування з CLI, змінної середовища або значення за замовчуванням."""
    if cli_value is not None:
        return cli_value
    raw = os.environ.get(env_name, "").strip()
    if raw:
        try:
            return int(raw)
        except ValueError as exc:
            raise ValueError(f"Некоректне ціле число у змінній {env_name}={raw!r}") from exc
    return default


def resolve_api_config(
    cli_base_url: str | None,
    cli_model: str | None,
    cli_provider: str | None = None,
) -> tuple[str, str | None, str, str]:
    """Визначає параметри підключення (base_url, api_key, model, provider)."""
    api_key = os.environ.get("AI_API_KEY") or os.environ.get("OPENAI_API_KEY") or None
    env_base_url = os.environ.get("AI_BASE_URL") or os.environ.get("OPENAI_BASE_URL") or None
    env_model = os.environ.get("AI_MODEL") or os.environ.get("OPENAI_MODEL") or None
    provider_pref = (cli_provider or os.environ.get("AI_PROVIDER") or "auto").strip().lower()
    if provider_pref not in ("auto", "ollama", "openai"):
        raise ValueError(
            f"Невідомий провайдер {provider_pref!r}. Допустимі значення: auto, ollama, openai."
        )

    if cli_base_url:
        base_url = cli_base_url
    elif env_base_url:
        base_url = env_base_url
    elif provider_pref == "ollama":
        base_url = DEFAULT_OLLAMA_BASE_URL
    elif api_key:
        base_url = DEFAULT_OPENAI_BASE_URL
    else:
        base_url = DEFAULT_OLLAMA_BASE_URL

    if provider_pref == "ollama":
        provider = "ollama"
    elif provider_pref == "openai":
        provider = "openai"
    else:
        provider = "ollama" if is_local_ollama_url(base_url) else "openai"

    if provider == "ollama":
        base_url = normalize_ollama_root_url(base_url)
    else:
        base_url = base_url.rstrip("/")

    if provider == "openai" and not api_key and not is_local_ollama_url(base_url):
        raise ValueError(
            "Не знайдено API-ключ для хмарного провайдера. "
            "Встановіть змінну середовища AI_API_KEY (або OPENAI_API_KEY) "
            "чи вкажіть локальний сервер Ollama (--provider ollama або --base-url http://localhost:11434)."
        )

    model = cli_model or env_model
    if not model:
        if provider == "ollama":
            detected = detect_ollama_model(base_url)
            if not detected:
                raise ValueError(
                    "Не вдалося автоматично визначити модель Ollama за адресою "
                    f"{base_url}. Перевірте, що Ollama запущено (`ollama serve`), "
                    "або передайте назву моделі через --model / AI_MODEL."
                )
            model = detected
        else:
            model = DEFAULT_CLOUD_MODEL

    return base_url, api_key, model, provider


def _send_json_post(
    endpoint: str,
    body: dict[str, object],
    headers: dict[str, str],
    timeout_sec: int,
) -> tuple[int, str]:
    """Надсилає POST JSON-запит і повертає (status_code, body_text) або піднімає помилку з'єднання."""
    encoded_body = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(endpoint, data=encoded_body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout_sec) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        err_payload = ""
        try:
            err_payload = exc.read().decode("utf-8", errors="replace")
        except Exception:
            err_payload = str(exc.reason)
        return exc.code, err_payload
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Помилка з'єднання з {endpoint}: {exc.reason}") from None
    except TimeoutError:
        raise RuntimeError(f"Перевищено час очікування відповіді ({timeout_sec} с)") from None


def _extract_http_error_message(status_code: int, raw_payload: str) -> str:
    """Формує читабельне повідомлення про HTTP-помилку з JSON-відповіді API/Ollama."""
    detail = ""
    try:
        parsed_err = json.loads(raw_payload)
        if isinstance(parsed_err, dict):
            err_field = parsed_err.get("error")
            if isinstance(err_field, dict):
                detail = str(err_field.get("message", ""))
            elif isinstance(err_field, str):
                detail = err_field
    except json.JSONDecodeError:
        detail = raw_payload.strip()[:300]
    return f"HTTP {status_code}: {detail or raw_payload.strip()[:300] or 'помилка запиту'}"


def call_ollama_chat(
    ollama_root_url: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    timeout_sec: int,
    num_gpu: int = DEFAULT_OLLAMA_NUM_GPU,
    num_ctx: int = DEFAULT_OLLAMA_NUM_CTX,
) -> tuple[str, dict[str, int]]:
    """Виконує запит до нативного Ollama `/api/chat` з примусовим керуванням CPU/RAM (`num_gpu=0`)."""
    endpoint = f"{ollama_root_url.rstrip('/')}/api/chat"
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    base_body: dict[str, object] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "stream": False,
        "options": {
            "num_gpu": num_gpu,
            "num_ctx": num_ctx,
            "temperature": temperature,
            "repeat_penalty": 1.05,
        },
    }
    model_lower = model.lower()
    if "instruct" not in model_lower and "coder" not in model_lower:
        base_body["think"] = False

    status_code, raw_data = _send_json_post(endpoint, base_body, headers, timeout_sec)
    if status_code == 400 and "think" in raw_data.lower():
        # Резервний виклик для старіших моделей Ollama, які не підтримують прапорець `think`
        fallback_body = dict(base_body)
        fallback_body.pop("think", None)
        status_code, raw_data = _send_json_post(endpoint, fallback_body, headers, timeout_sec)

    if status_code >= 400:
        raise RuntimeError(_extract_http_error_message(status_code, raw_data))

    try:
        parsed = json.loads(raw_data)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Некоректний JSON у відповіді Ollama: {exc}") from None

    message = parsed.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Ollama повернула порожній текст відповіді.")

    prompt_tokens = int(parsed.get("prompt_eval_count", 0) or 0)
    completion_tokens = int(parsed.get("eval_count", 0) or 0)
    usage = {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
    }
    return content, usage


def call_chat_completions(
    base_url: str,
    api_key: str | None,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    timeout_sec: int,
) -> tuple[str, dict[str, int]]:
    """Виконує запит до OpenAI-сумісного endpoint `/chat/completions`."""
    endpoint = f"{base_url.rstrip('/')}/chat/completions"
    body: dict[str, object] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
    }

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    status_code, raw_data = _send_json_post(endpoint, body, headers, timeout_sec)
    if status_code >= 400:
        raise RuntimeError(_extract_http_error_message(status_code, raw_data))

    try:
        parsed = json.loads(raw_data)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Некоректний JSON у відповіді API: {exc}") from None

    choices = parsed.get("choices")
    if not isinstance(choices, list) or not choices:
        raise RuntimeError("API повернув порожній список `choices`.")

    message = choices[0].get("message", {})
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("API повернув порожній текст відповіді.")

    usage_raw = parsed.get("usage") if isinstance(parsed.get("usage"), dict) else {}
    usage = {
        "prompt_tokens": int(usage_raw.get("prompt_tokens", 0) or 0),
        "completion_tokens": int(usage_raw.get("completion_tokens", 0) or 0),
        "total_tokens": int(usage_raw.get("total_tokens", 0) or 0),
    }
    if usage["total_tokens"] == 0:
        usage["total_tokens"] = usage["prompt_tokens"] + usage["completion_tokens"]

    return content, usage


def check_cpp_syntax(
    test_file: Path,
    src_dir: Path,
    include_dir: Path | None,
    compiler: str = "g++",
) -> tuple[bool, str]:
    """Опційно перевіряє синтаксис згенерованого C++ тесту через `g++ -fsyntax-only`."""
    compiler_path = shutil.which(compiler)
    if compiler_path is None:
        return False, f"Компілятор `{compiler}` не знайдено у PATH"

    cmd = [compiler_path, "-std=c++17", "-fsyntax-only", f"-I{src_dir}"]
    if include_dir is not None:
        cmd.append(f"-I{include_dir}")
    cmd.append(str(test_file))

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode == 0:
        return True, ""
    first_error = next(
        (line.strip() for line in proc.stderr.splitlines() if "error:" in line),
        proc.stderr.strip()[:200],
    )
    return False, first_error


def append_run_log(
    log_path: Path,
    project_root: Path,
    base_url: str,
    provider: str,
    model: str,
    num_gpu: int | None,
    total_duration_sec: float,
    results: list[GenerationResult],
) -> None:
    """Додає запис про прогін у JSONL-лог (без збереження ключів чи секретів)."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "project_root": str(project_root),
        "provider": provider,
        "base_url": base_url,
        "model": model,
        "ollama_num_gpu": num_gpu,
        "cpu_only": (num_gpu == 0) if num_gpu is not None else None,
        "duration_sec": round(total_duration_sec, 3),
        "generated_count": sum(1 for r in results if r.status == "generated"),
        "skipped_count": sum(1 for r in results if r.status == "skipped"),
        "error_count": sum(1 for r in results if r.status == "error"),
        "prompt_tokens": sum(r.prompt_tokens for r in results),
        "completion_tokens": sum(r.completion_tokens for r in results),
        "total_tokens": sum(r.total_tokens for r in results),
        "modules": [dataclasses.asdict(r) for r in results],
    }
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Генерація модульних тестів Google Test для C++ файлів у директорії src/ "
            "із збереженням результатів у директорію tests/."
        )
    )
    parser.add_argument(
        "directory",
        type=Path,
        help="Шлях до кореня C++ проєкту (з папкою src/) або безпосередньо до директорії з C++ файлами.",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Директорія для збереження згенерованих тестів (за замовчуванням: <проєкт>/tests).",
    )
    parser.add_argument(
        "-m",
        "--model",
        type=str,
        default=None,
        help="Назва моделі (також можна задати через AI_MODEL або OPENAI_MODEL).",
    )
    parser.add_argument(
        "--provider",
        choices=("auto", "ollama", "openai"),
        default=None,
        help="Провайдер API: auto (за замовчуванням), ollama (локально в RAM, CPU-only) або openai.",
    )
    parser.add_argument(
        "--base-url",
        type=str,
        default=None,
        help=(
            "Базовий URL сервера Ollama (http://localhost:11434) або OpenAI-сумісного API "
            "(https://api.openai.com/v1)."
        ),
    )
    parser.add_argument(
        "--num-gpu",
        type=int,
        default=None,
        help=(
            "Кількість шарів моделі на GPU для локальної Ollama "
            f"(за замовчуванням: {DEFAULT_OLLAMA_NUM_GPU} — лише оперативна пам'ять / CPU, без GPU)."
        ),
    )
    parser.add_argument(
        "--num-ctx",
        type=int,
        default=None,
        help=f"Розмір контекстного вікна для локальної Ollama (за замовчуванням: {DEFAULT_OLLAMA_NUM_CTX}).",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=0.1,
        help="Температура генерації (за замовчуванням: 0.1).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT_SEC,
        help=f"Таймаут запиту до API у секундах (за замовчуванням: {DEFAULT_TIMEOUT_SEC}).",
    )
    parser.add_argument(
        "--max-chars",
        type=int,
        default=DEFAULT_MAX_CHARS,
        help=f"Максимальний розмір коду одного модуля у символах (за замовчуванням: {DEFAULT_MAX_CHARS}).",
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Пропускати модулі, для яких файл тесту у tests/ вже існує.",
    )
    parser.add_argument(
        "--include-main",
        action="store_true",
        help="Не пропускати файли main.cpp під час генерації тестів.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Лише показати знайдені C++ модулі та цільові шляхи тестів без виклику AI API.",
    )
    parser.add_argument(
        "--check-syntax",
        action="store_true",
        help="Перевіряти синтаксис кожного згенерованого файлу локально через `g++ -std=c++17 -fsyntax-only`.",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=None,
        help="Опційний шлях до JSONL-файлу для логування статистики прогонів (наприклад, evidence/runs.jsonl).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    load_environment()
    args = parse_args(argv)

    try:
        project_root, src_dir, include_dir, output_dir = resolve_project_paths(
            args.directory, args.output
        )
    except (FileNotFoundError, NotADirectoryError) as exc:
        print(f"[ПОМИЛКА] {exc}", file=sys.stderr)
        return 1

    modules, skipped_entrypoints = discover_cpp_modules(
        src_dir=src_dir,
        include_dir=include_dir,
        output_dir=output_dir,
        include_main=args.include_main,
    )

    print(f"Проєкт:          {project_root}")
    print(f"Вхідна папка:    {src_dir}")
    if include_dir is not None:
        print(f"Заголовки:       {include_dir}")
    print(f"Вихідна папка:   {output_dir}")

    for entry in skipped_entrypoints:
        print(f"Пропущено точку входу: {entry.relative_to(project_root)} (використайте --include-main за потреби)")

    if not modules:
        print("[УВАГА] У вказаній директорії не знайдено C++ файлів для генерації тестів.")
        return 1

    print(f"Знайдено модулів: {len(modules)}")

    if args.dry_run:
        print("\nРежим --dry-run (без звернення до AI API):")
        for idx, mod in enumerate(modules, start=1):
            src_list = ", ".join(p.relative_to(project_root).as_posix() for p in mod.files)
            target_path = output_dir / mod.output_rel_path
            print(f"  [{idx}/{len(modules)}] {src_list} -> {target_path}")
        return 0

    try:
        base_url, api_key, model, provider = resolve_api_config(
            args.base_url, args.model, args.provider
        )
        num_gpu = resolve_int_setting(args.num_gpu, "AI_NUM_GPU", DEFAULT_OLLAMA_NUM_GPU)
        num_ctx = resolve_int_setting(args.num_ctx, "AI_NUM_CTX", DEFAULT_OLLAMA_NUM_CTX)
    except ValueError as exc:
        print(f"[ПОМИЛКА КОНФІГУРАЦІЇ] {exc}", file=sys.stderr)
        return 2

    print(f"Провайдер:       {provider}")
    print(f"AI Endpoint:     {base_url}")
    print(f"Модель:          {model}")
    if provider == "ollama":
        ram_note = (
            "лише оперативна пам'ять / CPU-only (GPU вимкнено)"
            if num_gpu == 0
            else f"GPU шарів: {num_gpu}"
        )
        print(f"Режим пам'яті:   {ram_note}, num_ctx={num_ctx}")
    print()

    output_dir.mkdir(parents=True, exist_ok=True)
    results: list[GenerationResult] = []
    run_started = time.perf_counter()

    for idx, mod in enumerate(modules, start=1):
        mod_label = (mod.rel_dir / mod.name).as_posix() if mod.rel_dir != Path(".") else mod.name
        target_file = output_dir / mod.output_rel_path

        if args.skip_existing and target_file.exists():
            print(f"[{idx}/{len(modules)}] {mod_label}: пропущено (вже існує {target_file.name})")
            results.append(
                GenerationResult(
                    module_rel=mod_label,
                    output_file=str(target_file),
                    status="skipped",
                    message="Файл тесту вже існує",
                )
            )
            continue

        total_chars = sum(
            len(p.read_text(encoding="utf-8", errors="replace")) for p in mod.files
        )
        if total_chars > args.max_chars:
            msg = f"Розмір модуля ({total_chars} симв.) перевищує ліміт --max-chars ({args.max_chars})"
            print(f"[{idx}/{len(modules)}] {mod_label}: пропущено ({msg})")
            results.append(
                GenerationResult(
                    module_rel=mod_label,
                    output_file=str(target_file),
                    status="skipped",
                    message=msg,
                )
            )
            continue

        print(f"[{idx}/{len(modules)}] Генерація тестів для `{mod_label}`...", end=" ", flush=True)
        started = time.perf_counter()
        user_prompt = build_user_prompt(mod, project_root)

        try:
            if provider == "ollama":
                raw_content, usage = call_ollama_chat(
                    ollama_root_url=base_url,
                    model=model,
                    system_prompt=SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    temperature=args.temperature,
                    timeout_sec=args.timeout,
                    num_gpu=num_gpu,
                    num_ctx=num_ctx,
                )
            else:
                raw_content, usage = call_chat_completions(
                    base_url=base_url,
                    api_key=api_key,
                    model=model,
                    system_prompt=SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    temperature=args.temperature,
                    timeout_sec=args.timeout,
                )
            test_code = extract_cpp_code(raw_content)
            if not test_code.strip():
                raise RuntimeError("Після очищення відповіді отримано порожній код.")

            target_file.parent.mkdir(parents=True, exist_ok=True)
            target_file.write_text(test_code, encoding="utf-8")
            elapsed = time.perf_counter() - started

            warning_parts: list[str] = []
            if "TEST" not in test_code and "gtest" not in test_code:
                warning_parts.append("у файлі не виявлено макросів TEST/gtest")

            syntax_ok: bool | None = None
            if args.check_syntax:
                syntax_ok, syntax_err = check_cpp_syntax(target_file, src_dir, include_dir)
                if not syntax_ok:
                    warning_parts.append(f"помилка синтаксису g++: {syntax_err}")

            warning_note = f" [попередження: {'; '.join(warning_parts)}]" if warning_parts else ""
            syntax_badge = ""
            if syntax_ok is True:
                syntax_badge = ", синтаксис OK"
            elif syntax_ok is False:
                syntax_badge = ", синтаксис FAIL"

            print(
                f"готово за {elapsed:.1f} с -> {target_file.relative_to(output_dir.parent) if output_dir.parent in target_file.parents else target_file}"
                f" (токенів: {usage['total_tokens']}{syntax_badge}){warning_note}"
            )
            results.append(
                GenerationResult(
                    module_rel=mod_label,
                    output_file=str(target_file),
                    status="generated",
                    duration_sec=round(elapsed, 3),
                    prompt_tokens=usage["prompt_tokens"],
                    completion_tokens=usage["completion_tokens"],
                    total_tokens=usage["total_tokens"],
                    syntax_ok=syntax_ok,
                    message="; ".join(warning_parts),
                )
            )
        except (RuntimeError, OSError) as exc:
            elapsed = time.perf_counter() - started
            print(f"ПОМИЛКА ({elapsed:.1f} с): {exc}", file=sys.stderr)
            results.append(
                GenerationResult(
                    module_rel=mod_label,
                    output_file=str(target_file),
                    status="error",
                    duration_sec=round(elapsed, 3),
                    message=str(exc),
                )
            )

    total_elapsed = time.perf_counter() - run_started
    generated_count = sum(1 for r in results if r.status == "generated")
    skipped_count = sum(1 for r in results if r.status == "skipped")
    error_count = sum(1 for r in results if r.status == "error")
    total_tokens = sum(r.total_tokens for r in results)

    if args.log_file is not None:
        try:
            append_run_log(
                log_path=args.log_file,
                project_root=project_root,
                base_url=base_url,
                provider=provider,
                model=model,
                num_gpu=num_gpu if provider == "ollama" else None,
                total_duration_sec=total_elapsed,
                results=results,
            )
            print(f"\nЛог прогону збережено до: {args.log_file}")
        except OSError as exc:
            print(f"\n[УВАГА] Не вдалося записати лог у {args.log_file}: {exc}", file=sys.stderr)

    print("\n--- Підсумок ---")
    print(f"Згенеровано:     {generated_count}")
    print(f"Пропущено:       {skipped_count}")
    print(f"Помилок:         {error_count}")
    if args.check_syntax and generated_count > 0:
        syntax_ok_count = sum(1 for r in results if r.syntax_ok is True)
        print(f"Синтаксис C++:   {syntax_ok_count}/{generated_count} без помилок g++")
    print(f"Загальний час:   {total_elapsed:.1f} с")
    print(f"Всього токенів:  {total_tokens}")
    print(
        "\n[ВАЖЛИВО] Згенеровані ШІ тести можуть містити неточні очікувані значення або неповне покриття. "
        "Обов'язково перегляньте код у `tests/` вручну та скомпілюйте/запустіть тести через Google Test "
        "перед використанням у проєкті."
    )

    return 0 if error_count == 0 else 3


if __name__ == "__main__":
    sys.exit(main())
