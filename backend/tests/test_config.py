import pytest
from pydantic import ValidationError

from tests.conftest import make_settings


def test_short_jwt_secret_rejected():
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        make_settings(jwt_secret="short")


def test_wildcard_cors_rejected():
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        make_settings(cors_origins="http://localhost:8080,*")


def test_placeholder_secret_rejected_in_prod_only():
    make_settings(app_env="dev", s3_secret_key="change-me-s3")  # 개발에서는 허용
    with pytest.raises(ValidationError, match="change-me"):
        make_settings(app_env="prod", s3_secret_key="change-me-s3")


def test_secrets_not_exposed_in_repr():
    s = make_settings(jwt_secret="super-secret-value-" + "x" * 30)
    assert "super-secret-value" not in repr(s)
    assert "super-secret-value" not in str(s.model_dump())


def test_leftover_env_of_removed_features_is_ignored(monkeypatch):
    """예전 .env에 남은 AI·소셜·푸시·관리자 값이 있어도 서버가 뜨고, 아무 기능도 켜지지 않는다."""
    for k in ("AI_PROVIDER", "GOOGLE_CLIENT_ID", "VAPID_PRIVATE_KEY", "ADMIN_USER_IDS"):
        monkeypatch.setenv(k, "left-over")
    s = make_settings()
    assert not any(hasattr(s, k) for k in ("ai_provider", "google_client_id", "admin_user_ids"))
