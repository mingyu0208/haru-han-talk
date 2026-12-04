"""친구 메신저: 서로 팔로우한 사람끼리만 1:1 글·사진. 새 메시지는 화면이 3초마다 after로 확인."""

import io

import pytest
from PIL import Image
from sqlalchemy import text

from tests.test_authz_matrix import accept_all, follow
from tests.test_image_processing import jpeg_with_exif
from tests.test_photos_upload_api import PW, user

pytestmark = pytest.mark.db

C = "/api/v1/chats"


def friends(c, a_handle="alice_01", b_handle="bob_01"):
    """서로 팔로우(양쪽 수락)한 두 사람."""
    a = user(c, a_handle)
    b = user(c, b_handle)
    follow(c, a, b_handle)
    accept_all(c, b)
    follow(c, b, a_handle)
    accept_all(c, a)
    return a, b


def send(c, h, to, body):
    return c.post(f"{C}/{to}/messages", json={"body": body}, headers=h)


def msgs(c, h, other, **params):
    return c.get(f"{C}/{other}/messages", params=params, headers=h)


def test_mutual_friends_can_chat(auth_client):
    a, b = friends(auth_client)
    r = send(auth_client, a, "bob_01", "  안녕 <b>민규</b>  ")
    assert r.status_code == 201
    assert r.json()["body"] == "안녕 <b>민규</b>"  # 앞뒤 공백만 지우고 글자 그대로
    assert send(auth_client, b, "alice_01", "반가워").status_code == 201

    got = msgs(auth_client, b, "alice_01").json()
    assert [(m["mine"], m["body"]) for m in got["messages"]] == [
        (False, "안녕 <b>민규</b>"),
        (True, "반가워"),
    ]
    assert got["can_send"] is True


@pytest.mark.parametrize("bad", ["", "   ", "가" * 1001])
def test_body_rules(auth_client, bad):
    a, _ = friends(auth_client)
    assert send(auth_client, a, "bob_01", bad).status_code == 422


def test_not_mutual_cannot_send(auth_client):
    a = user(auth_client, "alice_01")
    user(auth_client, "bob_01")
    follow(auth_client, a, "bob_01")  # 한쪽만, 그것도 아직 수락 전
    r = send(auth_client, a, "bob_01", "안녕")
    assert r.status_code == 403 and r.json()["error"]["code"] == "CHAT_NOT_ALLOWED"
    assert send(auth_client, a, "nobody_99", "안녕").status_code == 404


def test_unfollow_keeps_history_but_blocks_sending(auth_client):
    a, b = friends(auth_client)
    send(auth_client, a, "bob_01", "예전 이야기")
    assert auth_client.delete("/api/v1/users/bob_01/follow", headers=a).status_code in (200, 204)
    got = msgs(auth_client, a, "bob_01")
    assert got.status_code == 200
    assert [m["body"] for m in got.json()["messages"]] == ["예전 이야기"]
    assert got.json()["can_send"] is False
    assert send(auth_client, b, "alice_01", "다시").status_code == 403


def test_block_hides_conversation(auth_client):
    a, b = friends(auth_client)
    send(auth_client, a, "bob_01", "안녕")
    assert auth_client.post("/api/v1/users/alice_01/block", headers=b).status_code in (
        200,
        201,
        204,
    )
    assert msgs(auth_client, a, "bob_01").status_code == 404
    assert send(auth_client, a, "bob_01", "왜").status_code == 404
    assert auth_client.get(C, headers=a).json()["chats"] == []


def test_list_only_my_conversations(auth_client):
    a, b = friends(auth_client)
    c = user(auth_client, "carol_01")
    follow(auth_client, c, "alice_01")
    accept_all(auth_client, a)
    follow(auth_client, a, "carol_01")
    accept_all(auth_client, c)
    send(auth_client, a, "bob_01", "앨리스가 밥에게")

    # 캐롤: 앨리스와는 맞팔(아직 대화 없음), 밥과는 모르는 사이 → 남의 대화는 안 보인다
    chats = auth_client.get(C, headers=c).json()["chats"]
    assert [(x["handle"], x["last"]) for x in chats] == [("alice_01", None)]
    assert msgs(auth_client, c, "bob_01").json()["messages"] == []

    mine = auth_client.get(C, headers=a).json()["chats"]
    assert [x["handle"] for x in mine] == ["bob_01", "carol_01"]  # 대화한 사람 먼저
    assert mine[0]["last"]["body"] == "앨리스가 밥에게" and mine[0]["last"]["mine"] is True
    assert mine[0]["can_send"] is True


