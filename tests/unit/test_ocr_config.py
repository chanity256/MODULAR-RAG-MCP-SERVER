"""OCR2: ingestion.ocr 配置解析与校验（离线，PDF_SCAN_OCR_FALLBACK_SPEC §3.3）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from core.settings import (
    ConfigError,
    IngestionOcrConfig,
    load_settings,
)

_MINIMAL_YAML = """\
llm:
  provider: azure
  model: gpt-4o
embedding:
  provider: openai
  model: text-embedding-3-small
vision_llm:
  provider: azure
  model: gpt-4o
vector_store:
  backend: chroma
retrieval:
  sparse_backend: bm25
  fusion_algorithm: rrf
rerank:
  backend: none
evaluation:
  backends: [custom]
"""


def _write(tmp_path: Path, extra: str) -> Path:
    path = tmp_path / "settings.yaml"
    path.write_text(_MINIMAL_YAML + extra, encoding="utf-8")
    return path


def test_ocr_missing_uses_defaults(tmp_path: Path):
    ocr = load_settings(_write(tmp_path, "")).ingestion.ocr
    assert ocr == IngestionOcrConfig()
    assert ocr.enabled is False
    assert ocr.backend == "paddleocr_http"
    assert ocr.base_url == "http://127.0.0.1:8586"
    assert ocr.api_token is None
    assert ocr.timeout_s == 180.0
    assert ocr.min_page_chars == 20
    assert ocr.skip_blank_pages is True
    assert ocr.on_error == "fallback"
    assert ocr.max_pages_per_request == 10
    assert ocr.dpi == 200
    assert ocr.lang == "ch"


def test_ocr_full_fields_parsed(tmp_path: Path):
    yaml_text = (
        "ingestion:\n"
        "  ocr:\n"
        "    enabled: true\n"
        "    backend: paddleocr_http\n"
        "    base_url: http://127.0.0.1:9000\n"
        "    api_token: secret-token\n"
        "    timeout_s: 60\n"
        "    min_page_chars: 5\n"
        "    skip_blank_pages: false\n"
        "    on_error: fail\n"
        "    max_pages_per_request: 4\n"
        "    dpi: 300\n"
        "    lang: en\n"
    )
    ocr = load_settings(_write(tmp_path, yaml_text)).ingestion.ocr
    assert ocr.enabled is True
    assert ocr.base_url == "http://127.0.0.1:9000"
    assert ocr.api_token == "secret-token"
    assert ocr.timeout_s == 60.0
    assert ocr.min_page_chars == 5
    assert ocr.skip_blank_pages is False
    assert ocr.on_error == "fail"
    assert ocr.max_pages_per_request == 4
    assert ocr.dpi == 300
    assert ocr.lang == "en"


def test_ocr_not_in_ingestion_extra(tmp_path: Path):
    yaml_text = "ingestion:\n  ocr:\n    dpi: 150\n"
    ingestion = load_settings(_write(tmp_path, yaml_text)).ingestion
    assert "ocr" not in ingestion.extra
    assert ingestion.ocr.dpi == 150


def test_ocr_disabled_missing_token_is_ok(tmp_path: Path):
    yaml_text = "ingestion:\n  ocr:\n    enabled: false\n"
    ocr = load_settings(_write(tmp_path, yaml_text)).ingestion.ocr
    assert ocr.enabled is False
    assert ocr.api_token is None


@pytest.mark.parametrize(
    "fragment,extra",
    [
        # enabled 严格布尔。
        ("ingestion.ocr.enabled", "ingestion:\n  ocr:\n    enabled: yes-please\n"),
        ("ingestion.ocr.enabled", "ingestion:\n  ocr:\n    enabled: 1\n"),
        # enabled=true 时 token 必填 / 不得为未展开占位符。
        ("api_token", "ingestion:\n  ocr:\n    enabled: true\n"),
        ("api_token", "ingestion:\n  ocr:\n    enabled: true\n    api_token: ${OCR_API_TOKEN}\n"),
        ("api_token", "ingestion:\n  ocr:\n    enabled: true\n    api_token: ''\n"),
        # base_url 合法性。
        ("base_url", "ingestion:\n  ocr:\n    base_url: ftp://127.0.0.1:8586\n"),
        ("base_url", "ingestion:\n  ocr:\n    base_url: ''\n"),
        # backend 白名单。
        ("backend", "ingestion:\n  ocr:\n    backend: cloud_ocr\n"),
        # on_error 白名单。
        ("on_error", "ingestion:\n  ocr:\n    on_error: retry\n"),
        # dpi 范围与类型。
        ("dpi", "ingestion:\n  ocr:\n    dpi: 71\n"),
        ("dpi", "ingestion:\n  ocr:\n    dpi: 601\n"),
        ("dpi", "ingestion:\n  ocr:\n    dpi: true\n"),
        ("dpi", "ingestion:\n  ocr:\n    dpi: 200.5\n"),
        # min_page_chars / max_pages_per_request / timeout_s。
        ("min_page_chars", "ingestion:\n  ocr:\n    min_page_chars: -1\n"),
        ("max_pages_per_request", "ingestion:\n  ocr:\n    max_pages_per_request: 0\n"),
        ("timeout_s", "ingestion:\n  ocr:\n    timeout_s: 0\n"),
        ("timeout_s", "ingestion:\n  ocr:\n    timeout_s: -5\n"),
        ("timeout_s", "ingestion:\n  ocr:\n    timeout_s: true\n"),
        # lang / skip_blank_pages。
        ("lang", "ingestion:\n  ocr:\n    lang: ''\n"),
        ("skip_blank_pages", "ingestion:\n  ocr:\n    skip_blank_pages: maybe\n"),
        # 节本身类型。
        ("ingestion.ocr", "ingestion:\n  ocr: 3\n"),
    ],
)
def test_invalid_values_fail_fast(tmp_path: Path, fragment: str, extra: str):
    with pytest.raises(ConfigError, match=fragment):
        load_settings(_write(tmp_path, extra))


def test_ocr_enabled_with_resolved_token_ok(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OCR_API_TOKEN", "env-token")
    yaml_text = "ingestion:\n  ocr:\n    enabled: true\n    api_token: ${OCR_API_TOKEN}\n"
    ocr = load_settings(_write(tmp_path, yaml_text)).ingestion.ocr
    assert ocr.enabled is True
    assert ocr.api_token == "env-token"
