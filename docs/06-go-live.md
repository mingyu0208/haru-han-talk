# 내 컴퓨터를 서버로 쓰기 (공개 시험)

2026-12-04 사용자 결정: 무료로 내 컴퓨터를 서버로, AI 인식은 끈 채로("나중에 필요하면"). 우선 도메인 없이 Cloudflare Quick Tunnel 주소로 시험한다.

## 켜기·끄기

```bash
./scripts/go-live.sh        # 켜기. 마지막 줄에 공개 주소(https://….trycloudflare.com)
./scripts/smoke-live.sh     # 공개 주소 점검(10개 항목)
./scripts/backup-live.sh    # 백업(backups/, 14일 보관)
./scripts/go-live.sh stop   # 끄기(데이터는 남음)
```

- 개발용(`docker compose up`, localhost:8080)과 **따로** 돈다. 프로젝트 이름 `haru-live`, DB·사진 저장소 볼륨도 따로(`haru-live_db-data`, `haru-live_storage-data`).
- 비밀값은 처음 켤 때 `.env.live`에 자동으로 만든다(git 제외). 이 파일을 지우면 DB 비밀번호가 바뀌어 기존 데이터에 못 붙으니 지우지 말 것.
- nginx 포트를 컴퓨터 밖에 열지 않는다. 바깥 접속은 터널 컨테이너(`cloudflare/cloudflared:2026.12.0`)로만.

## 알아 둘 것 (확인한 사실)

| 항목 | 내용 |
|---|---|
| 주소가 바뀜 | Quick Tunnel은 켤 때마다 주소가 바뀐다. 컴퓨터 재시작 뒤에는 `go-live.sh`를 다시 실행하고 새 주소를 알려 줘야 함 |
| 시험용 | Cloudflare 문서: Quick Tunnel은 시험·개발용, 가동 보장 없음, 동시 요청 200개 |
| 로그인 | 주소가 매번 바뀌어 구글·카카오 로그인(등록한 주소와 같아야 함)은 꺼 둠. 아이디·비밀번호 가입만 |
| 알림 | 웹 푸시 키를 넣지 않아 저녁 알림은 꺼져 있음(필요하면 `.env.live`에 VAPID 키) |
| AI | `AI_PROVIDER=disabled`. 무료 Gemini는 다른 사람 사진에 쓰지 않는다는 요구사항 때문 |
| 디스크 | 빈 공간이 60GB보다 적으면 모든 업로드가 503이 되던 문제를 고침(저장소 볼륨 하나를 30GB → 1GB). 업데이트한 뒤 `go-live.sh`를 다시 실행해야 적용 |
| 약관 | Cloudflare는 무료 사용자가 영상·지나치게 많은 사진을 자기 서비스 밖에서 내보내면 제한할 수 있다고 함. 사람이 늘면 사진 저장소를 옮기는 것을 검토 |

## 사용자가 직접 할 것

1. **잠자기 끄기**: 윈도우 설정 → 시스템 → 전원 → 화면·절전 시간 "안 함"(전원 연결 시). 꺼지면 서비스도 멈춘다.
2. **Docker Desktop 자동 실행**: Docker Desktop 설정 → General → "Start Docker Desktop when you sign in". 컨테이너는 `restart: unless-stopped`라 Docker가 뜨면 같이 뜬다(주소는 새로 받아야 함).
3. **백업 예약(선택)**: 작업 스케줄러에 하루 한 번 `bash scripts/backup-live.sh`. 백업 파일은 개인 정보가 들어 있으니 다른 곳에 올리지 말 것.
4. **운영자 연락처**: 개인정보 안내(`/privacy`)에 문의할 곳을 정해 넣을 것.
5. **고정 주소(나중에)**: Cloudflare 가입 + 도메인 구입 → Named Tunnel로 바꾸면 주소가 고정되고 구글·카카오 로그인도 켤 수 있다. 이때 소셜 전용 계정의 탈퇴 본인 확인을 소셜 재로그인으로 바꿀 것(SECURITY.md 회원 관리 남은 위험).

## 점검한 것 (2026-12-04)

- `smoke-live.sh` 10/10: https, 화면·API·준비 상태, 운영 모드(API 문서 404, 준비 상태에 내부 정보 없음), CSP, AI 꺼짐, nginx 포트 없음, 개발 DB와 분리.
- 공개 주소로 가입 → 사진 올리기 → 서명된 사진 주소로 받기(200, image/jpeg). 사진 주소의 호스트가 공개 주소와 같음.
- IP별 제한(로그인·가입)이 터널 컨테이너가 아니라 실제 접속자 IP로 잡힘(`CF-Connecting-IP`, `infra/nginx/client-ip.live.conf`).
- 백업 1회 실행: DB(표 17개 데이터)·사진 저장소 파일 확인.
