"""DB 연결. 앱은 DML 권한만 있는 haru_app 계정으로 접속한다."""

from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


@lru_cache
def get_engine(database_url: str) -> Engine:
    return create_engine(
        database_url,
        pool_pre_ping=True,  # 끊긴 연결 자동 감지
        pool_size=5,
        max_overflow=5,
        connect_args={"connect_timeout": 3},
    )


def make_session_factory(database_url: str) -> sessionmaker:
    return sessionmaker(bind=get_engine(database_url), autoflush=False, expire_on_commit=False)
