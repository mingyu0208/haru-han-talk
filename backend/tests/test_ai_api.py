"""업로드 후 AI 분석(백그라운드) 통합 테스트. AI 호출은 가짜로 대체한다.

docs/04-plan.md 5단계 완료 기준:
  정상 / 타임아웃→failed / 형식 깨진 응답→failed / 남의 카테고리 id 추천→제거 / 키 없음→disabled
"""

import json

import pytest
from PIL import Image

from tests.test_categories_api import cats
from tests.test_image_processing import jpeg_with_exif
from tests.test_photos_upload_api import upload, user

pytestmark = pytest.mark.db


class FakeAi:
    def __init__(self, reply=None, error: Exception | None = None):
        self.reply = reply
        self.error = error
        self.calls: list[tuple[bytes, list]] = []

    def analyze(self, image: bytes, categories: list[tuple[str, str]]) -> str:
        self.calls.append((image, categories))
        if self.error:
            raise self.error
        return self.reply(categories) if callable(self.reply) else self.reply


def setup(auth_client, ai) -> tuple[dict, str]:
    auth_client.app.state.ai_provider = ai
    h = user(auth_client)
    pid = upload(auth_client, h, jpeg_with_exif(gps=True)).json()["photos"][0]["id"]
    return h, pid


def ai_of(auth_client, h, pid) -> dict:
    return auth_client.get(f"/api/v1/photos/{pid}", headers=h).json()["ai"]


def reply(label="치즈버거", confidence=0.91, pick=("햄버거",)):
    def build(categories):
        ids = [cid for cid, name in categories if name in pick]
        return json.dumps({"label": label, "confidence": confidence, "category_ids": ids})

    return build


def test_success_sets_label_and_suggestions(auth_client):
    ai = FakeAi(reply())
    h, pid = setup(auth_client, ai)
    got = ai_of(auth_client, h, pid)
    assert got["status"] == "done"
    assert got["label"] == "치즈버거" and got["confidence"] == pytest.approx(0.91)
    burger = cats(auth_client, h)["햄버거"]["id"]
    assert got["suggested_category_ids"] == [burger]


def test_ai_receives_only_exif_stripped_image(auth_client):
    ai = FakeAi(reply())
    setup(auth_client, ai)
    image, categories = ai.calls[0]
    assert b"Exif" not in image  # GPS가 AI 회사로 넘어가지 않음
    assert Image.open(__import__("io").BytesIO(image)).format == "JPEG"
    assert {name for _, name in categories} >= {"햄버거", "미분류"}


def test_low_confidence(auth_client):
    h, pid = setup(auth_client, FakeAi(reply(confidence=0.59)))
    assert ai_of(auth_client, h, pid)["status"] == "low_confidence"


def test_timeout_marks_failed(auth_client):
    h, pid = setup(auth_client, FakeAi(error=TimeoutError("slow")))
    got = ai_of(auth_client, h, pid)
    assert got["status"] == "failed" and got["label"] is None


def test_malformed_reply_marks_failed(auth_client):
    h, pid = setup(auth_client, FakeAi("<html>oops</html>"))
    assert ai_of(auth_client, h, pid)["status"] == "failed"


def test_others_category_ids_removed(auth_client):
    other = user(auth_client, "other_01")
    others_pizza = cats(auth_client, other)["피자"]["id"]

    def build(categories):
        mine = [cid for cid, name in categories if name == "햄버거"]
        return json.dumps(
            {"label": "버거", "confidence": 0.9, "category_ids": mine + [others_pizza]}
        )

    h, pid = setup(auth_client, FakeAi(build))
    burger = cats(auth_client, h)["햄버거"]["id"]
    assert ai_of(auth_client, h, pid)["suggested_category_ids"] == [burger]


def test_disabled_by_default_makes_no_call(auth_client):
    """키가 없는 기본 설정(AI_PROVIDER=disabled) → 호출 없이 disabled."""
    auth_client.app.state.ai_provider = None
    h = user(auth_client)
    pid = upload(auth_client, h, jpeg_with_exif()).json()["photos"][0]["id"]
    assert ai_of(auth_client, h, pid)["status"] == "disabled"
