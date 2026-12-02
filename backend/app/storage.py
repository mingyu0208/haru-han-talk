"""이미지 저장소(SeaweedFS, S3 호환).

- 버킷은 비공개다. 브라우저는 5분짜리 서명 URL로만 사진을 받는다.
- 서명 URL은 nginx 경유 공개 주소(s3_public_endpoint)로 만든다. 저장소 자체는 외부에 열지 않는다.
"""

import threading

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.config import Settings

PRESIGN_SECONDS = 300


def _client(settings: Settings, endpoint: str):
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=settings.s3_access_key.get_secret_value(),
        aws_secret_access_key=settings.s3_secret_key.get_secret_value(),
        region_name="us-east-1",
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=3,
            read_timeout=10,
            retries={"max_attempts": 2},
        ),
    )


class S3Storage:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._bucket = settings.s3_bucket
        self._client = None
        self._public = None
        self._bucket_ready = False
        self._lock = threading.Lock()

    def _c(self):
        # 앱 생성 시점에는 연결하지 않는다(첫 사용 때 생성).
        if self._client is None:
            self._client = _client(self._settings, self._settings.s3_endpoint)
        return self._client

    def _ensure_bucket(self) -> None:
        if self._bucket_ready:
            return
        with self._lock:
            if self._bucket_ready:
                return
            try:
                self._c().head_bucket(Bucket=self._bucket)
            except ClientError:
                self._c().create_bucket(Bucket=self._bucket)
            self._bucket_ready = True

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self._ensure_bucket()
        self._c().put_object(Bucket=self._bucket, Key=key, Body=data, ContentType=content_type)

    def delete(self, key: str) -> None:
        self._c().delete_object(Bucket=self._bucket, Key=key)

    def presign(self, key: str, seconds: int = PRESIGN_SECONDS) -> str:
        # 서명만 계산하므로 네트워크 연결은 일어나지 않는다.
        if self._public is None:
            self._public = _client(self._settings, self._settings.s3_public_endpoint)
        return self._public.generate_presigned_url(
            "get_object", Params={"Bucket": self._bucket, "Key": key}, ExpiresIn=seconds
        )
