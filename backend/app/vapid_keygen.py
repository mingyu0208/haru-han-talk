"""웹 푸시용 VAPID 키 쌍 만들기.

    python -m app.vapid_keygen >> .env     # 값은 화면에 찍지 말고 바로 파일로

- 개인키: P-256 개인값 32바이트를 base64url(패딩 없음)로
- 공개키: 비압축 점 65바이트를 base64url로 — 브라우저 applicationServerKey에 그대로 쓴다
"""

import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def generate() -> tuple[str, str]:
    key = ec.generate_private_key(ec.SECP256R1())
    priv = key.private_numbers().private_value.to_bytes(32, "big")
    pub = key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return _b64(priv), _b64(pub)


if __name__ == "__main__":
    priv, pub = generate()
    print(f"VAPID_PRIVATE_KEY={priv}")
    print(f"VAPID_PUBLIC_KEY={pub}")
