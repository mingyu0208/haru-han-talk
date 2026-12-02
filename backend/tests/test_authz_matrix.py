"""권한 매트릭스 전수 테스트 (docs/04-plan.md 7단계 산출물 6).

관계 7종 × 공개범위 4종(public, followers, private, hidden) × 보기 동작 4종
(사진 조회, 달력, 날짜 상세, 사진 목록 탭).
좋아요·댓글 동작은 8단계에서 같은 매트릭스에 추가한다.
"""

import pytest

from tests.test_categories_api import cats
from tests.test_image_processing import jpeg_with_exif
from tests.test_photos_upload_api import upload, user

pytestmark = pytest.mark.db

API = "/api/v1"
DAY = "2026-11-10"
VISIBILITIES = ["public", "followers", "private", "hidden"]

# 관계 → 볼 수 있는 공개범위
EXPECTED = {
    "self": {"public", "followers", "private", "hidden"},
    "friend": {"public", "followers"},  # 주인이 수락한 팔로워
    "stranger": {"public"},
    "pending": {"public"},  # 요청만 보내고 아직 수락 안 됨
    "reverse": {"public"},  # 주인이 나를 팔로우할 뿐, 내가 주인의 팔로워는 아님
    "owner_blocked_viewer": set(),
    "viewer_blocked_owner": set(),
}


def follow(c, h, handle):
    return c.post(f"{API}/users/{handle}/follow", headers=h)


def accept_all(c, h):
    for req in c.get(f"{API}/me/follow-requests", headers=h).json()["requests"]:
        assert c.post(f"{API}/me/follow-requests/{req['id']}/accept", headers=h).status_code == 200


def make_relation(c, relation) -> tuple[dict, dict]:
    owner = user(c, "owner_01")
    viewer = owner if relation == "self" else user(c, "viewer_01")
    if relation == "friend":
        follow(c, viewer, "owner_01")
        accept_all(c, owner)
    elif relation == "pending":
        follow(c, viewer, "owner_01")
    elif relation == "reverse":
        follow(c, owner, "viewer_01")
        accept_all(c, viewer)
    elif relation == "owner_blocked_viewer":
        c.post(f"{API}/users/viewer_01/block", headers=owner)
    elif relation == "viewer_blocked_owner":
        c.post(f"{API}/users/owner_01/block", headers=viewer)
    return owner, viewer


def publish(c, h, visibility) -> str:
    pid = upload(c, h, jpeg_with_exif(taken=None)).json()["photos"][0]["id"]
    body = {
        "label": "테스트",
        "category_ids": [cats(c, h)["햄버거"]["id"]],
        "taken_date": DAY,
        "visibility": "public" if visibility == "hidden" else visibility,
    }
    assert c.post(f"{API}/photos/{pid}/confirm", json=body, headers=h).status_code == 200
    if visibility == "hidden":
        c.post(f"{API}/photos/{pid}/hide", headers=h)
    return pid


def seen_by_action(c, viewer, pid) -> dict[str, bool]:
    r_photo = c.get(f"{API}/photos/{pid}", headers=viewer)
    r_cal = c.get(f"{API}/users/owner_01/calendar", params={"month": "2026-11"}, headers=viewer)
    r_day = c.get(f"{API}/users/owner_01/days/{DAY}", headers=viewer)
    r_list = c.get(f"{API}/users/owner_01/photos", headers=viewer)
    return {
        "photo": r_photo.status_code == 200,
        "calendar": r_cal.status_code == 200 and len(r_cal.json()["days"]) == 1,
        "day": r_day.status_code == 200 and [p["id"] for p in r_day.json()["photos"]] == [pid],
        "list": r_list.status_code == 200 and [p["id"] for p in r_list.json()["photos"]] == [pid],
    }


@pytest.mark.parametrize("visibility", VISIBILITIES)
@pytest.mark.parametrize("relation", list(EXPECTED))
def test_matrix(auth_client, relation, visibility):
    owner, viewer = make_relation(auth_client, relation)
    pid = publish(auth_client, owner, visibility)
    expected = visibility in EXPECTED[relation]
    got = seen_by_action(auth_client, viewer, pid)
    assert got == dict.fromkeys(got, expected), (relation, visibility, got)


@pytest.mark.parametrize("relation", ["owner_blocked_viewer", "viewer_blocked_owner"])
def test_blocked_users_cannot_see_each_other_at_all(auth_client, relation):
    _, viewer = make_relation(auth_client, relation)
    for path in [
        "/users/owner_01",
        "/users/owner_01/calendar?month=2026-11",
        "/users/owner_01/photos",
    ]:
        r = auth_client.get(API + path, headers=viewer)
        assert r.status_code == 404, path
        assert r.json()["error"]["code"] == "USER_NOT_FOUND"
    assert auth_client.get(f"{API}/users/search?handle=owner_01", headers=viewer).status_code == 404


@pytest.mark.parametrize("relation", ["friend", "stranger"])
@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("patch", "", {"memo": "해킹"}),
        ("post", "/hide", None),
        ("post", "/unhide", None),
        ("delete", "", None),
        ("post", "/confirm", None),
    ],
)
def test_idor_on_others_photo_is_404(auth_client, relation, method, path, body):
    """친구라도 남의 사진은 수정·숨김·삭제할 수 없다(존재 여부도 숨김)."""
    owner, viewer = make_relation(auth_client, relation)
    pid = publish(auth_client, owner, "public")
    kwargs = {"json": body} if body is not None else {}
    if path == "/confirm":
        kwargs = {
            "json": {
                "label": "x",
                "category_ids": [cats(auth_client, viewer)["피자"]["id"]],
                "taken_date": DAY,
                "visibility": "public",
            }
        }
    r = getattr(auth_client, method)(f"{API}/photos/{pid}{path}", headers=viewer, **kwargs)
    assert r.status_code == 404
    still = auth_client.get(f"{API}/photos/{pid}", headers=owner).json()
    assert still["visibility"] == "public" and still["memo"] is None


# ---------- 상호작용(좋아요·댓글) 매트릭스 (8단계) ----------
# 볼 수 없으면 404, 볼 수 있지만 친구(또는 본인)가 아니면 403 FRIENDS_ONLY, 친구·본인이면 허용
CAN_INTERACT = {"self", "friend"}


@pytest.mark.parametrize("visibility", VISIBILITIES)
@pytest.mark.parametrize("relation", list(EXPECTED))
def test_interaction_matrix(auth_client, relation, visibility):
    owner, viewer = make_relation(auth_client, relation)
    pid = publish(auth_client, owner, visibility)
    can_see = visibility in EXPECTED[relation]
    if not can_see:
        expected = (404, 404)
    elif relation in CAN_INTERACT:
        expected = (200, 201)
    else:
        expected = (403, 403)
    like = auth_client.put(f"{API}/photos/{pid}/like", headers=viewer).status_code
    cm = auth_client.post(
        f"{API}/photos/{pid}/comments", json={"body": "안녕"}, headers=viewer
    ).status_code
    assert (like, cm) == expected, (relation, visibility)
    read = auth_client.get(f"{API}/photos/{pid}/comments", headers=viewer).status_code
    assert read == (200 if can_see else 404)
