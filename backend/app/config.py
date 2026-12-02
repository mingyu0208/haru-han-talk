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

    @property
    def is_prod(self) -> bool:
        return self.app_env == "prod"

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
