"""AI 응답 검증·Gemini 요청 형식 단위 테스트 (네트워크·DB 불필요)."""

import base64
import json

import httpx
import pytest

from app.ai.base import AiOutputError, parse_ai_output
from app.ai.gemini import GeminiProvider
from tests.conftest import make_settings

CID = "3f2b8c1e-0000-4000-8000-000000000001"


# ---------- 응답 형식 검증 ----------


def test_valid_output_parsed():
    r = parse_ai_output(
        json.dumps({"label": " 치즈버거 ", "confidence": 0.91, "category_ids": [CID]})
    )
    assert (r.label, r.confidence, r.category_ids) == ("치즈버거", 0.91, [CID])


@pytest.mark.parametrize(
    "raw",
    [
        "이건 JSON이 아님",
        "[]",
        json.dumps({"confidence": 0.9, "category_ids": []}),  # label 없음
        json.dumps({"label": "", "confidence": 0.9, "category_ids": []}),
        json.dumps({"label": "가" * 51, "confidence": 0.9, "category_ids": []}),
        json.dumps({"label": "버거", "confidence": 1.5, "category_ids": []}),
        json.dumps({"label": "버거", "confidence": "높음", "category_ids": []}),
        json.dumps({"label": "줄\n바꿈", "confidence": 0.9, "category_ids": []}),
        json.dumps({"label": "버거", "confidence": 0.9, "category_ids": "전부"}),
    ],
)
def test_malformed_output_rejected(raw):
    with pytest.raises(AiOutputError):
        parse_ai_output(raw)


def test_non_uuid_category_ids_dropped_and_capped():
    raw = json.dumps(
        {"label": "버거", "confidence": 0.7, "category_ids": ["DROP TABLE", CID, CID] + [CID] * 10}
    )
    r = parse_ai_output(raw)
    assert r.category_ids == [CID]  # 형식이 틀린 값 제거, 중복 제거


def test_huge_output_rejected():
    with pytest.raises(AiOutputError):
        parse_ai_output("{" + " " * 20_000 + "}")


# ---------- AI 설정 ----------


def test_unimplemented_providers_rejected_at_startup():
    from pydantic import ValidationError

    for p in ("ollama", "claude"):
        with pytest.raises(ValidationError, match="지원"):
            make_settings(ai_provider=p)


# ---------- Gemini 요청 형식 ----------


def test_gemini_request_shape_and_key_in_header_not_url():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["key"] = request.headers.get("x-goog-api-key")
        seen["body"] = json.loads(request.content)
        text = json.dumps({"label": "피자", "confidence": 0.8, "category_ids": [CID]})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})

    p = GeminiProvider(
        "secret-key", "gemini-test", client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    out = p.analyze(b"\xff\xd8jpegbytes", [(CID, "피자")])

    assert json.loads(out)["label"] == "피자"
    assert seen["url"].endswith("/models/gemini-test:generateContent")
    assert "secret-key" not in seen["url"]  # 키가 URL(로그)에 남지 않게 헤더로
    assert seen["key"] == "secret-key"
    parts = seen["body"]["contents"][0]["parts"]
    inline = next(p["inlineData"] for p in parts if "inlineData" in p)
    assert inline["mimeType"] == "image/jpeg"
    assert base64.b64decode(inline["data"]) == b"\xff\xd8jpegbytes"
    assert seen["body"]["generationConfig"]["responseMimeType"] == "application/json"


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, json={"error": "boom"}),
        httpx.Response(200, json={"candidates": []}),  # 안전 필터 등으로 결과 없음
        httpx.Response(200, text="not json"),
    ],
)
def test_gemini_errors_raise(response):
    p = GeminiProvider(
        "k", "m", client=httpx.Client(transport=httpx.MockTransport(lambda r: response))
    )
    with pytest.raises((httpx.HTTPError, KeyError, IndexError, ValueError)):
        p.analyze(b"x", [])
