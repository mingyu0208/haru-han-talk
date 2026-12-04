import logging

import redis
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.ai.runner import make_provider
from app.api import (
    admin,
    auth,
    categories,
    chat,
    feed,
    health,
    interactions,
    me,
    oauth,
    photos,
    push,
    room,
    users,
)
from app.auth.oauth import OAuthClient
from app.config import Settings
from app.core.errors import register_error_handlers
from app.core.middleware import SecurityHeadersMiddleware
from app.db import make_session_factory
from app.storage import S3Storage

API_PREFIX = "/api/v1"


def create_app(settings: Settings) -> FastAPI:
    logging.basicConfig(level=logging.INFO)

    # 운영에서는 API 문서(/docs, /openapi.json)를 끈다.
    # 공격자에게 전체 엔드포인트 지도를 주지 않기 위해서다.
    docs = None if settings.is_prod else "/docs"
    app = FastAPI(
        title="하루한톡! API",
        version="0.1.0",
        docs_url=docs and f"{API_PREFIX}/docs",
        redoc_url=None,
        openapi_url=docs and f"{API_PREFIX}/openapi.json",
    )
    app.state.settings = settings
    app.state.readiness_checks = health.build_checks(settings)
    # 둘 다 실제 연결은 첫 사용 시점에 한다(앱 생성만으로는 접속하지 않음).
    app.state.session_factory = make_session_factory(settings.database_url.get_secret_value())
    app.state.redis = redis.Redis.from_url(
        settings.redis_url.get_secret_value(), socket_timeout=2, socket_connect_timeout=2
    )
    app.state.storage = S3Storage(settings)
    app.state.ai_provider = make_provider(settings)  # disabled면 None
    app.state.oauth = OAuthClient(settings)  # 키 없는 제공자는 비활성

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    register_error_handlers(app)

    app.include_router(health.router, prefix=API_PREFIX)
    app.include_router(auth.router, prefix=API_PREFIX)
    app.include_router(oauth.router, prefix=API_PREFIX)
    app.include_router(categories.router, prefix=API_PREFIX)
    app.include_router(photos.router, prefix=API_PREFIX)
    app.include_router(users.router, prefix=API_PREFIX)
    app.include_router(me.router, prefix=API_PREFIX)
    app.include_router(interactions.router, prefix=API_PREFIX)
    app.include_router(feed.router, prefix=API_PREFIX)
    app.include_router(push.router, prefix=API_PREFIX)
    app.include_router(room.router, prefix=API_PREFIX)
    app.include_router(admin.router, prefix=API_PREFIX)
    app.include_router(chat.router, prefix=API_PREFIX)
    return app
