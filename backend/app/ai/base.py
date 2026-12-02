"""AI 응답 검증. AI 출력은 신뢰하지 않는 입력으로 다룬다(형식이 틀리면 실패 처리)."""

import json
import unicodedata
import uuid
from dataclasses import dataclass
from typing import Protocol

MAX_RAW = 10_000
MAX_SUGGESTIONS = 3
LOW_CONFIDENCE = 0.6


class AiOutputError(Exception):
    pass


class AiProvider(Protocol):
    def analyze(self, image: bytes, categories: list[tuple[str, str]]) -> str:
        """JPEG 이미지와 (카테고리 id, 이름) 목록 → JSON 문자열."""


@dataclass(frozen=True)
class AiResult:
    label: str
    confidence: float
    category_ids: list[str]


def _clean_label(v: object) -> str:
    if not isinstance(v, str):
        raise AiOutputError("label")
    v = unicodedata.normalize("NFC", v).strip()
    if not 1 <= len(v) <= 50 or any(unicodedata.category(c).startswith("C") for c in v):
        raise AiOutputError("label")
    return v


def parse_ai_output(raw: str) -> AiResult:
    if not isinstance(raw, str) or len(raw) > MAX_RAW:
        raise AiOutputError("size")
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise AiOutputError("json") from exc
    if not isinstance(data, dict):
        raise AiOutputError("shape")

    conf = data.get("confidence")
    # bool은 int의 하위형이라 따로 막는다.
    if isinstance(conf, bool) or not isinstance(conf, int | float) or not 0 <= conf <= 1:
        raise AiOutputError("confidence")
    ids = data.get("category_ids", [])
    if not isinstance(ids, list):
        raise AiOutputError("category_ids")

    clean: list[str] = []
    for v in ids:
        try:
            s = str(uuid.UUID(str(v)))
        except ValueError:
            continue  # 형식이 틀린 값은 버린다
        if s not in clean:
            clean.append(s)
    return AiResult(_clean_label(data.get("label")), float(conf), clean[:MAX_SUGGESTIONS])
