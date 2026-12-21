#!/bin/sh
# SeaweedFS S3 인증 설정을 환경변수로부터 만든다 (비밀값을 이미지나 저장소에 넣지 않기 위해).
set -eu
: "${S3_ACCESS_KEY:?S3_ACCESS_KEY 필요}"
: "${S3_SECRET_KEY:?S3_SECRET_KEY 필요}"
umask 077
cat > /tmp/s3.json <<JSON
{
  "identities": [
    {
      "name": "haru-backend",
      "credentials": [{ "accessKey": "${S3_ACCESS_KEY}", "secretKey": "${S3_SECRET_KEY}" }],
      "actions": ["Read", "Write", "List", "Tagging", "Admin"]
    }
  ]
}
JSON
# volumeSizeLimitMB: 저장 공간을 1GB 단위로 나눈다. 기본값(30GB)이면 -volume.max=0(빈 디스크 ÷ 크기로 자동 계산)이
# 빈 공간 60GB 미만에서 1개만 만들고, 그 1개를 내부용(_meta)이 써서 사진 업로드가 모두 503이 된다(2026-12-21 발견).
exec weed server -master.volumeSizeLimitMB=1024 -dir=/data -ip.bind=0.0.0.0 -s3 -s3.port=8333 -s3.config=/tmp/s3.json -volume.max=0
