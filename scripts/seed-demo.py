#!/usr/bin/env python3
"""개발 서버에 예시 계정 4개와 기록·친구·댓글·대화를 넣는다(눌러 보기·화면 캡처용).

사용:  cd backend && uv run python ../scripts/seed-demo.py <사진 폴더>
  - 폴더 안의 *.jpg 를 파일 이름 순서로 쓴다. 저장소에는 사진을 넣지 않는다(저작권).
  - 공개 API만 쓴다(DB를 직접 건드리지 않음). 비밀번호는 무작위로 만들어 마지막에 한 번 보여 준다.
  - localhost 에서만 동작한다: 예시 계정이 공개 서버에 생기지 않게.
"""

import secrets
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

BASE = "http://localhost:8080/api/v1"
PEOPLE = {
    "haru_me": ("하루", "사진 한 장이면 충분한 하루"),
    "minji_k": ("민지", "먹은 것만 찍는 사람"),
    "seojun_p": ("서준", "주말엔 자전거"),
    "harin_c": ("하린", ""),
}
LABELS = {
    "bike": "자전거 타기 좋은 날", "breakfast": "늦은 아침", "burgers": "수제버거", "camera": "필름 카메라",
    "hats": "모자 구경", "honey": "꿀 한 병", "morning": "아침 커피", "mushroom": "숲에서 본 버섯",
    "olive": "올리브 오일", "plant": "창가 화분", "star": "바닷가 산책", "vegetables": "장 본 날",
    "paella": "파에야",
}


LOOK_KEYS = (
    "skin", "hair", "hair_color", "face", "top", "top_color",
    "bottom", "bottom_color", "shoes", "shoes_color", "hat", "glasses",
)  # fmt: skip
ROOMS = {
    "haru_me": (
        ("s2", "hair_bob", "brown", "face_big", "top_overall", "sky", "bottom_pants", "navy",
         "shoes_sneakers", "lemon", "hat_ribbon", None),
        ("wp_mint", "fl_wood", [("window", 4, 1, True), ("garland", 3, 0), ("poster", 0, 1, True), ("rug", 5, 5), ("bed", 0, 0),
         ("bookshelf", 4, 0), ("plant", 5, 0), ("vending", 9, 0), ("desk", 0, 6, True), ("chair", 3, 8, True), ("cat", 9, 7),
         ("teddy", 1, 3)]),
    ),
    "minji_k": (
        ("s1", "hair_long", "pink", "face_happy", "top_dress", "purple", "bottom_shorts", "white",
         "shoes_boots", "pink", "hat_flower", None),
        ("wp_pink", "fl_carpet", [("window_l", 3, 1, True), ("shelf", 1, 2), ("clock", 6, 0), ("rug_lemon", 4, 4), ("sofa", 0, 3, True),
         ("lamp", 0, 0), ("beanbag", 4, 0), ("tree", 8, 0), ("table", 5, 9), ("teddy", 0, 10)]),
    ),
    "seojun_p": (
        ("s4", "hair_spiky", "black", "face_cool", "top_jacket", "orange", "bottom_wide", "black",
         "shoes_sneakers", "white", None, "glasses_sun"),
        ("wp_stars", "fl_cloud", [("neon", 1, 0), ("poster", 1, 1, True), ("tv", 2, 0), ("guitar", 0, 0), ("fridge", 9, 0),
         ("rug", 4, 4), ("sofa", 0, 4, True), ("beanbag", 9, 8), ("dog", 7, 5)]),
    ),
}  # fmt: skip


