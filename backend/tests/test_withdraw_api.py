"""회원 스스로 탈퇴: 본인 확인 → 파일·기록 모두 삭제, 아이디 다시 쓸 수 있음."""

import pytest
from sqlalchemy import text

from tests.test_authz_matrix import accept_all, follow, publish
from tests.test_photos_upload_api import PW, user

pytestmark = pytest.mark.db

ME = "/api/v1/me"


def withdraw(c, h, **body):
    return c.request("DELETE", ME, json=body, headers=h)


def test_wrong_password_401_and_nothing_deleted(auth_client):
    h = user(auth_client, "alice_01")
    assert withdraw(auth_client, h, password="틀린-비밀번호-입니다").status_code == 401
    assert auth_client.get(ME, headers=h).status_code == 200


def test_withdraw_removes_files_rows_and_tokens(auth_client, db, fake_storage):
    a = user(auth_client, "alice_01")
    b = user(auth_client, "bob_01")
    mine = publish(auth_client, a, "public")
    theirs = publish(auth_client, b, "public")
    follow(auth_client, a, "bob_01")
    accept_all(auth_client, b)
    assert auth_client.put(f"/api/v1/photos/{theirs}/like", headers=a).status_code == 200
    c = auth_client.post(f"/api/v1/photos/{theirs}/comments", json={"body": "좋아요"}, headers=a)
    assert c.status_code == 201
    keys = db.execute(
        text("SELECT storage_key, thumb_key FROM app.photos WHERE id = :i"), {"i": mine}
    ).one()
    assert all(k in fake_storage.objects for k in keys)

    assert withdraw(auth_client, a, password=PW).status_code == 204

    assert not any(k in fake_storage.objects for k in keys)  # 파일까지 삭제
    q = "SELECT count(*) FROM app.users WHERE handle = 'alice_01'"
    assert db.execute(text(q)).scalar_one() == 0
    q = "SELECT count(*) FROM app.photos WHERE id = :i"
    assert db.execute(text(q), {"i": mine}).scalar_one() == 0
    # 남의 기록에 남긴 좋아요·댓글도 사라짐
    for q in (
        "SELECT count(*) FROM app.likes WHERE photo_id = :i",
        "SELECT count(*) FROM app.comments WHERE photo_id = :i",
    ):
        assert db.execute(text(q), {"i": theirs}).scalar_one() == 0, q
    assert auth_client.get(ME, headers=a).status_code == 401  # 받은 토큰 거부
    # 같은 아이디로 다시 가입 가능
    r = auth_client.post(
        "/api/v1/auth/signup", json={"handle": "alice_01", "display_name": "새", "password": PW}
    )
    assert r.status_code == 201


def test_withdraw_requires_login(auth_client):
    assert auth_client.request("DELETE", ME, json={"password": PW}).status_code == 401


def test_withdraw_needs_password_field(auth_client):
    h = user(auth_client, "alice_01")
    assert withdraw(auth_client, h).status_code == 422
    assert auth_client.get(ME, headers=h).status_code == 200


def test_withdraw_also_deletes_leftover_chat_photos(auth_client, db, fake_storage):
    """메신저는 없앴지만 남아 있는 대화의 사진 파일도 탈퇴하면 지운다."""
    a = user(auth_client, "alice_01")
    user(auth_client, "bob_01")
    q = """INSERT INTO app.chat_messages
           (id, sender_id, recipient_id, photo_key, thumb_key, created_at)
           SELECT gen_random_uuid(), b.id, a.id, 'chat_full', 'chat_thumb', now()
           FROM app.users a, app.users b WHERE a.handle = 'alice_01' AND b.handle = 'bob_01'"""
    db.execute(text(q))
    db.commit()
    fake_storage.objects.update(chat_full=b"x", chat_thumb=b"x")
    assert withdraw(auth_client, a, password=PW).status_code == 204
    assert not {"chat_full", "chat_thumb"} & set(fake_storage.objects)
    assert db.execute(text("SELECT count(*) FROM app.chat_messages")).scalar_one() == 0