def test_after_and_before_paging(auth_client, fake_redis):
    a, b = friends(auth_client)
    ids = []
    for i in range(55):
        if i % 25 == 0:
            fake_redis.flushall()  # 분당 30회 제한은 따로 검사(test_send_rate_limit)
        ids.append(send(auth_client, a, "bob_01", f"m{i}").json()["id"])
    first = msgs(auth_client, b, "alice_01").json()["messages"]
    assert [m["body"] for m in first] == [f"m{i}" for i in range(5, 55)]  # 최근 50개, 오래된 것부터
    older = msgs(auth_client, b, "alice_01", before=first[0]["id"]).json()["messages"]
    assert [m["body"] for m in older] == [f"m{i}" for i in range(5)]
    assert msgs(auth_client, b, "alice_01", after=ids[-1]).json()["messages"] == []
    send(auth_client, a, "bob_01", "새 메시지")
    new = msgs(auth_client, b, "alice_01", after=ids[-1]).json()["messages"]
    assert [m["body"] for m in new] == ["새 메시지"]
    assert msgs(auth_client, b, "alice_01", after="not-a-uuid").status_code == 422


def test_unread_and_read(auth_client):
    a, b = friends(auth_client)
    send(auth_client, a, "bob_01", "하나")
    send(auth_client, a, "bob_01", "둘")
    assert auth_client.get(f"{C}/unread-count", headers=b).json() == {"count": 2}
    assert auth_client.get(C, headers=b).json()["chats"][0]["unread"] == 2
    assert msgs(auth_client, a, "bob_01").json()["messages"][-1]["read"] is False
    assert auth_client.post(f"{C}/alice_01/read", headers=b).status_code == 204
    assert auth_client.get(f"{C}/unread-count", headers=b).json() == {"count": 0}
    assert msgs(auth_client, a, "bob_01").json()["messages"][-1]["read"] is True
    # 내가 보낸 건 내 안 읽은 수에 안 들어간다
    assert auth_client.get(f"{C}/unread-count", headers=a).json() == {"count": 0}


def test_photo_message_strips_exif(auth_client, fake_storage):
    a, b = friends(auth_client)
    r = auth_client.post(
        f"{C}/bob_01/photo",
        files={"file": ("p.jpg", jpeg_with_exif(gps=True), "image/jpeg")},
        headers=a,
    )
    assert r.status_code == 201
    m = r.json()
    assert m["body"] is None and m["image_url"].startswith("signed://")
    assert len(fake_storage.objects) == 2
    for blob in fake_storage.objects.values():
        assert b"Exif" not in blob
        assert dict(Image.open(io.BytesIO(blob)).getexif()) == {}
    got = msgs(auth_client, b, "alice_01").json()["messages"]
    assert got[0]["thumb_url"].startswith("signed://")
    bad = auth_client.post(
        f"{C}/bob_01/photo", files={"file": ("x.jpg", b"not an image", "image/jpeg")}, headers=a
    )
    assert bad.status_code in (400, 415, 422)


def test_withdraw_removes_chat_photos(auth_client, db, fake_storage):
    a, b = friends(auth_client)
    for h, to in ((a, "bob_01"), (b, "alice_01")):
        auth_client.post(
            f"{C}/{to}/photo",
            files={"file": ("p.jpg", jpeg_with_exif(), "image/jpeg")},
            headers=h,
        )
    assert len(fake_storage.objects) == 4
    r = auth_client.request("DELETE", "/api/v1/me", json={"password": PW}, headers=a)
    assert r.status_code == 204
    assert fake_storage.objects == {}  # 보낸 것도 받은 것도
    assert db.execute(text("SELECT count(*) FROM app.chat_messages")).scalar_one() == 0


def test_send_rate_limit(auth_client):
    a, _ = friends(auth_client)
    codes = [send(auth_client, a, "bob_01", f"{i}").status_code for i in range(31)]
    assert codes[:30] == [201] * 30 and codes[30] == 429


def test_login_required(auth_client):
    assert auth_client.get(C).status_code == 401
    assert auth_client.post(f"{C}/bob_01/messages", json={"body": "x"}).status_code == 401


def test_migration_0016_roundtrip(db):
    from tests.conftest import run_alembic

    db.close()
    run_alembic("downgrade", "0015")
    run_alembic("upgrade", "head")