def die(res: httpx.Response) -> httpx.Response:
    if res.is_error:
        sys.exit(f"실패: {res.request.method} {res.request.url.path} → {res.status_code} {res.text[:200]}")
    return res


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    photos = sorted(Path(sys.argv[1]).glob("*.jpg"))
    if not photos:
        sys.exit("폴더에 .jpg 사진이 없어요.")
    password = "demo-" + secrets.token_urlsafe(9)
    today = (datetime.now(UTC) + timedelta(hours=9)).date()
    who: dict[str, httpx.Client] = {}

    for handle, (name, bio) in PEOPLE.items():
        c = httpx.Client(base_url=BASE, timeout=60)
        r = c.post("/auth/signup", json={"handle": handle, "display_name": name, "password": password})
        if r.status_code == 409:
            sys.exit(f"@{handle} 계정이 이미 있어요. 예시 데이터는 한 번만 넣을 수 있어요.")
        die(r)
        token = die(c.post("/auth/login", json={"handle": handle, "password": password})).json()
        c.headers["Authorization"] = f"Bearer {token['access_token']}"
        if bio:
            die(c.patch("/me", json={"bio": bio}))
        who[handle] = c

    def post(handle: str, path: Path, days_ago: int, visibility: str, memo: str = "") -> str:
        c = who[handle]
        up = die(c.post("/photos", files={"files": (path.name, path.read_bytes(), "image/jpeg")})).json()
        pid = up["photos"][0]["id"]
        cats = die(c.get("/me/categories")).json()["categories"]
        body = {
            "label": next((v for k, v in LABELS.items() if k in path.stem), path.stem)[:50],
            "category_ids": [cats[0]["id"]],
            "taken_date": str(today - timedelta(days=days_ago)),
            "visibility": visibility,
        }
        if memo:
            body["memo"] = memo
        die(c.post(f"/photos/{pid}/confirm", json=body))
        return pid

    def follow(a: str, b: str) -> None:
        die(who[a].post(f"/users/{b}/follow"))
        for q in die(who[b].get("/me/follow-requests")).json()["requests"]:
            if q["handle"] == a:
                die(who[b].post(f"/me/follow-requests/{q['id']}/accept"))

    n = len(photos)
    mine = [
        post("haru_me", photos[i % n], d, "followers", "생각보다 맛있어서 또 가기로 했다." if i == 0 else "")
        for i, d in enumerate([0, 1, 1, 2, 4, 5, 7, 8, 8, 10, 12, 13, 15, 16, 18, 19, 33, 36, 41])
    ]
    for j, handle in enumerate(["minji_k", "seojun_p", "harin_c"]):
        for k, d in enumerate([0, 0, 1, 3, 6]):
            post(handle, photos[(j * 4 + k + 2) % n], d, "public")

    for other in ("minji_k", "seojun_p"):
        follow("haru_me", other)
        follow(other, "haru_me")
    die(who["harin_c"].post("/users/haru_me/follow"))  # 받은 요청으로 남겨 둠

    die(who["minji_k"].put(f"/photos/{mine[0]}/like"))
    die(who["seojun_p"].put(f"/photos/{mine[0]}/like"))
    die(who["minji_k"].post(f"/photos/{mine[0]}/comments", json={"body": "여기 어디야? 다음에 같이 가자"}))
    die(who["haru_me"].post(f"/photos/{mine[0]}/comments", json={"body": "학교 앞에 새로 생긴 데야"}))
    for h, to, text in [
        ("minji_k", "haru_me", "오늘 올린 거 봤어"),
        ("haru_me", "minji_k", "토요일에 시간 돼?"),
        ("minji_k", "haru_me", "응 점심 어때"),
        ("minji_k", "haru_me", "열두 시에 정문에서 봐"),
    ]:
        die(who[h].post(f"/chats/{to}/messages", json={"body": text}))

    for handle, (look, layout) in ROOMS.items():
        die(who[handle].put("/me/character", json=dict(zip(LOOK_KEYS, look, strict=True))))
        wallpaper, floor, items = layout
        placed = [{"id": i, "x": x, "y": y, "flip": bool(f)} for i, x, y, *f in items]
        if handle == "haru_me":
            placed += [{"id": "frame_s", "x": x, "y": 2, "flip": f, "photo_id": mine[n]} for n, x, f in ((3, 8, True), (4, 0, False))]
        die(who[handle].put("/me/room", json={"wallpaper": wallpaper, "floor": floor, "items": placed}))

    print("예시 계정:", ", ".join(PEOPLE))
    print("비밀번호(모두 같음):", password)


if __name__ == "__main__":
    main()
