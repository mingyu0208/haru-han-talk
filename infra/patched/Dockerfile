# 외부 공식 이미지에 Alpine 보안 업데이트만 덧입힌다(11단계 Trivy 대응).
# 이미 각 버전의 최신 태그를 쓰는데도 기반 OS 패키지(busybox, openssl, libxml2)에
# 수정판이 나온 고위험 취약점이 남아 있어서, 빌드 때 apk upgrade 로 반영한다.
ARG BASE
FROM ${BASE}
RUN apk upgrade --no-cache
