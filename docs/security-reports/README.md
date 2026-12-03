# 11단계 보안 점검 보고서 (2026-12-03)

이 폴더의 파일은 모두 이 PC(Windows 11 + Docker Desktop 29.10.1)에서 직접 실행한 도구의 원본 출력이다.
요약 숫자는 아래 표에, 세부 내용은 각 파일에 있다.

## 한눈에 보기

| 도구 | 대상 | 점검 전 | 조치 후 | 원본 |
|---|---|---|---|---|
| pip-audit 2.10.1 | 백엔드 운영 의존성 136개(`uv export --no-dev`) | 취약점 0 | 0 | `pip-audit.txt` |
| npm audit | 프론트엔드 의존성(개발용 포함) | 취약점 0 | 0 | `npm-audit.txt` |
| bandit 1.9.4 | `backend/app` 3,125줄 | High 0 · Medium 0 · Low 2 | 그대로(검토 후 수용) | `bandit.txt` |
| Trivy 0.77.0 (HIGH·CRITICAL) | `haru-web` (nginx) | **80** (CRITICAL 3) | **0** | `trivy/haru-web_dev.txt` |
| 〃 | `haru-backend` | **55** (CRITICAL 1) | **53** (전부 데비안 수정판 없음) | `trivy/haru-backend_dev.txt` |
| 〃 | `haru-db` (postgres 16.16) | 39 (CRITICAL 1) | **25** (gosu 안의 Go 표준 라이브러리) | `trivy/haru-db_dev.txt` |
| 〃 | `haru-redis` (redis 7.4.12) | 7 | **0** | `trivy/haru-redis_dev.txt` |
| 〃 | `haru-storage` (SeaweedFS 4.56) | 7 | **0** | `trivy/haru-storage_dev.txt` |
| OWASP ZAP baseline (stable) | `http://localhost:8080` 로그인 전 화면 | 실패 0 · 경고 4 · 통과 64 | 실패 0 · 경고 3 · 통과 65 (COEP 조치) | `zap/zap-baseline.{html,md,json}` |

점검 전 숫자는 같은 날 조치 전에 실행한 결과다(원본 파일은 조치 후 결과로 덮어씀).

## 조치한 것

1. **웹(nginx) 기반 이미지 교체**: `nginx:1.27.5-alpine`(Alpine 3.21.3) → `nginx:1.30.8-alpine`(Alpine 3.24.4) + `apk upgrade`. 80 → 0.
2. **백엔드 이미지**: 빌드 때 `apt-get upgrade`로 데비안 보안 업데이트 적용, 의존성 설치가 끝나면 빌드 도구 `uv`를 지움(uv 자체의 CRITICAL `GHSA-hq85-5cpj-mr62`). 55 → 53.
3. **외부 이미지 3종(postgres·redis·SeaweedFS)**: 셋 다 이미 그 버전의 최신 태그였지만(직접 받아 확인) 기반 OS 패키지(busybox, openssl, libxml2)에 수정판이 있었다. `infra/patched/Dockerfile`로 원본 위에 `apk upgrade`만 덧입힌다. 원본 이미지의 기본 사용자(root, 진입 스크립트가 권한을 낮춤)는 바꾸지 않았다.
4. **COEP·CORP 헤더 추가**(ZAP 경고 90004): `Cross-Origin-Embedder-Policy: require-corp`, `Cross-Origin-Resource-Policy: same-origin`. 사진·글꼴·스크립트가 모두 같은 출처라 화면 영향 없음(E2E 13/13).
5. **점검 중 발견한 버그 수정(보안 아님)**: 카메라 화면이 영상 크기를 알기 전에 셔터를 켜서, 켜지자마자 누르면 사진이 조용히 버려졌다. E2E가 약 7번에 1번 실패한 원인. 이제 `loadedmetadata` 이후에 셔터를 켠다. 수정 후 같은 테스트 9회 반복 모두 통과.

## 검토 후 그대로 둔 것

