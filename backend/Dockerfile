# syntax=docker/dockerfile:1
FROM python:3.12.16-slim

# 11단계: 기반 이미지의 데비안 보안 업데이트를 빌드 때 적용(Trivy 고위험 54건 대응)
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app
# 의존성 먼저 설치 (코드만 바뀌면 이 층은 캐시 재사용)
COPY pyproject.toml uv.lock ./
# extra_ca: 회사망처럼 TLS를 검사하는 프록시 뒤에서 빌드할 때만 넘기는 선택적 인증서.
# 빌드 중에만 마운트되고 이미지에는 남지 않는다.
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then \
      export PIP_CERT=/run/secrets/extra_ca SSL_CERT_FILE=/run/secrets/extra_ca; \
    fi; \
    pip install --no-cache-dir uv==0.11.32 \
    && uv sync --frozen --no-dev \
    && pip uninstall -y uv
# ↑ 빌드 도구(uv)는 실행 이미지에 남기지 않는다(11단계 Trivy: uv 취약점 GHSA-hq85-5cpj-mr62)

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./

# root가 아닌 전용 사용자로 실행 (컨테이너 탈출 시 피해 축소)
RUN useradd --create-home --uid 10001 haru && chown -R haru:haru /app
USER haru

EXPOSE 8000
# 백엔드는 내부 네트워크에서 nginx만 접근 가능하므로 nginx가 넣은 X-Forwarded-* 헤더를 신뢰한다.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
