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


def test_gemini_requires_key_and_model():
    with pytest.raises(ValidationError, match="GEMINI"):
        make_settings(ai_provider="gemini")
    s = make_settings(ai_provider="gemini", gemini_api_key="k", gemini_model="m")
    assert s.ai_provider == "gemini"


def test_secrets_not_exposed_in_repr():
    s = make_settings(jwt_secret="super-secret-value-" + "x" * 30)
    assert "super-secret-value" not in repr(s)
    assert "super-secret-value" not in str(s.model_dump())


def test_vapid_keys_must_come_together():
    with pytest.raises(ValidationError, match="VAPID"):
        make_settings(vapid_public_key="pub")
    with pytest.raises(ValidationError, match="VAPID"):
        make_settings(vapid_private_key="priv")
    assert make_settings().push_enabled is False
    assert make_settings(vapid_public_key="pub", vapid_private_key="priv").push_enabled is True