| 항목 | 판단 |
|---|---|
| bandit B404·B603 (`app/photos/video.py`의 `subprocess`) | ffmpeg를 셸 없이(`shell=False`) 고정 실행 파일·우리가 만든 인자로만 실행. 입력 파일은 임시 경로로 넘기고 `-protocol_whitelist file`, 시간·CPU·메모리 제한. 별도 프로세스로 돌리는 것 자체가 의도한 방어(디코더 격리) |
| Trivy 백엔드 53건 | 상태가 전부 `affected`(46) 또는 `fix_deferred`(7): 데비안 13이 아직 수정판을 내지 않음. 대부분 util-linux·ncurses·login 등 앱이 실행 중 쓰지 않는 OS 도구. openssl(`fix_deferred`)은 파이썬이 쓰므로 수정판이 나오면 다시 빌드 |
| Trivy db 25건 | postgres 공식 이미지에 든 `gosu`(컨테이너 시작 때 postgres 사용자로 권한을 낮추는 Go 프로그램)의 Go 표준 라이브러리. apk로는 못 고침. gosu는 시작 순간에만 실행되고 DB는 외부 포트 없이 내부 네트워크에만 있음 |
| ZAP 10027 의심스러운 주석 | 압축된 JS 번들 안 라이브러리 주석. 비밀 정보 없음 |
| ZAP 10049 저장·캐시 가능 | 의도한 설정. `/assets/`는 파일명에 해시가 있어 1년 캐시, 첫 화면은 `no-cache`(매번 새 버전 확인) |
| ZAP 10109 최신 웹 앱 | 정보성(SPA라 AJAX 스파이더를 쓰라는 안내) |

## 이번 점검의 한계

- **ZAP은 로그인 전 화면만, 수동(passive) 스캔만** 했다. 로그인 후 API에 대한 능동 스캔(공격 요청 전송)은 하지 않았다. 대신 권한·입력 검증은 백엔드 테스트 414개(권한 매트릭스 포함)와 smoke 9종으로 확인한다.
- **ffmpeg 바이너리는 어떤 도구도 버전 취약점을 보지 않는다.** `imageio-ffmpeg 0.8.2` 패키지에 든 정적 빌드(`ffmpeg n9.0.2`, 2026-09-30 빌드)라 Trivy·pip-audit 모두 ffmpeg CVE를 연결하지 못한다. 별도 프로세스·시간·자원 제한·형식 제한으로 피해를 줄이고, 패키지 갱신 때 버전을 확인한다.
- Trivy는 HIGH·CRITICAL만 봤다(MEDIUM 이하는 이번 범위 밖).
- 모두 이 날짜의 취약점 DB 기준이다. 시간이 지나면 새 취약점이 생기므로 다시 실행해야 한다(아래 명령).

## 다시 실행하는 법

```bash
export PATH="/c/Users/user/AppData/Local/Programs/DockerDesktop/resources/bin:$PATH"   # Windows Git Bash
# 의존성
(cd backend && uv export --frozen --no-dev --no-hashes --no-emit-project > /tmp/req.txt \
  && uvx pip-audit -r /tmp/req.txt --no-deps --disable-pip && uvx bandit -r app)
./scripts/frontend.sh npm audit
# 이미지 (docker compose up -d --build 후)
for img in haru-backend:dev haru-web:dev haru-db:dev haru-redis:dev haru-storage:dev; do
  MSYS_NO_PATHCONV=1 docker run --rm -v //var/run/docker.sock:/var/run/docker.sock -v trivy-cache:/root/.cache \
    aquasec/trivy:0.77.0 image -q --scanners vuln --severity HIGH,CRITICAL "$img"; done
# ZAP (결과는 현재 폴더에)
MSYS_NO_PATHCONV=1 docker run --rm --network container:haru-han-talk-nginx-1 -u root -v "$(pwd -W):/zap/wrk:rw" \
  ghcr.io/zaproxy/zaproxy:stable zap-baseline.py -t http://localhost:8080 -r zap-baseline.html -I
```
