"""카테고리 API (모두 본인 것만).  docs/03-api.md 3절"""

import unicodedata
import uuid

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, field_validator
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.errors import AppError
from app.models import Category, User

router = APIRouter(prefix="/me/categories", tags=["categories"])

DEFAULT_CATEGORIES = ["햄버거", "피자", "치킨", "여행/나들이", "등산", "러닝"]
SYSTEM_CATEGORY = "미분류"
MAX_CATEGORIES = 50


def create_default_categories(db: Session, owner_id: uuid.UUID) -> None:
    """가입 트랜잭션 안에서 호출한다(커밋은 호출한 쪽에서)."""
    db.add_all(Category(owner_id=owner_id, name=n) for n in DEFAULT_CATEGORIES)
    db.add(Category(owner_id=owner_id, name=SYSTEM_CATEGORY, is_system=True))


class CategoryIn(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def _clean(cls, v: str) -> str:
        # 눈에 같아 보이는 이름(한글 조합형/분해형)을 같은 이름으로 다루기 위해 NFC로 통일
        v = unicodedata.normalize("NFC", v).strip()
        if not 1 <= len(v) <= 20:
            raise ValueError("1~20자")
        # 제어·서식 문자(줄바꿈, 널, 보이지 않는 문자 등) 거부
        if any(unicodedata.category(ch).startswith("C") for ch in v):
            raise ValueError("허용되지 않는 문자")
        return v


class CategoryOut(BaseModel):
    id: uuid.UUID
    name: str
    is_system: bool


class CategoryList(BaseModel):
    categories: list[CategoryOut]


def _out(c: Category) -> CategoryOut:
    return CategoryOut(id=c.id, name=c.name, is_system=c.is_system)


def _not_found() -> AppError:
    return AppError(404, "CATEGORY_NOT_FOUND", "카테고리를 찾을 수 없습니다.")


def _name_taken() -> AppError:
    return AppError(409, "CATEGORY_NAME_TAKEN", "같은 이름의 카테고리가 있습니다.")


def _own(db: Session, user: User, category_id: uuid.UUID) -> Category:
    """내 카테고리만 찾는다. 남의 것이든 없는 것이든 똑같이 404(존재 여부 숨김)."""
    c = db.scalar(
        select(Category)
        .where(Category.id == category_id, Category.owner_id == user.id)
        .with_for_update()
    )
    if c is None:
        raise _not_found()
    if c.is_system:
        raise AppError(400, "SYSTEM_CATEGORY_IMMUTABLE", "미분류는 바꾸거나 지울 수 없습니다.")
    return c


def _commit_name(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:  # UNIQUE(owner_id, name) — 동시 요청 포함
        db.rollback()
        raise _name_taken() from None


@router.get("", response_model=CategoryList)
def list_categories(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Category)
        .where(Category.owner_id == user.id)
        .order_by(Category.is_system, Category.created_at, Category.name)
    )
    return CategoryList(categories=[_out(c) for c in rows])


@router.post("", status_code=201, response_model=CategoryOut)
def create_category(
    body: CategoryIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    # 사용자 행을 잠가 동시 요청으로 50개 제한을 넘지 못하게 한다.
    db.execute(select(User.id).where(User.id == user.id).with_for_update())
    count = db.scalar(
        text("SELECT count(*) FROM app.categories WHERE owner_id = :o"), {"o": user.id}
    )
    if count >= MAX_CATEGORIES:
        raise AppError(
            409, "CATEGORY_LIMIT_REACHED", f"카테고리는 {MAX_CATEGORIES}개까지 만들 수 있습니다."
        )
    c = Category(owner_id=user.id, name=body.name)
    db.add(c)
    _commit_name(db)
    return _out(c)


@router.patch("/{category_id}", response_model=CategoryOut)
def rename_category(
    category_id: uuid.UUID,
    body: CategoryIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    c = _own(db, user, category_id)
    c.name = body.name
    _commit_name(db)
    return _out(c)


@router.delete("/{category_id}", status_code=204)
def delete_category(
    category_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    c = _own(db, user, category_id)
    # 이 카테고리에만 속한 사진을 미분류에 연결한 뒤 삭제한다(한 트랜잭션).
    # 나머지 연결은 FK ON DELETE CASCADE로 함께 지워진다.
    db.execute(
        text(
            """
            INSERT INTO app.photo_categories (photo_id, category_id, owner_id)
            SELECT pc.photo_id, sys.id, pc.owner_id
            FROM app.photo_categories pc
            JOIN app.categories sys ON sys.owner_id = pc.owner_id AND sys.is_system
            WHERE pc.category_id = :cid
              AND NOT EXISTS (
                SELECT 1 FROM app.photo_categories o
                WHERE o.photo_id = pc.photo_id AND o.category_id <> :cid)
            """
        ),
        {"cid": c.id},
    )
    db.delete(c)
    db.commit()
    return Response(status_code=204)
