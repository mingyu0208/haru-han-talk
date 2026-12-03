"""영상 기록 테스트.

시험 영상은 번들 ffmpeg로 그때그때 만든다(저장소에 바이너리 파일을 넣지 않음).
"""

import subprocess
from pathlib import Path

import imageio_ffmpeg
import pytest

from tests.test_authz_matrix import make_relation
from tests.test_categories_api import cats
from tests.test_image_processing import jpeg_with_exif
from tests.test_photos_upload_api import user

pytestmark = pytest.mark.db

API = "/api/v1"
FF = imageio_ffmpeg.get_ffmpeg_exe()
GPS = b"+37.5665+126.9780"


def _ff(*args: str) -> None:
    subprocess.run([FF, "-y", "-hide_banner", "-v", "error", *args], check=True)  # noqa: S603


@pytest.fixture(scope="session")
def clips(tmp_path_factory) -> dict[str, bytes]:
    d: Path = tmp_path_factory.mktemp("clips")
    src = ["-f", "lavfi", "-i", "testsrc=size=160x120:rate=15:duration=2",
           "-f", "lavfi", "-i", "sine=duration=2", "-shortest"]  # fmt: skip
    meta = [
        "-metadata",
        "location=+37.5665+126.9780/",
        "-metadata",
        "creation_time=2026-11-30T15:30:00Z",
    ]  # fmt: skip  (KST 12월 1일 0시 30분)
    _ff(*src, "-c:v", "libx264", "-c:a", "aac", *meta, str(d / "plain.mov"))
    # 폰을 세워 찍은 영상처럼 회전 정보(90도)를 붙인다
    _ff("-display_rotation", "90", "-i", str(d / "plain.mov"), "-c", "copy", *meta,
        str(d / "phone.mov"))  # fmt: skip
    _ff(*src, "-c:v", "libvpx", "-c:a", "libopus", str(d / "chrome.webm"))
    _ff("-f", "lavfi", "-i", "testsrc=size=64x48:rate=5:duration=61", "-c:v", "libx264",
        str(d / "long.mp4"))  # fmt: skip
    _ff("-f", "lavfi", "-i", "sine=duration=2", "-c:a", "aac", str(d / "audio.m4a"))
    return {p.stem: p.read_bytes() for p in d.iterdir()}


def put_video(c, h, data: bytes, name="v.mov", ctype="video/quicktime"):
    return c.post(f"{API}/photos/video", files={"file": (name, data, ctype)}, headers=h)


def confirm(c, h, pid: str, visibility="public") -> None:
    body = {"label": "영상", "category_ids": [cats(c, h)["햄버거"]["id"]],
            "taken_date": "2026-11-10", "visibility": visibility}  # fmt: skip
    assert c.post(f"{API}/photos/{pid}/confirm", json=body, headers=h).status_code == 200


def _read_meta(data: bytes, tmp_path: Path) -> str:
    f = tmp_path / "check.mp4"
    f.write_bytes(data)
    r = subprocess.run([FF, "-hide_banner", "-i", str(f)], capture_output=True, text=True)  # noqa: S603
    assert "Video:" in r.stderr
    return r.stderr


def test_source_clip_really_has_metadata(clips, tmp_path):
    """위 검사가 의미 있으려면 원본에는 위치·시각이 있어야 한다."""
    meta = _read_meta(clips["phone"], tmp_path)
    assert "location" in meta and "creation_time" in meta


def test_phone_video_becomes_clean_upright_mp4(auth_client, fake_storage, clips, tmp_path):
    h = user(auth_client, "vid_user_1")
    r = put_video(auth_client, h, clips["phone"])
    assert r.status_code == 201, r.text
    (up,) = r.json()["photos"]
    assert up["media_type"] == "video" and up["status"] == "draft"
    # 촬영 시각(UTC 11-30 15:30)을 한국 날짜로
    assert up["taken_date"] == "2026-12-01" and up["date_source"] == "exif"

    ph = auth_client.get(f"{API}/photos/{up['id']}", headers=h).json()
    assert ph["media_type"] == "video" and 1900 <= ph["duration_ms"] <= 2100
    assert (ph["width"], ph["height"]) == (120, 160)  # 회전 반영(세로 영상)
    video = fake_storage.objects[ph["video_url"].removeprefix("signed://").split("?")[0]]
    assert video[4:8] == b"ftyp"
    # 위치·촬영 시각 메타데이터 제거. MP4는 위치를 이진 숫자(loci)로도 적으므로 바이트 검색이
    # 아니라 ffmpeg로 다시 읽어 확인한다
    meta = _read_meta(video, tmp_path)
    assert "location" not in meta and "creation_time" not in meta, meta
    assert GPS not in video
    poster = fake_storage.objects[ph["image_url"].removeprefix("signed://").split("?")[0]]
    assert poster[:3] == b"\xff\xd8\xff"  # 첫 화면은 JPEG


