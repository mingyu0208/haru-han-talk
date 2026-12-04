"""환경변수 설정.

- 비밀값은 SecretStr: print/로그/에러 메시지에 실제 값이 찍히지 않는다.
- 위험한 설정(약한 비밀값, CORS '*')이면 서버가 아예 뜨지 않게 한다(fail fast).
"""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PLACEHOLDER_MARKER = "change-me"
MIN_JWT_SECRET_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    app_env: Literal["dev", "test", "prod"] = "dev"

    database_url: SecretStr
    redis_url: SecretStr

    s3_endpoint: str
    s3_access_key: SecretStr
    s3_secret_key: SecretStr
    s3_bucket: str = "haru-photos"
    # 브라우저가 서명 URL로 사진을 받는 주소(nginx 경유). 서명에 이 호스트가 들어간다.
    s3_public_endpoint: str = "http://localhost:8080"

    jwt_secret: SecretStr

    ai_provider: Literal["disabled", "gemini", "ollama", "claude"] = "disabled"
    gemini_api_key: SecretStr | None = None
    gemini_model: str | None = None

    # 쉼표로 구분한 문자열. 목록은 cors_origin_list 로 사용한다.
    cors_origins: str = "http://localhost:8080"

    # 소셜 로그인. 키가 없는 제공자는 버튼이 나오지 않고 시작 주소도 404.
    # 브라우저가 보는 앱 주소. 제공자에 등록할 redirect URI:
    #   {이 값}/api/v1/auth/oauth/<제공자>/callback
    public_base_url: str = "http://localhost:8080"
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    kakao_rest_api_key: str | None = None
    kakao_client_secret: SecretStr | None = None

    # 웹 푸시(저녁 기록 알림). 둘 다 비어 있으면 푸시만 꺼지고 나머지는 동작한다.
    # 만들기: python -m app.vapid_keygen  (scripts/init-env.sh 가 .env에 자동으로 넣는다)
    vapid_private_key: SecretStr | None = None
    vapid_public_key: str | None = None
    # 푸시 서버가 문제 생기면 연락할 곳. 운영 때 실제 주소로 바꾼다.
    vapid_subject: str = "mailto:admin@haru.invalid"
    # 개발자 확인용: 여기 적은 아이디(쉼표로 구분)는 방 아이템이 모두 열린다. 기본은 아무도 없음
    room_unlock_all_handles: str = ""
    # 관리자 회원 고유번호(UUID, 쉼표로 구분). 아이디는 탈퇴 뒤 남이 다시 가입할 수 있어
    # 아이디가 아니라 바뀌지 않는 고유번호로 정한다. 기본은 아무도 없음
    admin_user_ids: str = ""

    @property
    def push_enabled(self) -> bool:
        return bool(self.vapid_private_key and self.vapid_public_key)

    @property
    def oauth_providers(self) -> list[str]:
        out = []
        if self.google_client_id:
            out.append("google")
        if self.kakao_rest_api_key:
            out.append("kakao")
        return out

    @property
    def is_prod(self) -> bool:
        return self.app_env == "prod"

    @property
    def room_unlock_all(self) -> set[str]:
        return {h.strip() for h in self.room_unlock_all_handles.split(",") if h.strip()}

    @property
    def admin_set(self) -> set[str]:
        return {h.strip().lower() for h in self.admin_user_ids.split(",") if h.strip()}

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @model_validator(mode="after")
    def _check_security(self) -> "Settings":
        if len(self.jwt_secret.get_secret_value()) < MIN_JWT_SECRET_LENGTH:
            raise ValueError(f"JWT_SECRET은 {MIN_JWT_SECRET_LENGTH}자 이상이어야 합니다.")

        if "*" in self.cors_origin_list:
            raise ValueError("CORS_ORIGINS에 '*'를 쓸 수 없습니다(쿠키 인증과 함께 쓰면 위험).")

        if self.ai_provider in ("ollama", "claude"):
            raise ValueError(
                f"AI_PROVIDER={self.ai_provider} 는 아직 지원하지 않습니다(disabled|gemini)."
            )

        if self.ai_provider == "gemini" and not (self.gemini_api_key and self.gemini_model):
            raise ValueError("AI_PROVIDER=gemini 이면 GEMINI_API_KEY와 GEMINI_MODEL이 필요합니다.")

        if bool(self.vapid_private_key) != bool(self.vapid_public_key):
            raise ValueError("VAPID_PRIVATE_KEY와 VAPID_PUBLIC_KEY는 함께 설정해야 합니다.")

        if bool(self.google_client_id) != bool(self.google_client_secret):
            raise ValueError("GOOGLE_CLIENT_ID와 GOOGLE_CLIENT_SECRET은 함께 설정해야 합니다.")
        # 카카오는 Client Secret을 끌 수 있는데, 꺼 두면 REST API 키만으로 토큰을 받을 수 있다.
        if self.kakao_rest_api_key and not self.kakao_client_secret:
            raise ValueError(
                "KAKAO_CLIENT_SECRET이 필요합니다(카카오 콘솔에서 Client Secret을 켜 주세요)."
            )
        if (
            self.is_prod
            and self.oauth_providers
            and not self.public_base_url.startswith("https://")
        ):
            raise ValueError("운영 환경의 PUBLIC_BASE_URL은 https여야 합니다.")

        if self.is_prod:
            secrets = [
                self.database_url,
                self.redis_url,
                self.s3_access_key,
                self.s3_secret_key,
                self.jwt_secret,
            ]
            if any(PLACEHOLDER_MARKER in s.get_secret_value() for s in secrets):
                raise ValueError("운영 환경에서 예시 비밀값(change-me...)을 쓸 수 없습니다.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # 환경변수에서 읽음
