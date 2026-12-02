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
exec weed server -dir=/data -ip.bind=0.0.0.0 -s3 -s3.port=8333 -s3.config=/tmp/s3.json -volume.max=0