def test_chrome_webm_accepted(auth_client, fake_storage, clips):
    h = user(auth_client, "vid_user_1")
    r = put_video(auth_client, h, clips["chrome"], "v.webm", "video/webm")
    assert r.status_code == 201, r.text
    assert r.json()["photos"][0]["date_source"] == "upload"  # 촬영 시각 없음 → 올린 날


def test_too_long_rejected_and_nothing_stored(auth_client, fake_storage, clips):
    h = user(auth_client, "vid_user_1")
    r = put_video(auth_client, h, clips["long"], "v.mp4", "video/mp4")
    assert r.status_code == 400 and r.json()["error"]["code"] == "VIDEO_TOO_LONG"
    assert fake_storage.objects == {}


@pytest.mark.parametrize(
    "key",
    ["audio", "jpeg", "fake_ftyp", "empty", "html"],
)
def test_non_videos_rejected(auth_client, fake_storage, clips, key):
    h = user(auth_client, "vid_user_1")
    data = {
        "audio": clips.get("audio", b""),  # 소리만 있는 파일(영상 줄기 없음)
        "jpeg": jpeg_with_exif(),
        "fake_ftyp": b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 200,  # 머리만 흉내
        "empty": b"",
        "html": b"<html><script>alert(1)</script></html>",
    }[key]
    r = put_video(auth_client, h, data)
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_VIDEO"
    assert fake_storage.objects == {}


def test_size_limit(auth_client, fake_storage, clips, monkeypatch):
    from app.photos import video

    monkeypatch.setattr(video, "MAX_VIDEO_BYTES", 1000)
    h = user(auth_client, "vid_user_1")
    r = put_video(auth_client, h, clips["phone"])
    assert r.status_code == 413 and fake_storage.objects == {}


def test_ffmpeg_timeout_is_rejected(auth_client, fake_storage, clips, monkeypatch):
    from app.photos import video

    monkeypatch.setattr(video, "TIMEOUT_SECONDS", 0.001)
    h = user(auth_client, "vid_user_1")
    r = put_video(auth_client, h, clips["phone"])
    assert r.status_code == 400 and fake_storage.objects == {}


def test_video_rate_limit(auth_client, clips, monkeypatch):
    from app.api import photos

    monkeypatch.setattr(photos, "VIDEOS_PER_HOUR", 2)
    h = user(auth_client, "vid_user_1")
    codes = [put_video(auth_client, h, clips["plain"]).status_code for _ in range(3)]
    assert codes == [201, 201, 429]


def test_storage_failure_leaves_no_orphans(auth_client, fake_storage, clips):
    h = user(auth_client, "vid_user_1")
    fake_storage.fail_after = 2  # 영상·포스터 저장 뒤 썸네일에서 실패
    r = put_video(auth_client, h, clips["plain"])
    assert r.status_code == 503 and fake_storage.objects == {}


def test_delete_removes_video_file(auth_client, fake_storage, clips):
    h = user(auth_client, "vid_user_1")
    pid = put_video(auth_client, h, clips["plain"]).json()["photos"][0]["id"]
    assert len(fake_storage.objects) == 3  # 영상·포스터·썸네일
    assert auth_client.delete(f"{API}/photos/{pid}", headers=h).status_code == 204
    assert fake_storage.objects == {}


@pytest.mark.parametrize(
    "relation,visibility,seen",
    [
        ("friend", "followers", True),
        ("stranger", "followers", False),
        ("stranger", "public", True),
        ("stranger", "private", False),
        ("owner_blocked_viewer", "public", False),
    ],
)
def test_video_follows_visibility(auth_client, clips, relation, visibility, seen):
    owner, viewer = make_relation(auth_client, relation)
    pid = put_video(auth_client, owner, clips["plain"]).json()["photos"][0]["id"]
    confirm(auth_client, owner, pid, visibility)
    r = auth_client.get(f"{API}/users/owner_01/days/2026-11-10", headers=viewer)
    got = r.json()["photos"] if r.status_code == 200 else []
    assert bool(got) is seen
    if seen:
        (p,) = got
        assert p["media_type"] == "video" and p["video_url"].startswith("signed://")
        lst = auth_client.get(f"{API}/users/owner_01/photos", headers=viewer).json()["photos"]
        assert lst[0]["media_type"] == "video"
    assert (auth_client.get(f"{API}/photos/{pid}", headers=viewer).status_code == 200) is seen


def test_video_in_feed_group(auth_client, clips):
    h = user(auth_client, "vid_user_1")
    pid = put_video(auth_client, h, clips["plain"]).json()["photos"][0]["id"]
    confirm(auth_client, h, pid, "public")
    (post,) = auth_client.get(f"{API}/feed/public", headers=h).json()["posts"]
    assert post["photos"][0]["media_type"] == "video"


def test_video_requires_login(auth_client, clips):
    assert put_video(auth_client, {}, clips["plain"]).status_code == 401
